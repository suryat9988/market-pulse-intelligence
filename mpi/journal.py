"""Append-only local event journal (SQLite). No credentials or broker actions."""
from pathlib import Path
import json
import sqlite3


class Journal:
    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(path, check_same_thread=False)
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.executescript("""
        CREATE TABLE IF NOT EXISTS runs (
            run_id TEXT PRIMARY KEY, started_ns INTEGER NOT NULL,
            settings_json TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS observations (
            id INTEGER PRIMARY KEY, run_id TEXT NOT NULL, received_ns INTEGER NOT NULL,
            kind TEXT NOT NULL, symbol TEXT NOT NULL, exchange_time TEXT,
            age_ms REAL, disposition TEXT NOT NULL, raw_json TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS observations_run_symbol
            ON observations(run_id, symbol, received_ns);
        CREATE TABLE IF NOT EXISTS pulses (
            id INTEGER PRIMARY KEY, run_id TEXT NOT NULL,
            observation_id INTEGER NOT NULL, symbol TEXT NOT NULL,
            detected_ns INTEGER NOT NULL, payload_json TEXT NOT NULL,
            UNIQUE(observation_id)
        );
        CREATE INDEX IF NOT EXISTS pulses_run_symbol ON pulses(run_id, symbol);
        CREATE INDEX IF NOT EXISTS observations_accepted_run
            ON observations(run_id, id) WHERE disposition='accepted_bar';
        CREATE TABLE IF NOT EXISTS session_reviews (
            run_id TEXT PRIMARY KEY, created_ns INTEGER NOT NULL, report_json TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS review_decisions (
            id INTEGER PRIMARY KEY, run_id TEXT NOT NULL, created_ns INTEGER NOT NULL,
            decision TEXT NOT NULL CHECK(decision IN ('accept','correct','defer')),
            interpretation TEXT NOT NULL, next_experiment TEXT NOT NULL,
            FOREIGN KEY(run_id) REFERENCES session_reviews(run_id)
        );
        CREATE TABLE IF NOT EXISTS notes (
            id INTEGER PRIMARY KEY, run_id TEXT, created_ns INTEGER NOT NULL,
            title TEXT NOT NULL, hypothesis TEXT NOT NULL, evidence TEXT NOT NULL,
            next_step TEXT NOT NULL
        );
        """)

    def begin(self, run_id, started_ns, settings):
        with self.db:
            # Serialize check and insert so two asset processes cannot share a journal.
            self.db.execute("BEGIN IMMEDIATE")
            assets={json.loads(row[0]).get("asset","equity") for row in self.db.execute("SELECT settings_json FROM runs")}
            if assets and assets!={settings.get("asset","equity")}:
                raise ValueError("Asset journal mismatch. Use separate equity and crypto databases.")
            self.db.execute("INSERT INTO runs VALUES(?,?,?)",
                            (run_id, started_ns, json.dumps(settings, allow_nan=False)))

    def record_batch(self, records):
        """One durable transaction per bounded batch; pulse and observation stay atomic."""
        with self.db:
            for record in records:
                self._record(*record)

    def _record(self, run_id, received_ns, kind, symbol, exchange_time, age_ms, disposition, raw, pulse, detected_ns):
        cur = self.db.execute(
            "INSERT INTO observations(run_id,received_ns,kind,symbol,exchange_time,age_ms,disposition,raw_json) VALUES(?,?,?,?,?,?,?,?)",
            (run_id, received_ns, kind, symbol, exchange_time, age_ms, disposition, json.dumps(raw, separators=(",", ":")))
        )
        if pulse is not None:
            self.db.execute("INSERT INTO pulses(run_id,observation_id,symbol,detected_ns,payload_json) VALUES(?,?,?,?,?)",
                            (run_id, cur.lastrowid, symbol, detected_ns, json.dumps(pulse, allow_nan=False)))

    def close(self):
        self.db.close()
