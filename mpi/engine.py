"""Causal signal analysis. Forward outcomes are calculated separately."""
from dataclasses import dataclass, asdict
from math import log, sqrt, isfinite
from statistics import fmean
from .data import Bar, validate

HORIZONS = (5, 15, 30, 60)


@dataclass(frozen=True)
class Config:
    span: int = 5
    lookback: int = 30
    threshold: float = 1.6
    confirmation: int = 3
    cost_bps: float = 2.0

    def __post_init__(self):
        for name, lower, upper in (("span", 1, 50), ("lookback", 5, 300), ("confirmation", 2, 10)):
            value = getattr(self, name)
            if type(value) is not int or not lower <= value <= upper:
                raise ValueError(f"{name} must be an integer between {lower} and {upper}.")
        if not isfinite(self.threshold) or not 0.5 <= self.threshold <= 10:
            raise ValueError("Threshold must be between 0.5 and 10.")
        if not isfinite(self.cost_bps) or not 0 <= self.cost_bps <= 100:
            raise ValueError("Round-trip cost must be between 0 and 100 bp.")


def causal_filter(returns: list[float], span: int) -> list[float | None]:
    """Finite exponential smoothing of returns; None during initial warmup."""
    weights = [2 ** (-k / max(1, span / 2)) for k in range(span)]
    total = sum(weights)
    result = [None] * min(span - 1, len(returns))
    for t in range(span - 1, len(returns)):
        result.append(sum(w * returns[t - k] for k, w in enumerate(weights)) / total)
    return result


def features(bars: list[Bar], cfg: Config) -> list[dict]:
    validate(bars)
    returns = [0.0] + [log(bars[i].close) - log(bars[i - 1].close) for i in range(1, len(bars))]
    # The first bar has no observed return, so filtering begins at index 1.
    filtered = [None] + causal_filter(returns[1:], cfg.span)
    output = []
    for i, bar in enumerate(bars):
        prior = filtered[max(0, i - cfg.lookback):i]
        valid = len(prior) == cfg.lookback and all(v is not None for v in prior)
        rms = max(sqrt(fmean(v * v for v in prior)), 1e-8) if valid else None
        signal = filtered[i]
        score = signal / rms if signal is not None and rms is not None else None
        prev = filtered[i - 1] if i else None
        prev2 = filtered[i - 2] if i > 1 else None
        vol_prior = [b.volume for b in bars[max(0, i - cfg.lookback):i]]
        typical = fmean(vol_prior) if len(vol_prior) == cfg.lookback else 0
        output.append({
            "time": bar.timestamp.isoformat(), "close": bar.close, "volume": bar.volume,
            "return_bps": returns[i] * 10000 if i else None,
            "signal_bps": signal * 10000 if signal is not None else None,
            "score": score,
            "slope_bps": (signal - prev) * 10000 if signal is not None and prev is not None else None,
            "acceleration_bps": (signal - 2 * prev + prev2) * 10000 if all(v is not None for v in (signal, prev, prev2)) else None,
            "relative_volume": bar.volume / typical if typical > 0 else None,
        })
    return output


def detect_pulses(rows: list[dict], cfg: Config) -> list[dict]:
    """Emit one event per above-threshold signed run at the confirmation bar.
    
    Shape is a heuristic of absolute filtered return over the observed prefix,
    not a prediction of the eventual shape or its remaining lifetime.
    """
    events = []
    direction = 0
    start = 0
    for i, row in enumerate(rows):
        s = row["score"]
        current = 0 if s is None or abs(s) < cfg.threshold else (1 if s > 0 else -1)
        if current != direction:
            start = i
            direction = current
        if direction == 0 or i - start + 1 != cfg.confirmation:
            continue
        segment = rows[start:i + 1]
        amplitudes = [abs(r["signal_bps"]) for r in segment]
        ratio = amplitudes[-1] / max(amplitudes[0], 1e-8)
        shape = "expanding" if ratio > 1.25 else "decaying" if ratio < 0.8 else "steady"
        events.append({
            "index": i, "start_index": start, "time": row["time"],
            "direction": direction, "shape": shape, "score": s,
            "energy_bps2": sum(a * a for a in amplitudes), "observed_bars": len(segment),
            "relative_volume": row["relative_volume"],
        })
    return events


def outcome(bars: list[Bar], index: int, direction: int, horizon: int, cost: float) -> float | None:
    """Enter on the NEXT bar close after detection, exit h bars later."""
    entry, exit_ = index + 1, index + 1 + horizon
    if exit_ >= len(bars):
        return None
    return direction * (log(bars[exit_].close) - log(bars[entry].close)) * 10000 - cost


def summary(values: list[float | None]) -> dict:
    samples = [v for v in values if v is not None]
    return {
        "n": len(samples), "mean_net_bps": fmean(samples) if samples else None,
        "positive_fraction": sum(v > 0 for v in samples) / len(samples) if samples else None,
    }


def analyze(bars: list[Bar], cfg: Config = Config()) -> dict:
    rows = features(bars, cfg)
    events = detect_pulses(rows, cfg)
    labeled = [{**e, "outcomes": {str(h): outcome(bars, e["index"], e["direction"], h, cfg.cost_bps) for h in HORIZONS}} for e in events]
    study = []
    for h in HORIZONS:
        pulse = summary([e["outcomes"][str(h)] for e in labeled])
        baseline = []
        # Compare with raw span-bar momentum on score-eligible bars.
        for i, row in enumerate(rows):
            if row["score"] is None or i < cfg.span:
                continue
            raw_mom = log(bars[i].close) - log(bars[i - cfg.span].close)
            if raw_mom != 0:
                baseline.append(outcome(bars, i, 1 if raw_mom > 0 else -1, h, cfg.cost_bps))
        study.append({"horizon": h, "pulse": pulse, "baseline": summary(baseline),
                      "by_shape": {shape: summary([e["outcomes"][str(h)] for e in labeled if e["shape"] == shape])
                                   for shape in ("expanding", "steady", "decaying")}})
    return {"config": asdict(cfg), "rows": rows, "events": labeled, "study": study,
            "note": "Descriptive, overlapping samples; not a strategy backtest or probability forecast."}
