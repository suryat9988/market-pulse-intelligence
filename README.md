# Market Pulse Intelligence (MPI)

**v0.3 — Interactive live research workbench.** A Python-first market signal research workbench. Explore whether the *observed* shape of a market impulse provides incremental information about directional persistence beyond simple momentum. No fabricated market data, no brokerage order execution, no claimed predictive edge.

## Start on your laptop

Requirements: Python 3.11+ and internet access. Use a paper/data account's market-data credentials; never share keys in chat or commit them.

```sh
python -m venv .venv
# macOS / Linux:
source .venv/bin/activate
# Windows PowerShell instead:
# .venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

Copy `.env.example` to `.env`, insert your Alpaca key ID and secret **locally**, and keep the file private. If using another provider, implement an adapter later rather than pretending it is Alpaca data. Do not subscribe to a paid plan just to run the prototype. The default feed is IEX; Alpaca describes it as a single-exchange feed rather than consolidated US market coverage. SIP requires an eligible entitlement.

```sh
python -m mpi
```

Open http://127.0.0.1:8000. In **Settings**, choose symbols, feed, capture detail and pulse parameters, then select **Start new capture**. The app starts disconnected by default so you control when real data capture begins. Use `python -m mpi --connect` to connect immediately or `python -m mpi --offline` to keep the workspace disconnected at startup. With no credentials, live capture is disabled and the dashboard remains empty. There is no synthetic mode; unit tests use controlled fixtures only.

### Workspaces

- **Monitor:** observed trade prices, selectable symbol and time window, real bar closes, normalized pulse scores, pulse confirmations and data integrity.
- **Latency:** per-symbol trade and bar delivery-age percentiles, processing latency and quality counters.
- **Research:** select an actual captured run and evaluate available 5/15/30/60-bar forward outcomes, compare preregistered continuation/reversal/momentum hypotheses and observed intraday price excursions, export JSON and append research notes to your local journal. Stop capture to generate a factual session review and accept, correct or defer it; adaptive changes remain locked.
- **Settings:** control an explicit capture session and pre-register watchlist, feed and numerical parameters. Stop a capture before starting another one. New sessions preserve earlier recorded runs; credentials must be configured locally.

The UI is loopback-only and does not send or expose credentials. The application rejects unexpected host and cross-origin requests. It has no brokerage or order API.

Use the Stop capture button to end a run while keeping the workspace open; Ctrl+C stops the local server. Your capture journal is local, in `data/mpi.sqlite3`. Monitor disk space. Incoming WebSocket frames are written in transactions of up to 128 events. No independent per-symbol API polling, artificial batch timer, or unbounded app queue. Bars-only capture reduces traffic when tick delivery measurements are not needed; the default keeps trades for latency research.

## Crypto: independent Bitcoin workspace

With the same local Alpaca market-data credentials configured (provider entitlement required), start the distinct crypto process:

```sh
python -m mpi --asset crypto
```

Open http://127.0.0.1:8001, select **BTC/USD** in Settings and start capture. The existing equity process remains `python -m mpi` at port 8000. Start just one feed initially to avoid consuming unnecessary connections. Crypto uses Alpaca's dedicated US crypto WebSocket and its own SQLite journal `data/mpi-crypto.sqlite3`; equity stays in `data/mpi.sqlite3`. A guard rejects mixed-asset journals. Crypto config is under `MPI_CRYPTO_*` in .env. See [crypto experiment](docs/crypto-engine.md).

## Local AI connection (opt-in)

[MPI AI evidence bridge](docs/ai-evidence-bridge.md): use the local read-only MCP tools in a Codex client on your laptop, so AI can request bounded derived live signals and completed-session summaries without copying and pasting. Optional `requirements-ai.txt` dependency; enable only if provider data-sharing rights and the AI client's handling permit it. No brokerage, remote listener, paid API calls from MPI, or automatic model adaptation.

## What is implemented

- Read-only secure WebSocket integration for real Alpaca trades, minute bars, and corrected minute bars; default watchlist NVDA, SPY, QQQ.
- Provider timestamp vs local receipt time, batch processing and commit time, P50/P95/P99 over recent samples, per-symbol state, reconnect status.
- One-minute causal finite exponential return filter, rolling RMS normalization, confirmation-based direction and shape.
- Explicit stale, late/corrected, duplicate/out-of-order, and invalid data handling. Missing minutes reset analysis; revised bars are journaled but not substituted into already-issued observations.
- Append-only SQLite records: run settings, observed provider payloads, receipt timestamps, dispositions, immutable pulse events and research notes. No credentials in the journal.
- Local responsive four-screen browser app and session controls, plus an HTTP real-CSV research endpoint if you later import an actual contiguous historical session.
- Recorded-data outcome CLI, unit and integration tests, GitHub Actions workflow.
- Architecture, research roadmap, founder/research lead responsibilities, and first-session checklist.

## Learning governance

[Starter rules and human adaptation gate](docs/learning-governance.md). The app generates a deterministic review after an explicit Stop capture, summarizes committed evidence and missing forward windows, and records your decisions. No automatic knowledge promotion, deletion, configuration changes or AI provider calls.

## First live experiment

Open the app before the next active market session. If market data is quiet or unavailable leave the status visible; don't fill missing bars with inventions. Check synchronization of your laptop's clock. Watch tick delivery age, minute-bar-end delivery age, and processing cost separately.

Default 5-return filter, 30 prior filtered-return noise samples, and 3-bar confirmation require at least 38 consecutive minute bars before the earliest possible confirmed pulse. A gap restarts warm-up. To support fast tick-level decisions, we would need a different validated model; the current model does **not** detect a pulse at tick speed.

After capturing live observations:

```sh
python -m mpi.research --symbol NVDA --output exports/nvda-research.json
python -m unittest discover -s tests -v
```

The research command uses the persisted *as-observed* bars and previously issued pulse records. The next accepted bar close is a reference price, not a claimed fill. Outcomes 5, 15, 30, and 60 bars after that reference become null if insufficient data or a gap exists. Statistics are descriptive, not a probability forecast or strategy backtest. The intraday study compares frozen hypotheses on the same decisive outcomes and measures observed high/low excursions. Its 16:00 ET endpoint is not verified against an exchange calendar; no predicted price target or direction probability is produced.

## Project structure

```text
mpi/
  config.py       validated local settings
  provider.py     WebSocket transport/Alpaca protocol
  journal.py      durable append-only SQLite journal
  live.py         normalization, freshness, per-symbol state, latency, pulse detection
  data.py         strict bar contracts and CSV input
  engine.py       deterministic causal features / pulse analysis
  research.py     retrospective evaluation of recorded pulse events
  application.py  session lifecycle and notebook
  server.py       loopback HTTP API/dashboard
  web/            lightweight browser UI
tests/            deterministic unit and API/protocol integration tests
docs/             system architecture, research gates, operating runbook
```

## Configuration (.env)

| Setting | Default | Meaning |
|---|---|---|
| MPI_SYMBOLS | NVDA,SPY,QQQ | Explicit watchlist |
| MPI_FEED | iex | iex or entitled sip; delayed feed rejected |
| MPI_CAPTURE_TRADES | true | false subscribes to minute bars and revisions only |
| MPI_DB | data/mpi.sqlite3 | Local journal file |
| MPI_SPAN | 5 | Causal filtered return window |
| MPI_LOOKBACK | 30 | Prior RMS window |
| MPI_THRESHOLD | 1.6 | Signed amplitude / prior RMS |
| MPI_CONFIRMATION | 3 | Consecutive above-threshold bars |
| MPI_BAR_MAX_AGE_MS | 10000 | Max arrival delay after end of bar |
| MPI_COST_BPS | 2 | Only for optional CSV research study |

Feed provider protocol documentation:
- https://docs.alpaca.markets/us/docs/streaming-market-data
- https://docs.alpaca.markets/us/docs/real-time-stock-pricing-data
- https://docs.alpaca.markets/us/docs/market-data-faq

## Publish to GitHub

The source repository is `suryat9988/market-pulse-intelligence`. Clone it to work locally. If you fork or republish, choose visibility intentionally. Do not publish API credentials, restricted market data, or the local journal.

```sh
git clone https://github.com/suryat9988/market-pulse-intelligence.git
cd market-pulse-intelligence
```

No license has been granted yet. Do not force push. The repository was public at initial setup; secrets and journal files are gitignored.

## Research limitations

Latency is provider event time to host receipt, not a measurement of pure network transit. The provider's timestamp semantics, host clock skew, batching, and exchange feed matter. The initial minute-bar channel may revise previous values; the first-observed series in the journal is retained rather than silently changed. Trade corrections/cancellations are stored as raw audit information, not applied to reconstruct trades. IEX volume/price observations are not consolidated market-wide. No historical edge, live provider authentication, options pricing, trade execution, calibrated forecast, or high-throughput capacity is established by local tests. Real inference and a provider connection must be validated on your laptop.
