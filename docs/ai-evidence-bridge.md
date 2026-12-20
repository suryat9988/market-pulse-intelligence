# AI evidence bridge: read, reason, review

## Requirement

Let a local AI client request MPI observations independently, with bounded data and no extra market-provider calls. An agent can reason over a packet without waiting for the operator to copy data. This is an on-demand tool interface, not a new trading agent, model or execution service.

**Boundary:** MPI still has no calibrated prediction, order/risk engine, Robinhood access or autonomous adaptation. This chat running remotely cannot reach a laptop's localhost. A local Codex CLI/IDE session with the explicitly configured stdio MCP server can access its local running MPI. The bridge does not schedule or initiate AI analyses; a client must request a tool call. No public URL, tunnel, cloud database, external AI API key, or direct model-provider request is created by MPI.

## What an AI can read

- `latest_market_evidence(asset, symbol, limit)`: current capture run and feed coverage, data-quality/freshness counters, warmup/gaps, latest derived score, up to 10 recent pulses per selected symbol (at most five symbols), stable event keys, recorded timestamps, shape, relative volume, energy, and preregistered competing hypotheses. Live packets never include subsequent outcomes. Stale/historical signals and unknown evidence must not be treated as new actionable events.
- `completed_session_evidence(asset, run_id)`: derived immutable report from a stopped capture, with matched outcome counts, direction scores, range excursion summaries, decision counts, and limitations. Omit run_id for the most recent completed report. Historical outcomes are not facts known at a past detection. No completed report is an explicit unknown status.

No raw trade or bar prices/payloads, credentials, order or account data, private notebook text, human correction text, mutation API, filesystem path input, arbitrary URL, or automatic knowledge promotion is exposed through these tools. Do not infer unobserved news/order book/macro facts, price targets or probabilities. Use event IDs, run IDs and timestamps to ground factual statements.

## Connect on Windows (PowerShell)

Only enable if your provider permits this derived market-data use and you are comfortable with your AI client's handling of tool outputs. The MCP process itself makes localhost GETs only. A local Codex client can send tool results to its model provider during normal model processing; do not assume all reasoning remains on-device. Never share trading-account credentials or market data beyond authorized use. You can leave the interface disabled and still use normal MPI.

In your MPI repository, after stopping and reviewing any active capture (a new process starts a new run):

```powershell
git pull
python -m pip install -r requirements.txt -r requirements-ai.txt
python -m mpi --asset crypto --ai-read
```

Keep this terminal running; start BTC/USD capture in the crypto dashboard at http://127.0.0.1:8001. Equity can be enabled separately using `python -m mpi --asset equity --ai-read` when needed.

In **another** PowerShell terminal from the project folder, with your local Codex CLI installed and signed in, configure the bridge once. Use absolute paths so Codex can start it from any folder:

```powershell
$pythonPath = (Get-Command python).Source
$bridgePath = (Resolve-Path .\mpi\ai_bridge.py).Path
codex mcp add mpi -- "$pythonPath" "$bridgePath"
codex mcp list
```

If using a virtual environment, activate it in both terminals first so the interpreter includes the optional MCP SDK. Codex uses the same MCP configuration for CLI and IDE extension. Restart the client if necessary. See the [Codex MCP guide](https://developers.openai.com/codex/mcp) and [MCP Python SDK v1 documentation](https://py.sdk.modelcontextprotocol.io/v1/). Pinned optional SDK version is tested separately; the core app does not require it.

Ask the **local Codex client**:

> Use the MPI read-only evidence tools to review current BTC/USD observations. Identify facts with event keys and timestamps, competing hypotheses and contradictions, feed-quality limitations, and one research question. Do not give an order or a price target. If there is insufficient evidence, say so.

Later ask for the latest completed crypto session review. No raw prices or clipboard copy required. The AI client calls the tools when you request analysis; it does not continuously run in the background. You can remove access by stopping the server and relaunching without `--ai-read`; optionally remove the MCP configuration with `codex mcp remove mpi`.

## Failure and data boundaries

Default interface off; disabled endpoints return HTTP 403. Loopback only; existing Host/Origin protection applies. Stdio MCP has no listening port; tool endpoints are fixed to the two local MPI ports 8000 and 8001, overridable by bridge startup flags only. The bridge rejects redirects/proxies, bounds response bytes/time and checks version/asset/type. No retry loops, external requests, raw data export or live-path LLM work. If the local app is off, capture unavailable or no session reviewed, the tool explicitly reports unavailability. Avoid repeated polling; request analysis at a meaningful pulse or after a session.

The normal dashboard remains the operator's interface for settings and review decisions. The AI bridge cannot change configuration, write notes/decisions or start/stop capture. The user's local agent may have separate general-purpose capabilities; the bridge does not grant them. All changes follow existing governance.
