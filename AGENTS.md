# MPI contributor instructions

- Research only. No synthetic/fictional market feed, broker execution, credentials, or advice to trade.
- Use real provider timestamps and local receipt timestamps; preserve original provider data and run configuration.
- Keep the numerical live Reflex path causal and separate from slower Brain/AI reasoning and future labels.
- Preserve feed coverage and data quality/freshness status. Never fill a missing bar silently.
- Keep credentials and market journals out of Git; respect source licenses.
- Test prefix invariance, gap boundaries, timestamp semantics, storage errors and provider protocol when changing these components.
- Use controlled unit-test fixtures only; do not expose these as market data.
- Run `python -m unittest discover -s tests -v` before submitting changes.
- Read docs/architecture.md and docs/research-plan.md and document architectural trade-offs.
- Do not introduce AI agents, additional infrastructure, or a broker-order endpoint without a measurable research requirement and independent review.
