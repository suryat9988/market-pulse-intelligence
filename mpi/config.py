"""Local configuration. Credentials are never returned through the dashboard."""
from dataclasses import dataclass, field
from pathlib import Path
import os
import re
from .engine import Config


def load_env(path: Path = Path(".env")) -> None:
    """Minimal KEY=value loader; real environment variables take precedence."""
    if path.is_file():
        for line in path.read_text(encoding="utf-8").splitlines():
            stripped = line.strip()
            if not stripped or stripped.startswith("#"):
                continue
            key, sep, value = stripped.partition("=")
            if sep and re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", key.strip()):
                os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


@dataclass(frozen=True)
class Settings:
    symbols: tuple[str, ...] = ("NVDA", "SPY", "QQQ")
    feed: str = "iex"
    database: Path = Path("data/mpi.sqlite3")
    key: str = field(default="", repr=False)
    secret: str = field(default="", repr=False)
    pulse: Config = field(default_factory=Config)
    bar_max_age_ms: int = 10_000
    clock_skew_ms: int = 500
    capture_trades: bool = True

    def __post_init__(self):
        if type(self.capture_trades) is not bool:
            raise ValueError("capture_trades must be true or false.")
        if self.feed not in ("iex", "sip"):
            raise ValueError("MPI_FEED must be iex or sip (no delayed or synthetic feed).")
        if not 1 <= len(self.symbols) <= 30 or len(set(self.symbols)) != len(self.symbols):
            raise ValueError("Choose 1–30 unique symbols.")
        if any(not re.fullmatch(r"[A-Z][A-Z0-9.\-]{0,9}", s) for s in self.symbols):
            raise ValueError("Invalid ticker symbol.")
        if self.bar_max_age_ms < 1 or self.clock_skew_ms < 0:
            raise ValueError("Invalid freshness limits.")

    @classmethod
    def from_env(cls):
        load_env()
        capture_trades = os.getenv("MPI_CAPTURE_TRADES", "true").strip().lower()
        if capture_trades not in ("true", "false"):
            raise ValueError("MPI_CAPTURE_TRADES must be true or false.")
        return cls(
            symbols=tuple(s.strip().upper() for s in os.getenv("MPI_SYMBOLS", "NVDA,SPY,QQQ").split(",") if s.strip()),
            capture_trades=capture_trades == "true",
            feed=os.getenv("MPI_FEED", "iex").strip().lower(),
            database=Path(os.getenv("MPI_DB", "data/mpi.sqlite3")),
            key=os.getenv("APCA_API_KEY_ID", ""),
            secret=os.getenv("APCA_API_SECRET_KEY", ""),
            pulse=Config(
                span=int(os.getenv("MPI_SPAN", "5")),
                lookback=int(os.getenv("MPI_LOOKBACK", "30")),
                threshold=float(os.getenv("MPI_THRESHOLD", "1.6")),
                confirmation=int(os.getenv("MPI_CONFIRMATION", "3")),
                cost_bps=float(os.getenv("MPI_COST_BPS", "2")),
            ),
            bar_max_age_ms=int(os.getenv("MPI_BAR_MAX_AGE_MS", "10000")),
        )
