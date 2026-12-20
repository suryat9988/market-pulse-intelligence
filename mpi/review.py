"""Evidence-only review of an explicitly stopped session.

No AI predictions, configuration changes or knowledge promotion.
"""
import json
import sqlite3
import time

from .live import iso_ns
from .research import evaluate


def generate_review(path, run_id, final_phase):
    """Persist a single immutable factual review of the closed run."""
    db = sqlite3.connect(path, timeout=5)
    db.row_factory = sqlite3.Row
    try:
        existing = db.execute("SELECT report_json FROM session_reviews WHERE run_id=?", (run_id,)).fetchone()
        if existing:
            return json.loads(existing["report_json"])
        run = db.execute("SELECT * FROM runs WHERE run_id=?", (run_id,)).fetchone()
        if run is None:
            raise ValueError("Recorded run not found.")
        settings = json.loads(run["settings_json"])
        counts = {r["disposition"]: r["n"] for r in db.execute(
            "SELECT disposition,COUNT(*) n FROM observations WHERE run_id=? GROUP BY disposition", (run_id,))}
        span = db.execute("SELECT MIN(received_ns), MAX(received_ns) FROM observations WHERE run_id=?", (run_id,)).fetchone()
        study = evaluate(path, run_id=run_id)
        observed = sum(counts.values())
        accepted = counts.get("accepted_bar", 0)
        pulse_count = len(study["events"])
        report = {
            "run_id": run_id, "created": iso_ns(time.time_ns()), "started": iso_ns(run["started_ns"]),
            "first_received": iso_ns(span[0]), "last_received": iso_ns(span[1]),
            "final_phase": final_phase, "symbols": settings["symbols"], "feed": settings["feed"], "asset":settings.get("asset","equity"),
            "config": settings["pulse"], "capture_trades": settings.get("capture_trades", True),
            "observations": observed, "accepted_bars": accepted, "dispositions": counts,
            "pulses": pulse_count,
            "outcomes": [{**s, "missing": pulse_count - s["usable"]} for s in study["summary"]],
            "intraday": study["intraday"],
            "interpretation": (
                "No committed observations. No market behavior can be assessed." if not observed else
                "No accepted minute bars. No pulse conclusions can be drawn." if not accepted else
                "No qualifying pulses were confirmed in the accepted data." if not pulse_count else
                f"{pulse_count} observed pulse(s); available forward outcomes are descriptive, not a validated prediction."
            ),
            "limitations": [
                "Provider coverage, disconnects and missing observations can limit inference.",
                "A matched descriptive baseline is not independent validation; no calibrated probability has been established.",
                "Forward windows may overlap. This review does not establish market causation or a predictive edge.",
            ],
            "knowledge_status": "tentative_observation_only",
            "adaptation_status": "locked",
            "proposal": None,
        }
        if report["asset"]=="crypto":
            report["limitations"].append("Crypto bars may include quote midpoints even without trades. Reported price ranges are feed observations, not guaranteed trade prices; UTC day end is not a market close.")
        # Idempotent on repeated stop/requests. No overwrite of the first review.
        with db:
            db.execute("INSERT OR IGNORE INTO session_reviews VALUES(?,?,?)",
                       (run_id,time.time_ns(),json.dumps(report,allow_nan=False)))
        saved=db.execute("SELECT report_json FROM session_reviews WHERE run_id=?",(run_id,)).fetchone()
        return json.loads(saved["report_json"])
    finally:
        db.close()


def read_review(db, run_id):
    row = db.execute("SELECT report_json FROM session_reviews WHERE run_id=?", (run_id,)).fetchone()
    if row is None:
        return {"report": None, "decisions": []}
    decisions = [
        {"id": r["id"], "created": iso_ns(r["created_ns"]), "decision": r["decision"],
         "interpretation": r["interpretation"], "next_experiment": r["next_experiment"]}
        for r in db.execute("SELECT * FROM review_decisions WHERE run_id=? ORDER BY id DESC LIMIT 50", (run_id,))
    ]
    return {"report": json.loads(row["report_json"]), "decisions": decisions}
