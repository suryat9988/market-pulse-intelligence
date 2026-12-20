"""Alpaca read-only WebSocket adapter. It never invokes a brokerage endpoint."""
import json
import sqlite3
import threading
import time
from .config import Settings
from .live import Collector


class ProviderRejected(RuntimeError):
    pass


class AlpacaStream:
    def __init__(self, settings: Settings, collector: Collector):
        self.settings = settings
        self.collector = collector
        self.stop = threading.Event()
        self.thread = None

    def start(self):
        if not self.settings.key or not self.settings.secret:
            self.collector.status("credentials_required", "Set data credentials in your local .env and restart.")
            return
        self.thread = threading.Thread(target=self._run, daemon=True, name="alpaca-stream")
        self.thread.start()

    @staticmethod
    def _decode(message):
        data = json.loads(message)
        if not isinstance(data, list) or any(not isinstance(x, dict) for x in data):
            raise ValueError("Unexpected market-data message.")
        return data

    @staticmethod
    def _check_error(messages):
        for msg in messages:
            if msg.get("T") == "error":
                code = str(msg.get("code", "unknown"))
                # Never display raw provider errors: they may contain sensitive input.
                if not code.isdigit():
                    code = "unknown"
                if code == "407":
                    raise ProviderRejected("Provider reports slow client (407). Capture stopped; reduce symbols or use bars-only mode.")
                if code == "406":
                    raise ProviderRejected("Provider connection limit reached (406). Close other market-data sessions before retrying.")
                raise ProviderRejected("Provider rejected connection/subscription (code " + code + "). Check credentials and feed entitlement.")

    def _session(self, connect):
        endpoint = ("wss://stream.data.alpaca.markets/v1beta3/crypto/us" if self.settings.asset=="crypto"
                    else "wss://stream.data.alpaca.markets/v2/" + self.settings.feed)
        self.collector.status("connecting", "Opening secure market-data WebSocket.")
        with connect(endpoint, open_timeout=10, close_timeout=2, ping_interval=20, ping_timeout=10, max_queue=16, max_size=1024*1024) as ws:
            welcome = self._decode(ws.recv(timeout=10))
            self._check_error(welcome)
            ws.send(json.dumps({"action":"auth","key":self.settings.key,"secret":self.settings.secret}))
            auth = self._decode(ws.recv(timeout=10))
            self._check_error(auth)
            if not any(x.get("T") == "success" and x.get("msg") == "authenticated" for x in auth):
                raise ProviderRejected("Provider did not confirm authentication.")
            symbols = list(self.settings.symbols)
            channels = {"bars": symbols, "updatedBars": symbols}
            if self.settings.capture_trades:
                channels["trades"] = symbols
            ws.send(json.dumps({"action":"subscribe", **channels}))
            self.collector.status("subscribing","Awaiting subscription confirmation.")
            deadline = time.monotonic()+10
            while not self.stop.is_set():
                if time.monotonic() >= deadline:
                    raise ProviderRejected("Provider did not confirm the requested subscription.")
                raw = ws.recv(timeout=max(.1,deadline-time.monotonic()))
                received_ns = time.time_ns()
                messages = self._decode(raw)
                self._check_error(messages)
                confirmed = any(x.get("T")=="subscription" and all(set(tickers)<=set(x.get(channel, [])) for channel, tickers in channels.items()) for x in messages)
                if confirmed:
                    detail = "Subscribed to " + ("trades, " if self.settings.capture_trades else "") + "minute bars and bar revisions." + (" Crypto feed operates continuously; bars may include quote midpoints." if self.settings.asset=="crypto" else " Quiet outside active sessions.")
                    self.collector.status("streaming", detail)
                    self.collector.ingest_batch([event for event in messages if event.get("S")], received_ns)
                    break
            while not self.stop.is_set():
                try:
                    raw = ws.recv(timeout=1)
                    received_ns = time.time_ns()
                except TimeoutError:
                    continue
                messages = self._decode(raw)
                self._check_error(messages)
                self.collector.ingest_batch([event for event in messages if event.get("S")], received_ns)

    def _run(self):
        try:
            from websockets.sync.client import connect
        except ImportError:
            self.collector.status("dependency_required", "Install requirements.txt to enable the WebSocket adapter.")
            return
        delay = 1
        while not self.stop.is_set():
            try:
                self._session(connect)
            except ProviderRejected as exc:
                self.collector.status("rejected", str(exc))
                return
            except sqlite3.Error:
                self.collector.status("storage_error", "Capture stopped: SQLite write failed. Check disk space and database.")
                return
            except Exception as exc:
                if self.collector.failed:
                    return
                self.collector.status("reconnecting", f"Connection interrupted ({type(exc).__name__}); retry in {delay}s.")
                if self.stop.wait(delay):
                    break
                delay = min(delay*2, 30)
        self.collector.status("stopped", "Capture stopped.")

    def close(self):
        self.stop.set()
        if self.thread:
            self.thread.join(timeout=15)
        return not (self.thread and self.thread.is_alive())
