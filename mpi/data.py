"""Validated one-minute bars and strict local CSV ingestion."""
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import csv
import io
import math


@dataclass(frozen=True)
class Bar:
    timestamp: datetime
    close: float
    volume: float


def validate(bars: list[Bar]) -> None:
    if not 2 <= len(bars) <= 50_000:
        raise ValueError("Provide between 2 and 50,000 one-minute bars.")
    for i, bar in enumerate(bars):
        if bar.timestamp.tzinfo is None or bar.timestamp.utcoffset() is None:
            raise ValueError("Timestamps must include a timezone.")
        if not math.isfinite(bar.close) or bar.close <= 0:
            raise ValueError(f"Invalid close at row {i + 1}. Prices must be finite and positive.")
        if not math.isfinite(bar.volume) or bar.volume < 0:
            raise ValueError(f"Invalid volume at row {i + 1}.")
        if i and bar.timestamp - bars[i - 1].timestamp != timedelta(minutes=1):
            raise ValueError("Bars must be chronological, unique and one minute apart. Use one contiguous session.")


def from_csv(raw: str) -> list[Bar]:
    reader = csv.DictReader(io.StringIO(raw.lstrip("\ufeff")))
    if not {"timestamp", "close", "volume"} <= set(reader.fieldnames or []):
        raise ValueError("CSV must have timestamp,close,volume headers.")
    bars = []
    for row in reader:
        try:
            dt = datetime.fromisoformat(row["timestamp"].replace("Z", "+00:00"))
            bars.append(Bar(dt, float(row["close"]), float(row["volume"])))
        except (ValueError, TypeError, AttributeError) as exc:
            raise ValueError(f"Invalid data on CSV line {reader.line_num}.") from exc
        if len(bars) > 50_000:
            raise ValueError("CSV has more than 50,000 bars.")
    validate(bars)
    return bars

