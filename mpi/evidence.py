"""Small, read-only, derived research packets for a local AI client.

Do not include raw provider messages, account information, secrets, prices,
research-note text, broker actions, or future labels in the live packet.
"""
from datetime import datetime, timedelta

SCHEMA = "mpi-evidence-v1"
MAX_SIGNALS = 10
MAX_SYMBOLS = 5


def seconds_since(now, value, offset_minutes=0):
    if not value:
        return None
    try:
        age=(datetime.fromisoformat(now)-datetime.fromisoformat(value)-timedelta(minutes=offset_minutes)).total_seconds()
        return round(age,3)
    except (ValueError,TypeError):
        return None


def live_packet(snapshot, symbol="", limit=5):
    if type(limit) is not int or not 1<=limit<=MAX_SIGNALS:
        raise ValueError("Choose a signal limit from 1 to 10.")
    symbols=snapshot["symbols"]
    if symbol:
        symbols=[s for s in symbols if s["symbol"]==symbol]
        if not symbols:
            raise ValueError("Symbol is not in the current capture watchlist.")
    elif len(symbols)>MAX_SYMBOLS:
        raise ValueError("Specify one symbol for a watchlist larger than five.")
    now=snapshot["server_time"]
    packets=[]
    for state in symbols:
        recent=[]
        for p in state["pulses"][:limit]:
            h=p.get("hypotheses")
            hypotheses=None if not h else {"version":h["version"],"span":h["span"],
                "directions":{name:h["directions"].get(name) for name in ("continuation","reversal","raw_momentum")}}
            recent.append({
                "event_key":f'{snapshot["asset"]}:{snapshot["run_id"]}:{state["symbol"]}:{p["time"]}',
                "bar_start":p["time"],"bar_end":p["bar_end"],"detected_at":p["detected_at"],
                "received":p["received"],"age_seconds":seconds_since(now,p["detected_at"]),
                "delivery_age_ms":p["delivery_age_ms"],"direction":p["direction"],"shape":p["shape"],
                "score_prior_rms":p["score"],"energy_bps2":p["energy_bps2"],"observed_bars":p["observed_bars"],
                "relative_volume":p["relative_volume"],"segment":p["segment"],
                "in_current_segment":p["segment"]==state["segment"],"hypotheses":hypotheses,
            })
        bar=state["bar"]
        packets.append({"symbol":state["symbol"],"current_segment":state["segment"],
                        "gap_resets":state["gaps"],"warmup_bars":state["warmup_bars"],
                        "latest_score_prior_rms":state["latest_score"],
                        "last_accepted_bar_start":bar["time"] if bar else None,
                        "last_accepted_bar_age_seconds":seconds_since(now,bar["time"],1) if bar else None,
                        "trade_delivery_age_ms":state["trade_age_ms"],"bar_delivery_age_ms":state["bar_age_ms"],
                        "counts":state["counts"],"recent_signals":recent})
    return {"schema":SCHEMA,"packet_type":"live_observations","asset":snapshot["asset"],
            "run_id":snapshot["run_id"],"as_of":now,"provider":snapshot["provider"],
            "feed":snapshot["feed"],"coverage":snapshot["coverage"],"capture_phase":snapshot["phase"],
            "capture_running":snapshot["capture_running"],"current_feed_live":snapshot["capture_running"] and snapshot["phase"]=="streaming","quiet_ms":snapshot["quiet_ms"],
            "pulse_config":snapshot["config"],"symbols":packets,
            "limitations":["Observed signed pulses are not validated predictions. RMS scores are not probabilities.",
                "No future labels are included in this packet. Use a separate stopped-session evidence review for historical outcomes.",
                "Old signals, warmup, stale bars, limited coverage and gap resets weaken inference. Missing data is unknown.",
                "No news, order book, macro context, calibrated range or execution/risk model is available. Do not infer a trade or price target."],
            "adaptation_status":"locked","execution":"not_available"}


def review_packet(report, decision_counts):
    """Whitelist factual aggregates; no raw events, human-authored note text or quotes."""
    if report is None:
        return None
    summary=report.get("intraday") or {}
    horizons=[]
    for h in summary.get("summary",[]):
        horizons.append({key:h.get(key) for key in (
            "horizon","registered","labeled","missing","flat_outcomes","matched","unmatched_decisive",
            "range_samples","median_observed_downside_bps","median_observed_upside_bps")}
            | {"models":{name:{key:h["models"][name].get(key) for key in ("correct","accuracy")}
                          for name in ("continuation","reversal","raw_momentum")}})
    return {"schema":SCHEMA,"packet_type":"completed_session_review",
            **{k:report.get(k) for k in ("run_id","created","started","first_received","last_received",
              "final_phase","symbols","feed","config","observations","accepted_bars","dispositions","pulses")},
            "asset":report.get("asset","equity"),"hypothesis_version":summary.get("version"),
            "hypothesis_status":summary.get("status","not_available"),"horizons":horizons,
            "review_decision_counts":decision_counts,
            "limitations":["Descriptive retrospective outcomes only. Never use them as facts known at a prior signal timestamp.",
                "Matched direction scores are not independent validation or probabilities. Range excursions are historical, not forecasts.",
                "Human review decisions do not authorize adaptive or trading actions."],
            "adaptation_status":"locked","execution":"not_available"}
