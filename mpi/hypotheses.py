"""Versioned, causal intraday hypotheses and retrospective matched evaluation.

The live path freezes direction-only competing hypotheses. Nothing here outputs
a price target, validated probability, trade instruction or adaptive setting.
"""
from datetime import datetime, time, timedelta
from math import isfinite, log
from statistics import median
from zoneinfo import ZoneInfo

from .engine import HORIZONS

VERSION = "intraday-v1"
HORIZON_KEYS = tuple(str(h) for h in HORIZONS) + ("close",)
MODELS = ("continuation", "reversal", "raw_momentum")
MINUTE = timedelta(minutes=1)
ET = ZoneInfo("America/New_York")


def sign(value):
    return (value > 0) - (value < 0)


def freeze_predictions(bars, direction, span):
    """Use only the observed prefix at the confirmation bar."""
    momentum = sign(bars[-1].close - bars[-1-span].close) if len(bars) > span else None
    return {"version": VERSION, "span": span, "directions": {
        "continuation": direction, "reversal": -direction,
        "raw_momentum": momentum or None,
    }}


def bar_extremes(raw, close):
    """Invalid/missing H/L never invalidate a direction label; range is unknown."""
    try:
        low, high = float(raw["l"]), float(raw["h"])
        if all(isfinite(v) for v in (low, high)) and 0 < low <= close <= high:
            return low, high
    except (KeyError, TypeError, ValueError, OverflowError):
        pass
    return None, None


def regular_day(ts):
    local = ts.astimezone(ET)
    if local.weekday() < 5 and time(9,30) <= local.time() < time(16):
        return local.date()
    return None


def label_event(series, index, pulse):
    """Label a frozen event against future, contiguous same-session observations.

    Reference: next bar close, strictly after recorded detection. Excursions
    exclude that reference bar's H/L (they occurred before the reference).
    The close candidate requires the 15:59 ET bar. This wall-clock window is
    not an exchange calendar; it does not establish the actual session close.
    """
    labels = {h: None for h in HORIZON_KEYS}
    spec = pulse.get("hypotheses")
    if not isinstance(spec, dict) or spec.get("version") != VERSION:
        return {"status": "not_registered", "directions": None, "labels": labels}
    directions = spec["directions"]
    result = {"status": "no_reference", "directions": directions, "labels": labels}
    signal = series[index]
    session = regular_day(signal["time"])
    if session is None:
        result["status"] = "outside_regular_session"
        return result
    entry = index + 1
    if entry >= len(series):
        return result
    reference = series[entry]
    if reference["segment"] != signal["segment"] or regular_day(reference["time"]) != session:
        return result
    try:
        emitted = datetime.fromisoformat(pulse["detected_at"].replace("Z", "+00:00"))
        if emitted.tzinfo is None or not (signal["time"] + MINUTE <= emitted < reference["time"] + MINUTE):
            result["status"] = "late_or_uncertain_detection"
            return result
    except (KeyError, ValueError, TypeError, AttributeError):
        result["status"] = "late_or_uncertain_detection"
        return result
    result["status"] = "reference_observed"
    result["reference_time"] = (reference["time"] + MINUTE).isoformat()
    result["reference_price"] = reference["close"]
    remaining = datetime.combine(session, time(15,59), ET) - reference["time"].astimezone(ET)
    close_steps = int(remaining.total_seconds() // 60)
    for key in HORIZON_KEYS:
        steps = close_steps if key == "close" else int(key)
        end = entry + steps
        if steps < 1 or end >= len(series):
            continue
        target = series[end]
        if target["segment"] != signal["segment"] or regular_day(target["time"]) != session:
            continue
        if target["time"] - reference["time"] != steps * MINUTE:
            continue
        if key == "close" and target["time"].astimezone(ET).time() != time(15,59):
            continue
        labels[key] = score_window(series, entry, end)
    return result


def score_window(series, entry, end):
    """Shared descriptive label math (reference bar extremes excluded)."""
    reference, target = series[entry], series[end]
    ref = reference["close"]
    window = series[entry+1:end+1]
    raw_bps = (log(target["close"])-log(ref))*10000
    label = {"exit_time": (target["time"]+MINUTE).isoformat(), "exit_price": target["close"],
             "raw_log_return_bps": raw_bps, "actual_direction": sign(raw_bps), "range": None}
    if all(row["low"] is not None and row["high"] is not None for row in window):
        low = min([ref] + [row["low"] for row in window])
        high = max([ref] + [row["high"] for row in window])
        label["range"] = {"low_price":low,"high_price":high,
                          "downside_bps":(log(ref)-log(low))*10000,
                          "upside_bps":(log(high)-log(ref))*10000}
    return label


def summarize(events):
    return summarize_for(events, VERSION, HORIZON_KEYS,
        "16:00 ET is a standard-session candidate, not a calendar-verified exchange close. Observed range is not a forecast. No independent validation or calibrated probability.", asset="equity")


def summarize_for(events, version, horizons, note, *, asset):
    """Compare the same non-flat outcomes where all hypotheses made a call."""
    registered = [e["intraday"] for e in events if e["intraday"]["status"] != "not_registered"]
    summaries = []
    for key in horizons:
        labeled = [(e, e["labels"][key]) for e in registered if e["labels"][key] is not None]
        decisive = [(e,l) for e,l in labeled if l["actual_direction"] != 0]
        matched = [(e,l) for e,l in decisive if all(e["directions"].get(model) in (-1,1) for model in MODELS)]
        ranges = [l["range"] for _,l in labeled if l["range"] is not None]
        summaries.append({
            "horizon": key, "registered": len(registered), "labeled": len(labeled),
            "missing": len(registered)-len(labeled), "flat_outcomes":len(labeled)-len(decisive),
            "matched": len(matched), "unmatched_decisive":len(decisive)-len(matched),
            "models": {model: {"correct":sum(e["directions"][model]==l["actual_direction"] for e,l in matched),
                                "accuracy":sum(e["directions"][model]==l["actual_direction"] for e,l in matched)/len(matched) if matched else None}
                       for model in MODELS},
            "range_samples":len(ranges),
            "median_observed_downside_bps":median(r["downside_bps"] for r in ranges) if ranges else None,
            "median_observed_upside_bps":median(r["upside_bps"] for r in ranges) if ranges else None,
        })
    return {"version":version, "asset":asset, "registered_events":len(registered),
            "unregistered_events":len(events)-len(registered), "summary":summaries,
            "status":"descriptive_only" if any(s["labeled"] for s in summaries) else "insufficient_evidence",
            "note":"Matched decisive pulse events only; flats, abstentions and missing horizons reported. " + note}
