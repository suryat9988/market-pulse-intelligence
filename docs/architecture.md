# MPI architecture and decision log

## Traffic, Capture, Trust, Recommendation, Learning

```
[Traffic]    Alpaca trades, minute bars, revisions
                 |
[Capture]    authenticated WebSocket + local receipt timestamps
                 |
[Trust]      parse, normalize, feed identity, freshness and gap checks
                 +------> append-only observations and run metadata
                 |
[Reflex]     deterministic causal numerical detector
                 +------> persisted pulse event and observed features
                 |
[UI]         local research dashboard
                 |
[Learning]   separate retrospective outcome command (no look-ahead in Reflex)
```

**Future BRAIN path:** source-grounded news/macro/sector context, evidence graph, contradiction checks, research agent and critic. It consumes recorded, time-stamped facts; it does not process every market tick, rewrite observed events, send orders or bypass data quality. The recommendation layer initially produces research hypotheses, not investment instructions. Selective, evidence-backed memory remains an experimental subsystem with a separate evidence/retention evaluation.

## ADR-001: local Python + SQLite + one WebSocket

Accept: simple deployment, accessible numerical code, one collector thread, durable audit journal, no cloud infrastructure or credential-sharing surface. Reject for now: distributed Kafka, Redis, Angular shell, microservices, vector database, multi-agent orchestration. They add operational complexity before there is a tested data requirement.

Trade-off: one synchronous collector and small dashboard snapshots remain simple, but not a proven low-latency/high-throughput architecture. See ADR-006 for bounded batch transactions; measure actual receipt age, processing cost and disk use before considering more infrastructure.

## ADR-002: tick capture, minute-bar detection

Capture real trades for arrival measurements; use provider minute bars for current version's causal features. Distinguish bar-start timestamp from the end-of-minute availability reference. Do not pretend fast receipt means fast confirmation. A later tick model requires interval-aware features and an independently validated latency budget.

## ADR-003: live-only data, as-observed history

No synthetic generator or default fake prices. Provider-scoped data is labeled. Record revisions separately; no retrospectively changing emitted pulse records. Reject bars outside the configured freshness limit; reset the filter after any missing interval. On process restart, begin a new run and warm up. Per-symbol segments are bounded at 2000 bars.

## ADR-004: explicit separation of evidence, reasoning and action

No brokerage API actions, account permissions expansion, or automatic orders in v0.2. The local research notebook preserves maintainer-written hypotheses and evidence before evaluation. The future brain produces structured hypotheses citing observations, confidence/uncertainty, and disconfirming evidence. Only independent evaluations can justify changing models. No investment action in the research dashboard.

## Formal properties to preserve

- Every live pulse is linked to an accepted observation; no retrospective forward label appears in the event.
- Past-time bars cannot extend the active filter. No gap filling.
- Relative volume conveys recorded participation on the selected feed, not net inflow or buyer identity.
- Feed coverage, timestamps, clock skew and configuration are explicit.
- Credentials are not served, logged in provider errors, or inserted into the journal.
- Failed storage stops the collector. The UI marks feed silence/rejection/reconnect explicitly.
- Future evaluation reads the journal without altering it.

## Your role and AI's role

**Maintainer — architect and research lead:** decide the research question, insist on falsifiable acceptance criteria, approve data sources and architectural trade-offs, learn and review core algorithms, inspect surprising observations, decide next experiments.

**AI — engineering and research collaborator:** draft specifications, challenge assumptions, document alternatives, implement bounded changes, generate tests, identify defects and propose experiments. No claim of alpha or unsupported financial inference. AI-native means an instrumented learning and research workflow, not putting an LLM into the live numerical critical path.


## ADR-005: interactive local research app (v0.3)

The dashboard now offers explicit start/stop controls, settings for a new immutable run, a historical-run evaluator and an append-only notebook. Keep credential entry in the local .env file, not the browser or API. Reject cross-origin and non-loopback Host requests. The program starts disconnected unless --connect is explicitly requested. All prior captures and notes remain in SQLite. This remains a single-user local tool; do not expose it on a public interface without a deliberate production security architecture.


## ADR-006: one subscription, bounded durable ingestion

- Reuse one Alpaca connection across all configured symbols; no remote API calls from the browser, research layer or numerical detector. Subscribe to minute bars and revisions; trades are optional, on by default for latency research. Never silently switch feed or mode within a run.
- Each received WebSocket message has one local receipt timestamp. Parse and write in order, with at most 128 observations per SQLite transaction, preserving each raw event and its pulse relationship. No waiting for a future message to fill a batch. Snapshot readers cannot publish a partly committed batch.
- The WebSocket has bounded receive buffering (16 frames, 1 MiB maximum message size); when local processing is slower than arrival, TCP/library backpressure may increase delivery age or cause disconnects. Provider slow-client error 407 stops the stream, with an explicit instruction to narrow the watchlist or use bars-only capture. Connection-limit errors do not retry in a loop. Unobserved upstream losses cannot be counted or reconstructed from this stream.
- Storage failure rolls back the active batch and stops capture. Clear the potentially uncommitted active views; completed transactions remain available in Research. Global persisted counts reflect only successfully committed batches.
- Report batch processing and SQLite write/commit p50/p95/p99, plus events per commit. Trade/bar delivery age is not pure network latency. Browser reads already-collected in-memory snapshots sequentially at most once per second, pausing while hidden. Retrospective evaluation is on-demand against the local journal.
- Reject adding background queues, remote caches, extra feeds, or LLM calls until measured data suggests a need. These do not guarantee throughput and can introduce additional delays. A real market session is necessary to calibrate or revise limits.

Provider protocol references: [streaming market data](https://docs.alpaca.markets/us/docs/streaming-market-data), [real-time stock data](https://docs.alpaca.markets/us/docs/real-time-stock-pricing-data).

## ADR-007: supervised learning and explicit adaptation boundary

Adopt [learning governance v1](learning-governance.md). Generate one immutable factual review for an explicitly stopped run and append the maintainer's accept/correct/defer decision. It is not a predictive-confidence score, and approval of the factual report is not approval of a new model. All automated adaptation is locked; manually pre-registered experiment settings remain available. A future adaptive subsystem must separately persist specific proposals, human approvals, independent validation and rollback, never modifying past observations or a running session. The review uses local committed data only and is calculated after capture stops, not on the live Reflex path.


## ADR-008: preregistered matched intraday hypotheses

Freeze the three simple directional hypotheses and protocol version in a pulse payload using only its observed prefix; no extra feed calls or AI in the Reflex path. Evaluate labels retrospectively on the same reference, horizon and contiguous standard wall-clock session. Keep legacy pulse study unchanged and identify unregistered prior events; do not invent past predictions. Distinguish observed future range (valid provider highs/lows) from predicted targets. Add a tzdata dependency for New York time on hosts without system zoneinfo. Exchange-calendar verification, full-day market-context features, independent validation and adaptive forecasting are deferred. See [Experiment 001](research-plan.md#experiment-001--intraday-direction-and-extent-preregistered-v1).

## ADR-009: separate crypto and equity engines

Use the [crypto engine](crypto-engine.md) with its own protocol/version, config namespace, process and SQLite database. The journal refuses a mixed-asset write under an immediate transaction. Share transport and causal numerical/label-scoring primitives, not trained parameters, interpretation, or historical reviews. Crypto uses continuous UTC windows and dedicated Alpaca US crypto coverage with midpoint-aware bar semantics; equity continues the separate regular wall-clock study. This is deliberately small: one symbol by default, no additional services or provider calls per observation. Validate live before extending scope.

## ADR-010: opt-in local AI evidence bridge

For the measurable requirement that a local AI client independently obtain a bounded, source-timestamped signal packet without copying data, expose two read-only derived evidence views via explicit `--ai-read`. Use a separate stdio MCP adapter (optional pinned SDK) for local Codex; no new network listener or cloud service, no provider feed calls or LLM in capture. The adapter calls only fixed loopback GET endpoints, with timeout, byte cap, no proxies/redirects and schema/asset checks. Live observations and completed-session aggregates are separate; no raw prices, user-authored notes or credentials pass through. This is an operator-enabled context bridge, not an autonomous agent, broker, validated predictor or adaptation endpoint. Provider redistribution/use rights and model-client handling must be reviewed before use. See [setup](ai-evidence-bridge.md).
