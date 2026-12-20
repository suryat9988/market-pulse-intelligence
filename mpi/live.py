"""Live capture and causal pulse detection, separated from future-label research."""
from collections import Counter, deque
from dataclasses import asdict
from datetime import datetime, timedelta, timezone
import json
import math
import sqlite3
import threading
import time
import uuid

from .config import Settings
from .data import Bar
from .engine import features, detect_pulses
from .journal import Journal
from .hypotheses import VERSION as HYPOTHESIS_VERSION, freeze_predictions
from . import crypto_engine

UTC = timezone.utc
MAX_BATCH_EVENTS = 128


def parse_timestamp(value: str) -> datetime:
    ts = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if ts.tzinfo is None or ts.utcoffset() is None:
        raise ValueError("Timezone is required.")
    return ts.astimezone(UTC)


def epoch_ns(ts: datetime) -> int:
    delta = ts - datetime(1970, 1, 1, tzinfo=UTC)
    return (delta.days * 86400 + delta.seconds) * 1_000_000_000 + delta.microseconds * 1000


def iso_ns(ns: int | None) -> str | None:
    return datetime.fromtimestamp(ns / 1e9, UTC).isoformat() if ns is not None else None


def percentiles(values) -> dict:
    values = sorted(values)
    def p(frac):
        return round(values[max(0, math.ceil(len(values)*frac)-1)], 3) if values else None
    return {"n": len(values), "p50": p(.5), "p95": p(.95), "p99": p(.99)}


def finite_number(value, *, positive=False):
    val = float(value)
    if not math.isfinite(val) or (val <= 0 if positive else val < 0):
        raise ValueError("Invalid numeric market value.")
    return val


class SymbolState:
    def __init__(self):
        self.bars = []
        self.rows = []
        self.pulses = deque(maxlen=100)
        self.last_trade = None
        self.last_bar = None
        self.seen_bar = None
        self.gaps = 0
        self.segment = 0
        self.trade_ages = deque(maxlen=2000)
        self.bar_ages = deque(maxlen=500)
        self.counts = Counter()


class Collector:
    def __init__(self, settings: Settings):
        self.settings = settings
        self.lock = threading.RLock()
        self.journal = Journal(settings.database)
        self.run_id = uuid.uuid4().hex
        self.started_ns = time.time_ns()
        self.states = {s: SymbolState() for s in settings.symbols}
        self.phase = "idle"
        self.detail = "Not connected. No fabricated prices are displayed."
        self.last_received_ns = None
        self.processing = deque(maxlen=2000)
        self.commit_ms = deque(maxlen=2000)
        self.failed = False
        self.counts = Counter()
        try:
            self.journal.begin(self.run_id, self.started_ns, {
            "symbols": settings.symbols, "provider": "alpaca", "feed": settings.feed, "asset":settings.asset,
            "pulse": asdict(settings.pulse), "bar_max_age_ms": settings.bar_max_age_ms,
            "clock_skew_ms": settings.clock_skew_ms, "capture_trades": settings.capture_trades,
            "max_batch_events": MAX_BATCH_EVENTS, "hypothesis_version": crypto_engine.VERSION if settings.asset=="crypto" else HYPOTHESIS_VERSION
            })
        except Exception:
            self.journal.close()
            raise

    def status(self, phase, detail):
        with self.lock:
            if not self.failed:
                self.phase, self.detail = phase, detail

    def ingest(self, raw: dict, received_ns: int | None = None) -> None:
        """Compatibility entry point for a single observation."""
        self.ingest_batch([raw], received_ns)

    def ingest_batch(self, messages: list[dict], received_ns: int | None = None) -> None:
        """Consume one received frame in bounded transactions, preserving event order and receipt time.

        No timer or artificial wait: commit each available chunk before reading the
        next frame. Never publish a snapshot of a partially committed chunk.
        """
        received_ns = time.time_ns() if received_ns is None else received_ns
        for start in range(0, len(messages), MAX_BATCH_EVENTS):
            with self.lock:
                if self.failed:
                    raise sqlite3.OperationalError("Capture has failed; start a new run.")
                started = time.perf_counter_ns()
                committed_counts = self.counts.copy()
                committed_receipt = self.last_received_ns
                records = []
                try:
                    for raw in messages[start:start + MAX_BATCH_EVENTS]:
                        self._ingest(raw, received_ns, records)
                    if not records:
                        continue
                    commit_started = time.perf_counter_ns()
                    self.journal.record_batch(records)
                except Exception as exc:
                    # The DB rolls back a failed chunk; invalidate mutable live views
                    # rather than presenting any uncommitted prices/pulses as durable.
                    self.failed = True
                    self.counts = committed_counts
                    self.last_received_ns = committed_receipt
                    self.states = {symbol: SymbolState() for symbol in self.settings.symbols}
                    self.phase = "storage_error" if isinstance(exc, sqlite3.Error) else "capture_error"
                    self.detail = "Capture halted; active views cleared after a failed batch. Read committed history in Research."
                    raise
                self.commit_ms.append((time.perf_counter_ns() - commit_started) / 1e6)
                self.processing.append((time.perf_counter_ns() - started) / 1e6)
                self.counts["committed_batches"] += 1

    def _ingest(self, raw, received_ns, records):
        """Normalize one observed event, staging its journal record."""
        kind = str(raw.get("T", "unknown"))
        symbol = str(raw.get("S", ""))
        if symbol not in self.states:
            return
        with self.lock:
            state = self.states[symbol]
            self.last_received_ns = received_ns
            state.counts[kind] += 1
            self.counts[kind] += 1
            pulse = None
            age = None
            timestamp = None
            disposition = "audit_only"
            try:
                if kind in ("t", "b", "u"):
                    ts = parse_timestamp(raw["t"])
                    timestamp = ts.isoformat()
                    reference = ts + timedelta(minutes=1) if kind in ("b", "u") else ts
                    age = (received_ns - epoch_ns(reference)) / 1e6
                    if age < -self.settings.clock_skew_ms:
                        disposition = "clock_skew"
                    elif kind == "t":
                        price = finite_number(raw["p"], positive=True)
                        size = finite_number(raw["s"])
                        state.trade_ages.append(age)
                        if state.last_trade is None or ts >= parse_timestamp(state.last_trade["time"]):
                            state.last_trade = {"time": timestamp, "price": price, "size": size,
                                                "age_ms": age, "received": iso_ns(received_ns)}
                        disposition = "observed"
                    elif kind == "u":
                        disposition = "revision_audit_only"
                    else:
                        if ts.second != 0 or ts.microsecond != 0:
                            raise ValueError("Minute bar is not aligned.")
                        bar = Bar(ts, finite_number(raw["c"], positive=True), finite_number(raw["v"]))
                        state.bar_ages.append(age)
                        if state.seen_bar is not None and ts <= state.seen_bar:
                            disposition = "duplicate_or_out_of_order"
                        elif age > self.settings.bar_max_age_ms:
                            state.seen_bar = ts
                            disposition = "stale_bar"
                        else:
                            if not state.bars or ts-state.bars[-1].timestamp != timedelta(minutes=1) or len(state.bars) >= 2000:
                                if state.bars:
                                    state.gaps += 1
                                state.segment += 1
                                state.bars, state.rows = [], []
                            state.seen_bar = ts
                            state.bars.append(bar)
                            if len(state.bars) >= 2:
                                if self.settings.asset=="crypto":
                                    state.rows, events = crypto_engine.analyze_prefix(state.bars,self.settings.pulse)
                                else:
                                    state.rows = features(state.bars, self.settings.pulse)
                                    events = detect_pulses(state.rows, self.settings.pulse)
                                if events and events[-1]["index"] == len(state.rows)-1:
                                    pulse = {**events[-1], "symbol": symbol, "segment": state.segment, "bar_end": reference.isoformat(),
                                             "received": iso_ns(received_ns), "delivery_age_ms": age, "config": asdict(self.settings.pulse),
                                             "detected_at": iso_ns(time.time_ns()),
                                             "hypotheses": (crypto_engine.freeze_predictions if self.settings.asset=="crypto" else freeze_predictions)(state.bars, events[-1]["direction"], self.settings.pulse.span)}
                            state.last_bar = {"time": timestamp, "close": bar.close, "volume": bar.volume,
                                              "age_ms": age, "received": iso_ns(received_ns)}
                            disposition = "accepted_bar"
            except (KeyError, ValueError, TypeError, AttributeError, OverflowError):
                disposition = "invalid"
            state.counts[disposition] += 1
            self.counts[disposition] += 1
            records.append((self.run_id, received_ns, kind, symbol, timestamp, age, disposition,
                            raw, pulse, time.time_ns() if pulse else None))
            self.counts["observations"] += 1
            if pulse is not None:
                state.pulses.appendleft(pulse)
                self.counts["confirmed_pulses"] += 1

    def snapshot(self):
        with self.lock:
            now = time.time_ns()
            quiet_ms = (now-self.last_received_ns)/1e6 if self.last_received_ns else None
            quiet_limit = 30_000 if self.settings.capture_trades else 90_000
            phase = "quiet" if self.phase == "streaming" and (quiet_ms is None or quiet_ms > quiet_limit) else self.phase
            symbols = []
            for symbol, state in self.states.items():
                symbols.append({"symbol": symbol, "trade": state.last_trade, "bar": state.last_bar,
                                "trade_age_ms": percentiles(state.trade_ages), "bar_age_ms": percentiles(state.bar_ages),
                                "counts": dict(state.counts), "gaps": state.gaps, "segment": state.segment,
                                "warmup_bars": max(0,self.settings.pulse.span+self.settings.pulse.lookback+self.settings.pulse.confirmation-len(state.bars)),
                                "rows": state.rows[-240:], "pulses": list(state.pulses),
                                "latest_score": state.rows[-1]["score"] if state.rows else None})
            return {"version":"0.3.0","provider":"Alpaca","feed":self.settings.feed,
                    "asset":self.settings.asset, "coverage":"Alpaca US crypto feed (bars may include quote midpoints)" if self.settings.asset=="crypto" else "Single IEX exchange" if self.settings.feed == "iex" else "Consolidated SIP feed",
                    "run_id":self.run_id,"started":iso_ns(self.started_ns),"server_time":iso_ns(now),
                    "phase":phase,"detail":self.detail,"last_received":iso_ns(self.last_received_ns),"quiet_ms":quiet_ms,
                    "processing_ms":percentiles(self.processing),"commit_ms":percentiles(self.commit_ms),
                    "capture_trades":self.settings.capture_trades,"counts":dict(self.counts),
                    "config":asdict(self.settings.pulse),"symbols":symbols}

    def close(self):
        with self.lock:
            self.journal.close()
