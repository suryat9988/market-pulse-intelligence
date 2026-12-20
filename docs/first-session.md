# First live-session checklist

## Before connecting

- [ ] Create/activate virtual environment and install requirements.
- [ ] Obtain legitimate market-data credentials; place in local .env.
- [ ] Confirm provider feed entitlement; IEX is one exchange, never advertise it as consolidated.
- [ ] Synchronize laptop clock and use a stable network; note actual connection type.
- [ ] Run unit tests. Start the dashboard. Open Settings, select feed, watchlist and capture detail, and click Start new capture.
- [ ] Check that feed status moves from connecting to subscribed/quiet/streaming or shows an actionable error. Verify expected actual exchange timestamps and price fields.
- [ ] Do not fabricate observations if no data arrives.

## During capture

- [ ] Record provider/feed, actual run ID, watchlist and configuration.
- [ ] Inspect per-symbol trade/bar age P50/P95/P99 vs batch processing and SQLite commit P95; note events per commit. Begin with the default three-symbol watchlist, narrow to one symbol or choose bars-only capture if throughput is a problem. Do not change mode mid-run.
- [ ] Watch for exclusions, silence, gaps, corrections and disk usage.
- [ ] Note a specific unusual pulse and hypothesize why; do not change parameter settings based on a single result.
- [ ] Keep the app research-only. No automatic orders.

## After the session

- [ ] Stop using the dashboard Stop capture button to generate the session review (Ctrl+C only closes the app) and retain the local database securely under applicable feed licensing terms.
- [ ] Run `python -m mpi.research --symbol NVDA --output exports/nvda-research.json`.
- [ ] Inspect coverage and counts; missing labels are null, not zero. Accept, correct or defer the factual summary. Automated adaptation remains locked.
- [ ] Use the Research workspace to select the captured run, evaluate outcomes and append a hypothesis note. Discuss what was observable vs assumed. Document which hypotheses held up, which failed, and proposed next experiment.
- [ ] Evaluate throughput before deciding whether to add an asynchronous bounded queue, SSE, Angular or further services.
