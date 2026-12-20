"""Protocol fixtures are unit-test inputs, never app data."""
from datetime import datetime, timedelta, timezone
import json
import sqlite3
from dataclasses import replace
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from mpi.config import Settings
from mpi.engine import Config
from mpi.live import Collector, MAX_BATCH_EVENTS, epoch_ns, percentiles
from mpi.provider import AlpacaStream, ProviderRejected
from mpi.research import evaluate


class CaptureTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.settings=Settings(symbols=("NVDA",),database=Path(self.temp.name)/"events.sqlite3",
                               key="fixture_key",secret="fixture_secret",
                               pulse=Config(span=1,lookback=5,confirmation=2))
        self.c=Collector(self.settings)
        self.start=datetime(2026,1,5,14,30,tzinfo=timezone.utc)

    def tearDown(self):
        self.c.close()
        self.temp.cleanup()

    def bar(self,i,price=100,kind="b",age=100):
        ts=self.start+timedelta(minutes=i)
        raw={"T":kind,"S":"NVDA","t":ts.isoformat(),"c":price,"v":1000}
        self.c.ingest(raw,epoch_ns(ts+timedelta(minutes=1))+age*1_000_000)

    def test_bar_end_latency(self):
        self.bar(0,age=125)
        s=self.c.snapshot()["symbols"][0]
        self.assertEqual(s["bar"]["age_ms"],125)
        self.assertEqual(s["bar_age_ms"]["p95"],125)

    def test_trade_latency_and_secret_redaction(self):
        ts=self.start
        self.c.ingest({"T":"t","S":"NVDA","t":ts.isoformat(),"p":121.5,"s":10},epoch_ns(ts)+50_000_000)
        snap=self.c.snapshot()
        self.assertEqual(snap["symbols"][0]["trade"]["age_ms"],50)
        self.assertNotIn("fixture_secret",json.dumps(snap))
        settings=self.c.journal.db.execute("select settings_json from runs").fetchone()[0]
        self.assertNotIn("fixture_secret",settings)

    def test_gap_duplicate_and_revision(self):
        self.bar(0); self.bar(1); self.bar(1,101); self.bar(1,102,"u")
        state=self.c.states["NVDA"]
        self.assertEqual(len(state.bars),2)
        self.assertEqual(state.bars[-1].close,100)
        self.bar(3)
        self.assertEqual(len(state.bars),1)
        self.assertEqual(state.gaps,1)
        dispositions=[r[0] for r in self.c.journal.db.execute("select disposition from observations order by id")]
        self.assertEqual(dispositions,["accepted_bar","accepted_bar","duplicate_or_out_of_order","revision_audit_only","accepted_bar"])

    def test_exclude_stale_clock_skew_and_invalid(self):
        self.bar(0,age=20_000)
        self.bar(1,age=-2000)
        self.bar(2,price=-50)
        state=self.c.states["NVDA"]
        self.assertEqual(len(state.bars),0)
        self.assertEqual(state.counts["stale_bar"],1)
        self.assertEqual(state.counts["clock_skew"],1)
        self.assertEqual(state.counts["invalid"],1)

    def test_confirm_pulse_once_audit_no_future_fields(self):
        for i in range(8): self.bar(i,100)
        self.bar(8,101)
        self.bar(9,104)
        self.bar(9,105)
        records=self.c.journal.db.execute("select payload_json from pulses").fetchall()
        self.assertEqual(len(records),1)
        event=json.loads(records[0][0])
        self.assertEqual(event["symbol"],"NVDA")
        self.assertEqual(event["direction"],1)
        self.assertNotIn("outcomes",event)
        self.assertEqual(event["hypotheses"]["version"],"intraday-v1")
        self.assertEqual(event["hypotheses"]["directions"]["continuation"],event["direction"])
        self.assertEqual(event["hypotheses"]["directions"]["reversal"],-event["direction"])
        self.assertEqual(self.c.snapshot()["counts"]["confirmed_pulses"],1)

    def test_no_credentials(self):
        stream=AlpacaStream(Settings(database=self.settings.database),self.c)
        stream.start()
        self.assertEqual(self.c.snapshot()["phase"],"credentials_required")
        self.assertIsNone(stream.thread)

    def test_quantiles(self):
        self.assertEqual(percentiles([1,2,100])["p95"],100)
        self.assertIsNone(percentiles([])["p50"])

    def test_provider_protocol(self):
        stream=AlpacaStream(self.settings,self.c)
        ts=self.start.isoformat()
        frames=[
            [{"T":"success","msg":"connected"}],
            [{"T":"success","msg":"authenticated"}],
            [{"T":"subscription","trades":["NVDA"],"bars":["NVDA"],"updatedBars":["NVDA"]}],
            [{"T":"t","S":"NVDA","t":ts,"p":100,"s":8}],
        ]
        sends=[]
        class WS:
            def __enter__(self): return self
            def __exit__(self,*args): return False
            def send(self,data): sends.append(json.loads(data))
            def recv(self,timeout):
                payload=frames.pop(0)
                if not frames: stream.stop.set()
                return json.dumps(payload)
        urls=[]
        def connect(url,**kwargs): urls.append(url); return WS()
        stream._session(connect)
        self.assertEqual(urls,["wss://stream.data.alpaca.markets/v2/iex"])
        self.assertEqual(sends[0]["action"],"auth")
        self.assertEqual(sends[1]["bars"],["NVDA"])
        self.assertEqual(self.c.snapshot()["counts"]["observations"],1)

    def test_batched_capture_preserves_order_and_receipt(self):
        receipt = epoch_ns(self.start) + 50_000_000
        messages = [{"T":"t","S":"NVDA","t":self.start.isoformat(),"p":100,"s":1,"i":i}
                    for i in range(MAX_BATCH_EVENTS + 3)]
        trace = []
        self.c.journal.db.set_trace_callback(trace.append)
        self.c.ingest_batch(messages, receipt)
        rows = self.c.journal.db.execute("select received_ns,raw_json from observations order by id").fetchall()
        self.assertEqual([json.loads(row[1])["i"] for row in rows], list(range(len(messages))))
        self.assertEqual({r[0] for r in rows}, {receipt})
        self.assertEqual(trace.count("COMMIT"), 2)
        snapshot = self.c.snapshot()
        self.assertEqual(snapshot["counts"]["observations"], len(messages))
        self.assertEqual(snapshot["counts"]["committed_batches"], 2)
        self.assertEqual(snapshot["commit_ms"]["n"], 2)

    def test_batch_storage_failure_rolls_back_and_halts(self):
        receipt = epoch_ns(self.start) + 50_000_000
        trade = {"T":"t","S":"NVDA","t":self.start.isoformat(),"p":100,"s":1}
        self.c.ingest(trade, receipt)
        self.c.journal.db.execute("CREATE TRIGGER reject_batch BEFORE INSERT ON observations WHEN NEW.raw_json LIKE '%bad_fixture%' BEGIN SELECT RAISE(ABORT, 'test write failure'); END")
        with self.assertRaises(sqlite3.Error):
            self.c.ingest_batch([trade, {**trade, "fixture":"bad_fixture"}], receipt)
        self.assertEqual(self.c.journal.db.execute("select count(*) from observations").fetchone()[0], 1)
        snapshot = self.c.snapshot()
        self.assertEqual(snapshot["counts"]["observations"], 1)
        self.assertEqual(snapshot["phase"], "storage_error")
        self.assertIsNone(snapshot["symbols"][0]["trade"])
        with self.assertRaises(sqlite3.Error):
            self.c.ingest(trade, receipt)

    def test_bars_only_subscription(self):
        stream = AlpacaStream(replace(self.settings, capture_trades=False), self.c)
        frames = [
            [{"T":"success","msg":"connected"}],
            [{"T":"success","msg":"authenticated"}],
            [{"T":"subscription","trades":[],"bars":["NVDA"],"updatedBars":["NVDA"]}],
        ]
        sends = []
        class WS:
            def __enter__(self): return self
            def __exit__(self, *args): return False
            def send(self, msg): sends.append(json.loads(msg))
            def recv(self, timeout):
                result = frames.pop(0)
                if not frames: stream.stop.set()
                return json.dumps(result)
        stream._session(lambda *args, **kwargs: WS())
        self.assertEqual(sends[-1], {"action":"subscribe","bars":["NVDA"],"updatedBars":["NVDA"]})
        self.assertNotIn("trades,", self.c.snapshot()["detail"])

    def test_provider_backpressure_error(self):
        with self.assertRaisesRegex(ProviderRejected, "slow client"):
            AlpacaStream._check_error([{"T":"error","code":407,"msg":"sensitive"}])

    def test_rejection_redacts_message(self):
        with self.assertRaises(ProviderRejected) as e:
            AlpacaStream._check_error([{"T":"error","code":401,"msg":"secrets!"}])
        self.assertNotIn("secrets",str(e.exception))

    def test_feed_reject_delayed(self):
        with self.assertRaises(ValueError): Settings(feed="delayed_sip")

    def test_recorded_research_uses_next_bar_and_never_crosses_gap(self):
        for i in range(8): self.bar(i,100)
        self.bar(8,101)
        self.bar(9,104)
        self.bar(10,105)
        for i in range(11,16): self.bar(i,105+i)
        self.bar(18,130)
        result=evaluate(self.settings.database,"NVDA")
        from math import log
        e=result["events"][0]
        self.assertAlmostEqual(e["outcomes"]["5"]["raw_log_return_bps"],(log(120)-log(105))*10000)
        self.assertIsNone(e["outcomes"]["15"])
        self.assertEqual(result["summary"][0]["usable"],1)

    def test_live_frozen_hypotheses_to_intraday_evaluation(self):
        for i in range(17):
            ts=self.start+timedelta(minutes=i)
            receipt=epoch_ns(ts+timedelta(minutes=1))+100_000_000
            price=100 if i<8 else 101 if i==8 else 104 if i==9 else 104+i
            raw={"T":"b","S":"NVDA","t":ts.isoformat(),"c":price,"v":1000,"h":price+0.5,"l":price-0.5}
            with patch("mpi.live.time.time_ns", return_value=receipt+1_000_000):
                self.c.ingest(raw, receipt)
        study=evaluate(self.settings.database,"NVDA",self.c.run_id)
        self.assertGreater(study["intraday"]["registered_events"],0)
        first=study["events"][0]["intraday"]
        self.assertEqual(first["status"],"reference_observed")
        self.assertIsNotNone(first["labels"]["5"]["range"])
        self.assertGreater(study["intraday"]["summary"][0]["matched"],0)
        self.assertIsNone(first["labels"]["close"])
