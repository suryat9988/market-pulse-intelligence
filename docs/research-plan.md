# From observation to understanding

## Central hypothesis

Does the observed early shape of a normalized return impulse add information about future directional persistence compared with ordinary raw momentum?

A stock is not a physical transmission system. We observe prices and order events; we do not control market pulses. Pulse shaping is an analogy and inspiration for signal extraction, not a theorem of market predictability.

## Phase gates

1. **Observe:** secure real feed, immutable observations, actual latency percentiles, clock sync, quality/exclusion counts, session/coverage labels. Verify laptop connection and actual data; report empty or unavailable data honestly.
2. **Detect:** study causal filtered returns, RMS normalization, confirmation delay, shape, energy, persistence and decay. Compare pre-registered settings. Check gap resets and duplicate rejection. Replay actual recorded data, never fabricate a market session.
3. **Understand:** add session/time-of-day context, volatility and liquidity, macro surprises, Treasury yields/VIX/sector confirmation, relative strength and cross-asset lead/lag, VWAP and order/quote context. Source timestamps must prevent look-ahead. Evaluate relationships rather than assume causality.
4. **Reason:** research/critic agent with typed hypotheses, evidence, counterevidence and timestamps; RAG and knowledge graph if warranted. Brain/reflex split. Investigate selective memory and epistemic judgment (observed facts, unknowns, indirect evidence). Record source, provenance, contradictions and later outcomes.
5. **Learn and validate:** real-event labels, chronologically separated held-out data, matched simple baselines, walk-forward tests, purge overlapping labels, block/bootstrap uncertainty, concept drift, calibration and failed-regime reports. Evaluate parameter sensitivity and report null/negative results.
6. **Options research only after underlying validation:** delta, gamma, theta, vega, IV, spread, OI, liquidity, expiration, possible hedging scenarios. Historical chain data/entitlements and quote timestamps; don't infer dealer positions from unobserved quantities.
7. **If further deployment is justified:** separate deterministic risk controls, paper-only execution research, costs/latency/fills and independent evaluation. Not part of the initial application.

## v0.2 mathematical definitions

For chronological real minute closes P(t), log return r(t)=log(P(t))−log(P(t−1)). Causal finite exponential filter S(t)=sum(w[k] r(t−k))/sum(w[k]), where w[k]=2^(−k/max(1,N/2)) for k=0…N−1. No centered filter. Score S(t)/prior rolling RMS(S), with a small numerical floor. Score is not a statistical z-score or probability.

A pulse is confirmed on the M-th consecutive above-threshold same-sign observation. Shape is the ratio of final to initial absolute filtered return in the observed prefix: >1.25 expanding, <0.8 decaying, otherwise steady. These thresholds are provisional. Pulse energy is the sum of squared filtered amplitudes in bp². Direction denotes observed filtered-return sign, not a trade.

Later research: matched filters, causal/delayed wavelets, adaptive/Kalman filters, autocorrelation and cross-correlation, change-point detection, event-clustering models. Test incremental value over simple momentum before introducing complexity.

## First experiment record template

- Research question:
- Observed time and source:
- Configuration and run ID:
- Hypothesis before seeing outcomes:
- Alternative explanations / disconfirming evidence:
- Data gaps, latency, clock skew:
- Observed outcomes:
- What did we learn; what failed?
- Decision: retain/change/reject hypothesis (and why):


## Experiment 001 — intraday direction and extent (preregistered v1)

User objective: understand direction from an observed intraday pulse to later time points, especially the standard 16:00 ET endpoint, and the size of the further movement. Do not confuse direction from an observed signal with open-to-close direction or predict the whole day's high/low before observing it.

**Competing hypotheses, frozen in each new pulse record at confirmation:**
1. Continuation: future direction matches the signed filtered pulse.
2. Reversal: future direction opposes the pulse.
3. Raw momentum: future direction matches last span-bar closing-price change. Flat or insufficient history means abstain. Compare all three on the same non-flat, fully labeled pulse events where all made a directional call. Continuation/reversal are complementary, not independent predictors.

**Direction labels:** reference is next contiguous accepted minute-bar close, strictly after the recorded detection time; evaluate reference-to-exit log return at 5, 15, 30, 60 minutes and the 15:59 bar's close (16:00 ET). A window must be contiguous and within the same weekday 09:30–16:00 America/New_York wall-clock window; missing reference, late detection, early interruption, insufficient bars, or midnight/session crossing results in unknown. The wall-clock endpoint is NOT an exchange-calendar-verified close; early closes and extended-hours observations need an authoritative calendar before a production session forecast. Flat outcomes are reported separately. The reference is not an executable fill.

**Extent labels:** realized maximum upside and downside from the reference close through the same future interval, from accepted provider highs/lows AFTER the reference bar, including the reference in the extrema. If any future high/low is missing or inconsistent, range is null; direction may remain usable. Do not infer ordering of touches within a bar. Report sample count, median observed excursions in log basis points, and individual reference/range prices in JSON. These are historical descriptive measurements, NOT intraday price targets.

**Validation:** report registered, missing, flat, matched and range counts. No retrospective guesses on older pulses lacking a frozen version. No learned probabilities or predicted range yet. The first live day is data collection, with no edge claimed; develop time-of-day and regime-conditioned direction/range distributions only after collecting several independent sessions, pre-registering a held-out comparison and defining evidence and uncertainty criteria. Never optimize on the target day's future observations. Any changed rule needs the supervised adaptation gate.
