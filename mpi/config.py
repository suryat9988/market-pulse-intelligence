"""Local configuration. Credentials are never returned through the dashboard."""
from dataclasses import dataclass, field
from pathlib import Path
import os
import re
from .engine import Config
from .crypto_engine import CryptoConfig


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
    asset: str = "equity"

    def __post_init__(self):
        if type(self.capture_trades) is not bool:
            raise ValueError("capture_trades must be true or false.")
        if self.asset not in ("equity","crypto"):
            raise ValueError("Choose equity or crypto.")
        if self.asset == "equity" and (self.feed not in ("iex","sip") or isinstance(self.pulse,CryptoConfig)):
            raise ValueError("Equities require iex or sip and equity configuration.")
        if self.asset == "crypto" and (self.feed != "crypto_us" or not isinstance(self.pulse,CryptoConfig)):
            raise ValueError("Crypto requires crypto_us and independent crypto configuration.")
        if not 1 <= len(self.symbols) <= 30 or len(set(self.symbols)) != len(self.symbols):
            raise ValueError("Choose 1–30 unique symbols.")
        if any(not self.valid_symbol(s) for s in self.symbols):
            raise ValueError("Invalid ticker symbol.")
        if self.bar_max_age_ms < 1 or self.clock_skew_ms < 0:
            raise ValueError("Invalid freshness limits.")

    def valid_symbol(self, symbol):
        pattern = r"[A-Z0-9]{1,12}/USD" if self.asset=="crypto" else r"[A-Z][A-Z0-9.\-]{0,9}"
        return isinstance(symbol,str) and re.fullmatch(pattern,symbol) is not None

    @classmethod
    def from_env(cls, asset="equity"):
        load_env()
        if asset not in ("equity","crypto"):
            raise ValueError("Choose equity or crypto.")
        crypto = asset=="crypto"
        prefix = "MPI_CRYPTO_" if crypto else "MPI_"
        def val(name, default): return os.getenv(prefix+name,default)
        capture_trades=val("CAPTURE_TRADES","true").strip().lower()
        if capture_trades not in ("true","false"):
            raise ValueError(prefix+"CAPTURE_TRADES must be true or false.")
        config_class = CryptoConfig if crypto else Config
        return cls(
            asset=asset,
            symbols=tuple(s.strip().upper() for s in val("SYMBOLS","BTC/USD" if crypto else "NVDA,SPY,QQQ").split(",") if s.strip()),
            capture_trades=capture_trades=="true", feed="crypto_us" if crypto else val("FEED","iex").strip().lower(),
            database=Path(val("DB","data/mpi-crypto.sqlite3" if crypto else "data/mpi.sqlite3")),
            key=os.getenv("APCA_API_KEY_ID",""), secret=os.getenv("APCA_API_SECRET_KEY",""),
            pulse=config_class(span=int(val("SPAN","5")),lookback=int(val("LOOKBACK","30")),
                threshold=float(val("THRESHOLD","1.6")),confirmation=int(val("CONFIRMATION","3")),
                cost_bps=float(val("COST_BPS","0" if crypto else "2"))),
            bar_max_age_ms=int(val("BAR_MAX_AGE_MS","10000")),
        )
