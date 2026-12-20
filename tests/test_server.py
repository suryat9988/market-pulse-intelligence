import json
import tempfile
import threading
import unittest
from pathlib import Path
from http.server import ThreadingHTTPServer
from urllib.request import urlopen, Request
from urllib.error import HTTPError
from mpi.server import Handler
from mpi.live import Collector
from mpi.config import Settings


class ServerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.collector = Collector(Settings(database=Path(cls.temp.name)/"test.sqlite3"))
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        cls.server.collector = cls.collector
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.base = f"http://127.0.0.1:{cls.server.server_port}"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join()
        cls.collector.close()
        cls.temp.cleanup()

    def post(self, body):
        req = Request(self.base+"/api/analyze", data=json.dumps(body).encode(), headers={"Content-Type":"application/json"})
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
        self.assertEqual(data["phase"],"idle")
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
