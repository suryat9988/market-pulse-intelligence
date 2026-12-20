"""Independent crypto research protocol. Share numerical primitives, not learning state.

Alpaca crypto bars can contain quote midpoints; these are observed feed prices,
not necessarily executed trade prices. No calendar-close assumption.
"""
from dataclasses import dataclass
from datetime import datetime, time, timedelta, timezone

from .engine import Config, features, detect_pulses
from .hypotheses import sign, score_window, summarize_for

VERSION = "crypto-v1"
HORIZON_KEYS = ("5","15","30","60","utc_day_end","24h")
MINUTE = timedelta(minutes=1)


@dataclass(frozen=True)
class CryptoConfig(Config):
    """Independently configured provisional baseline, not fitted to equities."""
    span: int = 5
    lookback: int = 30
    threshold: float = 1.6
    confirmation: int = 3
    cost_bps: float = 0.0  # No execution-cost assumptions in crypto observation.


def analyze_prefix(bars, cfg):
    # Shared causal math; crypto parameters, live state and labels are isolated.
    rows = features(bars, cfg)
    return rows, detect_pulses(rows, cfg)


def freeze_predictions(bars, direction, span):
    momentum = sign(bars[-1].close - bars[-1-span].close) if len(bars) > span else None
    return {"version":VERSION,"span":span,"directions":{
        "continuation":direction, "reversal":-direction, "raw_momentum":momentum or None,
    }}


def label_event(series, index, pulse):
    """Continuous UTC market: no weekday/stock-session filtering.

    UTC day end is a reporting boundary, not a market close. The 24h window
    crosses UTC midnight only when every minute was captured in one segment.
    """
    labels = {key:None for key in HORIZON_KEYS}
    spec = pulse.get("hypotheses")
    if not isinstance(spec,dict) or spec.get("version")!=VERSION:
        return {"status":"not_registered","directions":None,"labels":labels}
    result={"status":"no_reference","directions":spec["directions"],"labels":labels}
    signal=series[index]
    entry=index+1
    if entry>=len(series):
        return result
    reference=series[entry]
    if reference["segment"]!=signal["segment"] or reference["time"]-signal["time"]!=MINUTE:
        return result
    try:
        emitted=datetime.fromisoformat(pulse["detected_at"].replace("Z","+00:00"))
        if emitted.tzinfo is None or not (signal["time"]+MINUTE<=emitted<reference["time"]+MINUTE):
            result["status"]="late_or_uncertain_detection"
            return result
    except (KeyError,ValueError,TypeError,AttributeError):
        result["status"]="late_or_uncertain_detection"
        return result
    result.update(status="reference_observed",reference_time=(reference["time"]+MINUTE).isoformat(),reference_price=reference["close"])
    utc_ref=reference["time"].astimezone(timezone.utc)
    day_end=datetime.combine(utc_ref.date(),time(23,59),timezone.utc)
    day_steps=int((day_end-utc_ref).total_seconds()//60)
    for key in HORIZON_KEYS:
        steps=day_steps if key=="utc_day_end" else 1440 if key=="24h" else int(key)
        end=entry+steps
        if steps<1 or end>=len(series):
            continue
        target=series[end]
        if target["segment"]!=signal["segment"] or target["time"]-reference["time"]!=steps*MINUTE:
            continue
        labels[key]=score_window(series,entry,end)
    return result


def summarize(events):
    return summarize_for(events, VERSION, HORIZON_KEYS,
        "Crypto feed observations may include quote midpoints. UTC day end is a reporting boundary, not a market close; 24h requires 1440 contiguous future minutes. No independent validation, predicted target or calibrated probability.",asset="crypto")
