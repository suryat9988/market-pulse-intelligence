"""Evaluate recorded, as-observed pulses without modifying the event journal."""
import argparse
from collections import defaultdict
from datetime import timedelta
import json
from math import log
from pathlib import Path
import sqlite3
from statistics import fmean

from .config import Settings
from .live import parse_timestamp
from .engine import HORIZONS
from .hypotheses import bar_extremes, label_event, summarize
from . import crypto_engine


def evaluate(path: Path, symbol: str | None = None, run_id: str | None = None) -> dict:
    if not path.is_file():
        raise ValueError("Capture database does not exist. Record a live session first.")
    db = sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)
    try:
        assets={json.loads(r[0]).get("asset","equity") for r in db.execute("SELECT settings_json FROM runs")}
        if len(assets)>1:
            raise ValueError("Mixed asset journal is not supported.")
        asset=next(iter(assets),"equity")
        filters = ["disposition='accepted_bar'"]
        args = []
        if symbol:
            filters.append("symbol=?"); args.append(symbol)
        if run_id:
            filters.append("run_id=?"); args.append(run_id)
        bars = defaultdict(list)
        by_id = {}
        for obs_id, run, ticker, timestamp, raw_json in db.execute(
            "SELECT id,run_id,symbol,exchange_time,raw_json FROM observations WHERE "
            + " AND ".join(filters) + " ORDER BY id", args):
            key = (run, ticker)
            ts = parse_timestamp(timestamp)
            raw = json.loads(raw_json)
            series = bars[key]
            # Follow the live collector's segmentation exactly; no labels cross a gap or reset.
            if not series or ts-series[-1]["time"] != timedelta(minutes=1) or series[-1]["segment_length"] >= 2000:
                segment = series[-1]["segment"]+1 if series else 1
                length = 1
            else:
                segment = series[-1]["segment"]
                length = series[-1]["segment_length"]+1
            by_id[obs_id] = (key,len(series))
            close = float(raw["c"])
            low, high = bar_extremes(raw, close)
            series.append({"time":ts,"close":close,"low":low,"high":high,"segment":segment,"segment_length":length})
        events = []
        pulse_filters = []
        pulse_args = []
        if symbol:
            pulse_filters.append("symbol=?"); pulse_args.append(symbol)
        if run_id:
            pulse_filters.append("run_id=?"); pulse_args.append(run_id)
        pulse_query = "SELECT run_id,observation_id,symbol,payload_json FROM pulses"
        if pulse_filters:
            pulse_query += " WHERE " + " AND ".join(pulse_filters)
        for run, obs_id, ticker, payload in db.execute(pulse_query + " ORDER BY id", pulse_args):
            if obs_id not in by_id:
                continue
            key,i = by_id[obs_id]
            series = bars[key]
            e = json.loads(payload)
            pulse = {"run":run,"symbol":ticker,"detected_at":e["detected_at"],"direction":e["direction"],"shape":e["shape"],"score":e["score"],"outcomes":{}}
            for h in HORIZONS:
                entry, exit_ = i+1, i+1+h
                if exit_ >= len(series) or series[entry]["segment"]!=series[i]["segment"] or series[exit_]["segment"]!=series[i]["segment"]:
                    pulse["outcomes"][str(h)] = None
                else:
                    raw_bps=(log(series[exit_]["close"])-log(series[entry]["close"]))*10000
                    pulse["outcomes"][str(h)]={"entry_bar_start":series[entry]["time"].isoformat(),
                                                "exit_bar_start":series[exit_]["time"].isoformat(),
                                                "raw_log_return_bps":raw_bps,
                                                "directional_log_return_bps":e["direction"]*raw_bps}
            pulse["intraday"] = (crypto_engine.label_event if asset=="crypto" else label_event)(series, i, e)
            events.append(pulse)
        summary=[]
        for h in HORIZONS:
            vals=[e["outcomes"][str(h)]["directional_log_return_bps"] for e in events if e["outcomes"][str(h)] is not None]
            summary.append({"horizon_bars":h,"usable":len(vals),"mean_directional_bps":fmean(vals) if vals else None})
        return {"source":"Recorded accepted observations (as observed, not revised)","events":events,"summary":summary,"asset":asset,"intraday":(crypto_engine.summarize if asset=="crypto" else summarize)(events),
                "note":"Reference is next accepted bar close. No actual fills; overlapping samples; not an investment or strategy performance estimate."}
    finally:
        db.close()


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--asset",choices=("equity","crypto"),default="equity")
    parser.add_argument("--symbol")
    parser.add_argument("--run")
    parser.add_argument("--output",type=Path)
    args=parser.parse_args()
    result=evaluate(Settings.from_env(args.asset).database,args.symbol.upper() if args.symbol else None,args.run)
    result_text=json.dumps(result,indent=2,allow_nan=False)
    if args.output:
        args.output.parent.mkdir(parents=True,exist_ok=True)
        args.output.write_text(result_text+"\n")
        print(f"Saved {args.output}")
    else:
        print(result_text)


if __name__=="__main__":
    main()
