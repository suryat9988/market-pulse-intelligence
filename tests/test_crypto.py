"""Controlled protocol/math fixtures only; never used as live market data."""
from datetime import datetime, timedelta, timezone
from dataclasses import replace
from pathlib import Path
import json
import tempfile
import unittest
from unittest.mock import patch

from mpi.config import Settings
from mpi.crypto_engine import CryptoConfig, VERSION, label_event, summarize
from mpi.live import Collector, epoch_ns
from mpi.provider import AlpacaStream
from mpi.research import evaluate
from mpi.application import Application


class CryptoTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.settings=Settings(asset="crypto",feed="crypto_us",symbols=("BTC/USD",),
                               database=Path(self.temp.name)/"crypto.sqlite3",
                               pulse=CryptoConfig(span=1,lookback=5,confirmation=2),
                               key="fixture",secret="fixture")
        self.start=datetime(2026,1,10,23,50,tzinfo=timezone.utc) # Saturday
    def tearDown(self):
        self.temp.cleanup()

    def test_independent_defaults_and_symbols(self):
        with patch("mpi.config.load_env"), patch.dict("os.environ",{},clear=True):
            eq=Settings.from_env("equity")
            cr=Settings.from_env("crypto")
        self.assertEqual(cr.symbols,("BTC/USD",))
        self.assertEqual(cr.feed,"crypto_us")
        self.assertNotEqual(cr.database,eq.database)
        self.assertIsInstance(cr.pulse,CryptoConfig)
        self.assertTrue(cr.valid_symbol("BTC/USD"))
        self.assertFalse(cr.valid_symbol("NVDA"))
        self.assertFalse(eq.valid_symbol("BTC/USD"))
        with self.assertRaises(ValueError): replace(cr,feed="iex")
        with self.assertRaises(ValueError): replace(cr,symbols=("NVDA",))
        with self.assertRaises(ValueError): replace(cr,pulse=eq.pulse)

    def test_journal_refuses_other_asset_and_keeps_original(self):
        c=Collector(self.settings)
        try:
            with self.assertRaisesRegex(ValueError,"Asset journal mismatch"):
                Collector(Settings(database=self.settings.database))
            rows=c.journal.db.execute("SELECT settings_json FROM runs").fetchall()
            self.assertEqual(len(rows),1)
            self.assertEqual(json.loads(rows[0][0])["asset"],"crypto")
        finally:
            c.close()

    def test_crypto_subscription_endpoint_and_bar_capture(self):
        c=Collector(self.settings)
        stream=AlpacaStream(self.settings,c)
        frames=[
            [{"T":"success","msg":"connected"}],
            [{"T":"success","msg":"authenticated"}],
            [{"T":"subscription","trades":["BTC/USD"],"bars":["BTC/USD"],"updatedBars":["BTC/USD"]}],
            [{"T":"t","S":"BTC/USD","t":self.start.isoformat(),"p":100,"s":0.01}],
        ]
        sends=[]; urls=[]
        class WS:
            def __enter__(self): return self
            def __exit__(self,*args): return False
            def send(self,msg): sends.append(json.loads(msg))
            def recv(self,timeout):
                f=frames.pop(0)
                if not frames: stream.stop.set()
                return json.dumps(f)
        def connect(url,**kwargs):
            urls.append(url);return WS()
        try:
            stream._session(connect)
            self.assertEqual(urls,["wss://stream.data.alpaca.markets/v1beta3/crypto/us"])
            self.assertEqual(sends[-1]["trades"],["BTC/USD"])
            self.assertEqual(c.snapshot()["asset"],"crypto")
            self.assertEqual(c.snapshot()["counts"]["observations"],1)
            self.assertIn("quote midpoints",c.snapshot()["coverage"])
        finally:
            c.close()

    def test_continuous_midnight_and_24h_labels(self):
        series=[{"time":self.start+timedelta(minutes=i),"segment":1,
                 "close":100+i/1000,"low":99+i/1000,"high":101+i/1000}
                 for i in range(1442)]
        pulse={"detected_at":(self.start+timedelta(minutes=1,seconds=1)).isoformat(),
               "hypotheses":{"version":VERSION,"directions":{"continuation":1,"reversal":-1,"raw_momentum":1}}}
        outcome=label_event(series,0,pulse)
        self.assertEqual(outcome["status"],"reference_observed")
        self.assertIsNotNone(outcome["labels"]["15"])  # past midnight, Sunday
        self.assertTrue(outcome["labels"]["utc_day_end"]["exit_time"].startswith("2026-01-11T00:00"))
        self.assertIsNotNone(outcome["labels"]["24h"]["range"])
        for bar in series[100:]: bar["segment"]=2
        self.assertIsNone(label_event(series,0,pulse)["labels"]["24h"])
        self.assertIsNotNone(label_event(series,0,pulse)["labels"]["15"])
        self.assertEqual(label_event(series,0,{"hypotheses":{"version":"intraday-v1"}})["status"],"not_registered")
        self.assertEqual(summarize([{"intraday":outcome}])["asset"],"crypto")

    def test_live_crypto_independent_hypotheses_and_review(self):
        app=Application(self.settings)
        try:
            c=app.collector
            for i in range(27):
                ts=self.start+timedelta(minutes=i)
                receipt=epoch_ns(ts+timedelta(minutes=1))+100_000_000
                price=100 if i<8 else 101 if i==8 else 104 if i==9 else 104+i
                raw={"T":"b","S":"BTC/USD","t":ts.isoformat(),"c":price,"v":0.01,"h":price+0.5,"l":price-0.5}
                with patch("mpi.live.time.time_ns",return_value=receipt+1_000_000):
                    c.ingest(raw,receipt)
            self.assertEqual(app.snapshot()["asset"],"crypto")
            report=app.research(c.run_id,"BTC/USD")
            self.assertEqual(report["intraday"]["version"],VERSION)
            self.assertGreater(report["intraday"]["summary"][0]["matched"],0)
            self.assertGreater(report["intraday"]["summary"][0]["range_samples"],0)
            self.assertIsNone(report["events"][0]["intraday"]["labels"]["24h"])
            app.stop_capture()
            review=app.review(c.run_id)["report"]
            self.assertEqual(review["asset"],"crypto")
            self.assertEqual(review["intraday"]["version"],VERSION)
            self.assertEqual(review["adaptation_status"],"locked")
            with self.assertRaises(ValueError): app.research(c.run_id,"NVDA")
        finally:
            app.close()
