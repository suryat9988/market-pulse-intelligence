"""Session lifecycle and local research notebook, independent of the HTTP layer."""
from dataclasses import replace
import json
import re
import sqlite3
import threading
import time

from .config import Settings
from .engine import Config
from .live import Collector, iso_ns
from .provider import AlpacaStream
from .research import evaluate
from .review import generate_review, read_review
from .evidence import live_packet, review_packet


class Conflict(RuntimeError):
    pass


def text_field(value, name, max_length, required=True):
    if not isinstance(value, str):
        raise ValueError(f"{name} must be text.")
    cleaned = value.strip()
    if required and not cleaned:
        raise ValueError(f"{name} is required.")
    if len(cleaned) > max_length:
        raise ValueError(f"{name} exceeds {max_length} characters.")
    return cleaned


class Application:
    def __init__(self, settings: Settings, *, auto_connect=False, stream_factory=AlpacaStream, ai_read=False):
        self.ai_read=ai_read
        self.defaults = settings
        self.settings = settings
        self.lock = threading.RLock()
        self.stream_factory = stream_factory
        self.collector = Collector(settings)
        self.stream = stream_factory(settings, self.collector)
        if auto_connect:
            self.stream.start()
        else:
            self.collector.status("offline", "Local workspace is ready. Start a capture when credentials are configured.")

    def snapshot(self):
        with self.lock:
            data = self.collector.snapshot()
            data["version"] = "0.3.0"
            data["credentials_configured"] = bool(self.settings.key and self.settings.secret)
            data["capture_running"] = bool(self.stream.thread and self.stream.thread.is_alive())
            data["bar_max_age_ms"] = self.settings.bar_max_age_ms
            data["ai_read_enabled"] = self.ai_read
            return data

    def live_evidence(self, symbol="", limit=5):
        if not self.ai_read:
            raise PermissionError("AI read interface is disabled. Enable --ai-read at startup.")
        return live_packet(self.snapshot(),symbol,limit)

    def evidence_review(self, run_id=""):
        if not self.ai_read:
            raise PermissionError("AI read interface is disabled. Enable --ai-read at startup.")
        if run_id and (not isinstance(run_id,str) or not re.fullmatch(r"[0-9a-f]{32}",run_id)):
            raise ValueError("Choose a recorded run.")
        db=self._db(readonly=True)
        try:
            if run_id:
                row=db.execute("SELECT report_json FROM session_reviews WHERE run_id=?",(run_id,)).fetchone()
            else:
                row=db.execute("SELECT run_id,report_json FROM session_reviews ORDER BY created_ns DESC LIMIT 1").fetchone()
                if row: run_id=row["run_id"]
            if not row:
                return {"schema":"mpi-evidence-v1","packet_type":"completed_session_review",
                        "asset":self.settings.asset,"status":"no_completed_review"}
            counts={r["decision"]:r["n"] for r in db.execute(
                "SELECT decision,COUNT(*) n FROM review_decisions WHERE run_id=? GROUP BY decision",(run_id,))}
            return review_packet(json.loads(row["report_json"]),counts)
        finally:
            db.close()

    def start(self, request):
        if not isinstance(request, dict):
            raise ValueError("Expected capture settings object.")
        if set(request)-{"symbols","feed","pulse","bar_max_age_ms","capture_trades"}:
            raise ValueError("Unknown capture setting. Credentials and storage are configured locally, not via the API.")
        with self.lock:
            if self.stream.thread and self.stream.thread.is_alive():
                raise Conflict("Stop the current capture before starting another session.")
            symbols = request.get("symbols", list(self.settings.symbols))
            if not isinstance(symbols, list) or any(not isinstance(s,str) for s in symbols):
                raise ValueError("symbols must be a list of tickers.")
            pulse = request.get("pulse", {})
            if not isinstance(pulse, dict):
                raise ValueError("pulse must be an object.")
            base_config = self.settings.pulse
            new_config = replace(base_config, **pulse)
            bar_max = request.get("bar_max_age_ms", self.settings.bar_max_age_ms)
            if type(bar_max) is not int or not 100 <= bar_max <= 60_000:
                raise ValueError("Bar delivery age limit must be 100–60,000 ms.")
            new_settings = replace(self.settings, symbols=tuple(s.strip().upper() for s in symbols),
                                   feed=request.get("feed",self.settings.feed), pulse=new_config,
                                   bar_max_age_ms=bar_max, capture_trades=request.get("capture_trades", self.settings.capture_trades))
            # Create and initialize successor state before discarding earlier state.
            successor = Collector(new_settings)
            new_stream = self.stream_factory(new_settings, successor)
            self.collector.close()
            self.settings = new_settings
            self.collector = successor
            self.stream = new_stream
            self.stream.start()
            return self.snapshot()

    def stop_capture(self):
        with self.lock:
            prior_phase = self.collector.phase
            if not self.stream.close():
                self.collector.status("stopping", "Waiting for the provider connection to close. Try again shortly.")
                raise Conflict("Connection is still stopping; do not start a second stream.")
            self.collector.status("stopped", "Capture stopped. Previously observed values remain visible; they are not live.")
            # No further provider events can arrive; run evaluation outside the
            # capture path and persist the immutable factual report once.
            generate_review(self.settings.database, self.collector.run_id, prior_phase if prior_phase in ("rejected","storage_error","capture_error","credentials_required","dependency_required") else self.collector.phase)
            return self.snapshot()

    def review(self, run_id):
        if not isinstance(run_id,str) or not re.fullmatch(r"[0-9a-f]{32}",run_id):
            raise ValueError("Choose a recorded run.")
        db=self._db(readonly=True)
        try:
            if db.execute("SELECT 1 FROM runs WHERE run_id=?",(run_id,)).fetchone() is None:
                raise ValueError("Recorded run not found.")
            return read_review(db, run_id)
        finally:
            db.close()

    def decide_review(self, request):
        if not isinstance(request,dict) or set(request)!={"run_id","decision","interpretation","next_experiment"}:
            raise ValueError("Expected run, decision, interpretation and next experiment.")
        run_id=request["run_id"]
        if not isinstance(run_id,str) or not re.fullmatch(r"[0-9a-f]{32}",run_id):
            raise ValueError("Choose a recorded run.")
        decision=request["decision"]
        if decision not in ("accept","correct","defer"):
            raise ValueError("Choose accept, correct, or defer.")
        interpretation=text_field(request["interpretation"],"Interpretation or correction",3000,decision=="correct")
        next_experiment=text_field(request["next_experiment"],"Next experiment",2000,False)
        db=self._db()
        try:
            with db:
                if db.execute("SELECT 1 FROM session_reviews WHERE run_id=?",(run_id,)).fetchone() is None:
                    raise ValueError("Stop the capture and review its factual report first.")
                db.execute("INSERT INTO review_decisions(run_id,created_ns,decision,interpretation,next_experiment) VALUES(?,?,?,?,?)",
                           (run_id,time.time_ns(),decision,interpretation,next_experiment))
            return read_review(db,run_id)
        finally:
            db.close()

    def _db(self, readonly=False):
        path=self.settings.database.resolve()
        if readonly:
            db=sqlite3.connect(path.as_uri()+"?mode=ro",uri=True, timeout=5)
        else:
            db=sqlite3.connect(path, timeout=5)
        db.row_factory=sqlite3.Row
        return db

    def runs(self):
        db=self._db(readonly=True)
        try:
            rows=db.execute("""SELECT r.*,
              (SELECT COUNT(*) FROM observations o WHERE o.run_id=r.run_id) AS observations,
              (SELECT COUNT(*) FROM observations o WHERE o.run_id=r.run_id AND o.disposition='accepted_bar') AS bars,
              (SELECT COUNT(*) FROM pulses p WHERE p.run_id=r.run_id) AS pulses
              FROM runs r ORDER BY r.started_ns DESC LIMIT 100""").fetchall()
            results=[]
            for r in rows:
                setting=json.loads(r["settings_json"])
                results.append({"run_id":r["run_id"],"started":iso_ns(r["started_ns"]),
                                "symbols":setting.get("symbols",[]),"feed":setting.get("feed"),"asset":setting.get("asset","equity"),
                                "config":setting.get("pulse",{}),"observations":r["observations"],
                                "bars":r["bars"],"pulses":r["pulses"]})
            return results
        finally:
            db.close()

    def research(self, run_id, symbol):
        if not isinstance(run_id,str) or not re.fullmatch(r"[0-9a-f]{32}",run_id):
            raise ValueError("Choose a recorded run.")
        if symbol and not self.settings.valid_symbol(symbol):
            raise ValueError("Invalid symbol.")
        db=self._db(readonly=True)
        try:
            if db.execute("SELECT 1 FROM runs WHERE run_id=?",(run_id,)).fetchone() is None:
                raise ValueError("Recorded run not found.")
        finally:
            db.close()
        return evaluate(self.settings.database, symbol or None, run_id)

    def add_note(self, request):
        if not isinstance(request,dict) or set(request)-{"run_id","title","hypothesis","evidence","next_step"}:
            raise ValueError("Invalid note fields.")
        run_id=request.get("run_id")
        if run_id is not None and not isinstance(run_id,str):
            raise ValueError("Invalid run.")
        title=text_field(request.get("title",""),"Title",160)
        hypothesis=text_field(request.get("hypothesis",""),"Hypothesis",5000)
        evidence=text_field(request.get("evidence",""),"Evidence / counterevidence",5000,False)
        next_step=text_field(request.get("next_step",""),"Next experiment",2000,False)
        created_ns=time.time_ns()
        db=self._db()
        try:
            with db:
                if run_id and db.execute("SELECT 1 FROM runs WHERE run_id=?",(run_id,)).fetchone() is None:
                    raise ValueError("Selected run does not exist.")
                cur=db.execute("INSERT INTO notes(run_id,created_ns,title,hypothesis,evidence,next_step) VALUES(?,?,?,?,?,?)",
                               (run_id,created_ns,title,hypothesis,evidence,next_step))
            return {"id":cur.lastrowid,"run_id":run_id,"created":iso_ns(created_ns),"title":title,
                    "hypothesis":hypothesis,"evidence":evidence,"next_step":next_step}
        finally:
            db.close()

    def notes(self):
        db=self._db(readonly=True)
        try:
            return [{"id":r["id"],"run_id":r["run_id"],"created":iso_ns(r["created_ns"]),"title":r["title"],
                     "hypothesis":r["hypothesis"],"evidence":r["evidence"],"next_step":r["next_step"]}
                    for r in db.execute("SELECT * FROM notes ORDER BY created_ns DESC LIMIT 100")]
        finally:
            db.close()

    def close(self):
        with self.lock:
            if self.stream.close():
                self.collector.close()
