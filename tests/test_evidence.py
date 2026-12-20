"""Controlled fixtures; not application market data."""
import asyncio
from datetime import datetime,timedelta,timezone
import importlib.util
import json
from pathlib import Path
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch
from urllib.request import urlopen
from urllib.error import HTTPError
from http.server import ThreadingHTTPServer

from mpi.ai_bridge import read_packet
from mpi.application import Application
from mpi.config import Settings
from mpi.crypto_engine import CryptoConfig
from mpi.live import epoch_ns
from mpi.server import Handler


class EvidenceTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.app=Application(Settings(asset="crypto",feed="crypto_us",symbols=("BTC/USD",),
            database=Path(self.temp.name)/"crypto.sqlite3",pulse=CryptoConfig(span=1,lookback=5,confirmation=2),
            key="DO_NOT_EXPOSE_KEY",secret="DO_NOT_EXPOSE_SECRET"),ai_read=True)
        self.server=ThreadingHTTPServer(("127.0.0.1",0),Handler)
        self.server.app=self.app
        self.thread=threading.Thread(target=self.server.serve_forever,daemon=True)
        self.thread.start()
        self.url=f"http://127.0.0.1:{self.server.server_port}"
        self.ports={"crypto":self.server.server_port,"equity":self.server.server_port}
    def tearDown(self):
        self.server.shutdown();self.server.server_close();self.thread.join()
        self.app.close();self.temp.cleanup()

    def capture(self):
        base=datetime(2026,1,10,23,50,tzinfo=timezone.utc)
        for i in range(18):
            ts=base+timedelta(minutes=i)
            receipt=epoch_ns(ts+timedelta(minutes=1))+100_000_000
            price=100 if i<8 else 101 if i==8 else 104 if i==9 else 104+i
            raw={"T":"b","S":"BTC/USD","t":ts.isoformat(),"c":price,"v":1,"h":price+.5,"l":price-.5,"private_marker":"NEVER_EXPORT"}
            with patch("mpi.live.time.time_ns",return_value=receipt+1_000_000):
                self.app.collector.ingest(raw,receipt)

    def test_opt_in_and_no_cross_asset_read(self):
        self.app.ai_read=False
        with self.assertRaises(HTTPError) as error:
            urlopen(self.url+"/api/evidence/live")
        self.assertEqual(error.exception.code,403); error.exception.close()
        self.app.ai_read=True
        self.assertEqual(read_packet("equity","live",{},self.ports)["status"],"unavailable")
        with self.assertRaises(HTTPError) as error:
            urlopen(self.url+"/api/evidence/live?limit=100")
        self.assertEqual(error.exception.code,400);error.exception.close()

    def test_live_packet_no_prices_outcomes_credentials_or_raw_payload(self):
        self.capture()
        packet=read_packet("crypto","live",{"symbol":"BTC/USD","limit":1},self.ports)
        self.assertEqual(packet["packet_type"],"live_observations")
        self.assertEqual(packet["asset"],"crypto")
        self.assertEqual(packet["execution"],"not_available")
        signals=packet["symbols"][0]["recent_signals"]
        self.assertEqual(len(signals),1)
        self.assertIn("event_key",signals[0])
        self.assertEqual(signals[0]["hypotheses"]["version"],"crypto-v1")
        result=json.dumps(packet)
        for forbidden in ("DO_NOT_EXPOSE","NEVER_EXPORT",'"price"','"close"','"outcomes"','"raw_json"'):
            self.assertNotIn(forbidden,result)

    def test_review_explicit_missing_and_private_notes_excluded(self):
        self.assertEqual(read_packet("crypto","review",{},self.ports)["status"],"no_completed_review")
        self.capture();run=self.app.collector.run_id
        self.app.stop_capture()
        self.app.decide_review({"run_id":run,"decision":"correct","interpretation":"PRIVATE_CORRECTION_TEXT","next_experiment":"PRIVATE_NEXT_STEP"})
        self.app.add_note({"run_id":run,"title":"PRIVATE_TITLE","hypothesis":"PRIVATE_HYPOTHESIS","evidence":"","next_step":""})
        packet=read_packet("crypto","review",{},self.ports)
        self.assertEqual(packet["run_id"],run)
        self.assertEqual(packet["review_decision_counts"],{"correct":1})
        self.assertGreater(packet["horizons"][0]["matched"],0)
        self.assertNotIn("PRIVATE_",json.dumps(packet))
        self.assertEqual(packet["adaptation_status"],"locked")

    @unittest.skipUnless(importlib.util.find_spec("mcp"),"Optional MCP SDK not installed")
    def test_stdio_mcp_integration(self):
        from mcp import ClientSession, StdioServerParameters
        from mcp.client.stdio import stdio_client
        async def check():
            params=StdioServerParameters(command=sys.executable,args=[
                "-m","mpi.ai_bridge","--crypto-port",str(self.server.server_port)])
            async with stdio_client(params) as (read,write):
                async with ClientSession(read,write) as session:
                    await session.initialize()
                    listing=await session.list_tools()
                    self.assertEqual({t.name for t in listing.tools},{"latest_market_evidence","completed_session_evidence"})
                    self.assertTrue(all(t.annotations.readOnlyHint for t in listing.tools))
                    result=await session.call_tool("latest_market_evidence",{"asset":"crypto","symbol":"BTC/USD","limit":1})
                    self.assertFalse(result.isError)
                    content=json.dumps(result.model_dump())
                    self.assertIn("live_observations",content)
                    self.assertNotIn("DO_NOT_EXPOSE",content)
        asyncio.run(check())
