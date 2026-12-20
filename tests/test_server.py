import json
import tempfile
import threading
import unittest
from pathlib import Path
from http.server import ThreadingHTTPServer
from urllib.request import urlopen, Request
from urllib.error import HTTPError
from mpi.server import Handler
from mpi.application import Application
from mpi.config import Settings


class ServerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.app = Application(Settings(database=Path(cls.temp.name)/"test.sqlite3"))
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        cls.server.app = cls.app
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.base = f"http://127.0.0.1:{cls.server.server_port}"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join()
        cls.app.close()
        cls.temp.cleanup()

    def post(self, body, path="/api/analyze", extra_headers=None):
        req = Request(self.base+path, data=json.dumps(body).encode(), headers={"Content-Type":"application/json", **(extra_headers or {})})
        with urlopen(req, timeout=5) as r:
            return json.load(r)

    def test_health_and_assets(self):
        with urlopen(self.base+"/api/health") as r:
            self.assertEqual(json.load(r)["status"],"ok")
        for path in ("/","/style.css","/app.js"):
            with urlopen(self.base+path) as r:
                self.assertTrue(r.read())

    def test_empty_live_state(self):
        with urlopen(self.base+"/api/live") as r:
            data=json.load(r)
        self.assertIn(data["phase"],["offline","credentials_required","stopped"])
        self.assertTrue(all(s["trade"] is None and s["bar"] is None for s in data["symbols"]))
        self.assertNotIn("secret",data)

    def test_no_synthetic_source(self):
        with self.assertRaises(HTTPError) as cm:
            self.post({"source":"synthetic"})
        self.assertEqual(cm.exception.code,400)
        cm.exception.close()

    def test_invalid_config(self):
        with self.assertRaises(HTTPError) as cm:
            self.post({"source":"csv","config":{"span":0}})
        self.assertEqual(cm.exception.code,400)
        cm.exception.close()

    def test_local_csv(self):
        data=self.post({"source":"csv","csv":"timestamp,close,volume\n2026-01-05T14:30:00Z,100,12\n2026-01-05T14:31:00Z,101,17"})
        self.assertIn("CSV",data["source"])
        self.assertEqual(len(data["rows"]),2)

    def test_run_study_and_notes(self):
        with urlopen(self.base+"/api/runs") as r:
            runs=json.load(r)["runs"]
        self.assertTrue(runs)
        run=runs[0]["run_id"]
        study=json.load(urlopen(self.base+"/api/research?run="+run))
        self.assertEqual(study["events"],[])
        self.assertEqual(len(study["summary"]),4)
        note=self.post({"run_id":run,"title":"Assess observed evidence","hypothesis":"An observation could persist.","evidence":"","next_step":"Compare prior and later observations."},"/api/notes")
        with urlopen(self.base+"/api/notes") as r:
            notes=json.load(r)["notes"]
        self.assertEqual(notes[0]["id"],note["id"])

    def test_loopback_origin_protection(self):
        with self.assertRaises(HTTPError) as cm:
            self.post({"title":"External","hypothesis":"Should not write"},"/api/notes",{"Origin":"https://untrusted.example"})
        self.assertEqual(cm.exception.code,403)
        cm.exception.close()

    def test_lifecycle_unconfigured(self):
        data=self.post({"symbols":["NVDA","SPY"],"feed":"iex","pulse":{"span":4}},"/api/session/start")
        self.assertEqual(data["phase"],"credentials_required")
        self.assertEqual(data["config"]["span"],4)
        self.assertFalse(data["capture_running"])
        stopped=self.post({},"/api/session/stop")
        self.assertEqual(stopped["phase"],"stopped")

    def test_credentials_never_accepted_from_browser(self):
        with self.assertRaises(HTTPError) as cm:
            self.post({"key":"blocked","secret":"blocked"},"/api/session/start")
        self.assertEqual(cm.exception.code,400)
        cm.exception.close()

    def test_invalid_study_run(self):
        with self.assertRaises(HTTPError) as cm:
            urlopen(self.base+"/api/research?run=invalid")
        self.assertEqual(cm.exception.code,400)
        cm.exception.close()

    def test_review_api_and_no_adaptation_endpoint(self):
        data=self.post({"symbols":["NVDA"]},"/api/session/start")
        self.post({},"/api/session/stop")
        run=data["run_id"]
        with urlopen(self.base+"/api/review?run="+run) as r:
            report=json.load(r)["report"]
        self.assertEqual(report["adaptation_status"],"locked")
        saved=self.post({"run_id":run,"decision":"defer","interpretation":"","next_experiment":"Collect real data."},"/api/review/decision")
        self.assertEqual(saved["decisions"][0]["decision"],"defer")
        self.assertEqual(saved["report"],report)
        with self.assertRaises(HTTPError) as cm:
            self.post({"approved":True},"/api/adapt")
        self.assertEqual(cm.exception.code,404)
        cm.exception.close()
