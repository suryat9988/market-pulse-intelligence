"""Session lifecycle and research notebook tests, with no external data connection."""
from datetime import datetime, timedelta, timezone
from pathlib import Path
import json
import tempfile
import unittest

from mpi.application import Application, Conflict
from mpi.config import Settings
from mpi.live import epoch_ns


class FakeThread:
    def __init__(self):
        self.active = False

    def is_alive(self):
        return self.active


class TestStream:
    """Test double only; never delivers simulated market data."""
    def __init__(self, settings, collector):
        self.collector=collector
        self.thread=FakeThread()

    def start(self):
        self.thread.active=True
        self.collector.status("streaming","Transport fixture.")

    def close(self):
        self.thread.active=False
        return True


class ApplicationTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.settings=Settings(database=Path(self.temp.name)/"events.sqlite3",key="UNREAL_KEY",secret="UNREAL_SECRET")
        self.app=Application(self.settings,stream_factory=TestStream)

    def tearDown(self):
        self.app.close()
        self.temp.cleanup()

    def test_start_stop_and_run_history(self):
        first=self.app.snapshot()
        new=self.app.start({"symbols":["SPY"],"pulse":{"span":4},"bar_max_age_ms":7000,"capture_trades":False})
        self.assertNotEqual(first["run_id"],new["run_id"])
        self.assertTrue(new["capture_running"])
        self.assertEqual(new["config"]["span"],4)
        self.assertFalse(new["capture_trades"])
        self.assertEqual(new["symbols"][0]["symbol"],"SPY")
        self.assertNotIn("UNREAL_SECRET",json.dumps(new))
        with self.assertRaises(Conflict): self.app.start({})
        result=self.app.stop_capture()
        self.assertFalse(result["capture_running"])
        self.assertEqual(result["phase"],"stopped")
        self.assertEqual(len(self.app.runs()),2)

    def test_notes_persist_across_runs(self):
        run=self.app.snapshot()["run_id"]
        saved=self.app.add_note({"run_id":run,"title":"Hypothesis","hypothesis":"Investigate relative strength.","evidence":"None yet.","next_step":"Record observations."})
        self.app.start({"symbols":["NVDA"]});self.app.stop_capture()
        self.assertEqual(self.app.notes()[0]["id"],saved["id"])
        self.assertEqual(self.app.notes()[0]["run_id"],run)

    def test_input_validation(self):
        for bad in [{"capture_trades":"false"},{"feed":"delayed_sip"},{"symbols":["SPY","SPY"]},{"bar_max_age_ms":0},{"pulse":{"confirmation":1}},{"secret":"not allowed"}]:
            with self.subTest(bad=bad),self.assertRaises(ValueError):
                self.app.start(bad)
        with self.assertRaises(ValueError):
            self.app.add_note({"title":"", "hypothesis":"No title"})

    def test_real_record_path_with_controlled_unit_fixture(self):
        current=self.app.start({"symbols":["NVDA"]})
        ts=datetime(2026,1,5,14,30,tzinfo=timezone.utc)
        self.app.collector.ingest({"T":"b","S":"NVDA","t":ts.isoformat(),"c":100,"v":2},
                                  epoch_ns(ts+timedelta(minutes=1))+100_000_000)
        run=self.app.runs()[0]
        self.assertEqual(run["run_id"],current["run_id"])
        self.assertEqual(run["bars"],1)
        self.assertEqual(run["observations"],1)


    def test_empty_review_has_no_knowledge_or_adaptation(self):
        current=self.app.start({"symbols":["NVDA"]})
        run=current["run_id"]
        self.assertIsNone(self.app.review(run)["report"])
        self.app.stop_capture()
        report=self.app.review(run)["report"]
        self.assertEqual(report["observations"],0)
        self.assertIn("No committed observations",report["interpretation"])
        self.assertEqual(report["adaptation_status"],"locked")
        self.assertIsNone(report["proposal"])
        self.app.stop_capture()
        self.assertEqual(self.app.review(run)["report"],report)

    def test_review_decisions_append_without_changing_settings(self):
        current=self.app.start({"symbols":["NVDA"],"pulse":{"span":4}})
        run=current["run_id"]
        payload={"run_id":run,"decision":"accept","interpretation":"","next_experiment":"Collect more evidence."}
        with self.assertRaises(ValueError): self.app.decide_review(payload)
        ts=datetime(2026,1,5,14,30,tzinfo=timezone.utc)
        self.app.collector.ingest({"T":"b","S":"NVDA","t":ts.isoformat(),"c":100,"v":2},
                                  epoch_ns(ts+timedelta(minutes=1))+100_000_000)
        self.app.stop_capture()
        first=self.app.review(run)["report"]
        self.assertEqual(first["accepted_bars"],1)
        self.assertTrue(all(s["usable"]==0 for s in first["outcomes"]))
        one=self.app.decide_review(payload)
        self.assertEqual(one["decisions"][0]["decision"],"accept")
        with self.assertRaises(ValueError): self.app.decide_review({**payload,"decision":"correct"})
        with self.assertRaises(ValueError): self.app.decide_review({**payload,"decision":"approve_adaptation"})
        two=self.app.decide_review({**payload,"decision":"correct","interpretation":"No basis for a causal conclusion."})
        self.assertEqual([d["decision"] for d in two["decisions"]],["correct","accept"])
        self.assertEqual(two["report"],first)
        self.assertEqual(self.app.snapshot()["config"]["span"],4)
        self.assertFalse(self.app.snapshot()["capture_running"])
