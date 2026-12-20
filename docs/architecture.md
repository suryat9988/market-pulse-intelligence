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

Trade-off: synchronous per-event writes and small dashboard snapshots are clear but not a proven low-latency/high-throughput architecture. Benchmark real receipt age, processing cost, disk use; if warranted add bounded capture queues, batch transactions and backpressure, recording loss or shutdown instead of quietly dropping data.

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
