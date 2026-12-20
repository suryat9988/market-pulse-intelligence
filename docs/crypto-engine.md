# Crypto engine — independent research v1

## Decision

Reuse durable ingestion, WebSocket batching, timestamp validation, causal math primitives, and review UI. Do **not** reuse the equity engine's parameter state, equity market session, thresholds learned from stocks, or knowledge/decision journal. Initial filter defaults deliberately start at the same numerical values, not because they are proven suitable for crypto, but because they are independently configurable and have not yet been calibrated. Crypto hypotheses carry protocol version `crypto-v1`; equity retains `intraday-v1`.

| Boundary | Equity | Crypto |
| --- | --- | --- |
| Start | `python -m mpi` | `python -m mpi --asset crypto` |
| Local port | 8000 | 8001 |
| Market data | Alpaca IEX or SIP | Alpaca US crypto v1beta3 |
| Default symbols | NVDA, SPY, QQQ | BTC/USD |
| Database | data/mpi.sqlite3 | data/mpi-crypto.sqlite3 |
| Config | MPI_* | MPI_CRYPTO_* |
| Time | US weekday regular wall-clock study | Continuous UTC; weekends included |
| Longer horizon | 16:00 ET candidate | UTC day-end and rolling 24 hours |

Only USD-quoted crypto pairs are enabled in the first version, to match the dollar-price display. Provider entitlement and valid pair availability are checked by subscription confirmation, not guessed from the symbol syntax. Each process owns a local dashboard and separate journal. Start one feed at a time until throughput and entitlement/connection limits are understood. Same local Alpaca keys, no credentials in browser, journal or Git.

## Data semantics

Alpaca documents that crypto minute bars aggregate trades **and quote midpoints**. Even a minute without trades may contain a quote-derived bar with zero volume. Do not claim these prices or bar highs/lows are executable trade prices or whole-market consolidated data. Raw observations and revisions retain provenance. No missing bars are invented. Keep separate delivery-age measurements for trades and minute bars.

- Provider documentation: https://docs.alpaca.markets/us/docs/real-time-crypto-pricing-data
- Read-only WebSocket: wss://stream.data.alpaca.markets/v1beta3/crypto/us

## Experiment

Freeze continuation, reversal and raw momentum hypotheses independently at a confirmed crypto pulse. Evaluate matched direction on 5/15/30/60 minutes, UTC day end (23:59 UTC bar close), and rolling 24-hour outcome. UTC day end is a reporting boundary, not a market close. Weekend and midnight crossings are allowed for fixed horizons if every minute arrives in one segment. Missing, late, gap or reset-bounded windows remain unknown, including 24-hour windows affected by the current 2000-bar segment limit. Excursions use provider bar highs/lows; they are descriptive observed feed prices. A future bid/ask, liquidity, venue and funding-rate study is separate and requires evidence and feed rights.

The crypto engine does not output a validated forecast, numerical probability or price target, and its independent adaptation remains locked. Review only actual captured evidence. Crypto findings do not promote equity knowledge or change equity config. Do not add an order API, options, leverage, or synthetic feed.

## First live check

1. Configure legitimate Alpaca market-data credentials in local .env; install requirements.
2. Run the crypto app, start one BTC/USD subscription. Verify real trade and bar timestamps, coverage and provider subscription status. A network interruption or no observations must be visible.
3. Inspect delivery-age, batch commit and data-quality counts. Stop capture explicitly to generate the factual crypto review. A complete 24h label needs uninterrupted future observations; initial short sessions cannot provide it.
4. Follow the same supervised learning governance, evaluating Bitcoin separately. No live authentication or throughput has yet been verified by unit tests.
