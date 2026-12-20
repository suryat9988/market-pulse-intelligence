"""Read-only MCP adapter. No database access, keys, remote requests or order tools."""
import argparse
import json
from urllib.parse import urlencode
from urllib.request import Request, build_opener, ProxyHandler, HTTPRedirectHandler
from urllib.error import HTTPError, URLError

MAX_RESPONSE = 256 * 1024
ASSETS = {"equity":8000,"crypto":8001}
SCHEMA = "mpi-evidence-v1"


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def read_packet(asset, kind, query, ports=None):
    ports=ASSETS if ports is None else ports
    if asset not in ASSETS or kind not in ("live","review"):
        return {"status":"unavailable","error":"Choose equity or crypto and live or review."}
    port=ports[asset]
    url=f"http://127.0.0.1:{port}/api/evidence/{kind}?"+urlencode(query)
    try:
        # Disable proxies and redirects: local read-only GETs only.
        opener=build_opener(ProxyHandler({}),NoRedirect())
        with opener.open(Request(url,method="GET"),timeout=5) as response:
            body=response.read(MAX_RESPONSE+1)
        if len(body)>MAX_RESPONSE:
            return {"status":"unavailable","error":"Evidence response exceeds bounded size."}
        packet=json.loads(body)
        if not isinstance(packet,dict) or packet.get("schema")!=SCHEMA or packet.get("asset")!=asset:
            return {"status":"unavailable","error":"Unexpected evidence schema or asset. Verify local MPI port."}
        expected="live_observations" if kind=="live" else "completed_session_review"
        if packet.get("packet_type")!=expected:
            return {"status":"unavailable","error":"Unexpected packet type."}
        return packet
    except HTTPError as exc:
        code=exc.code
        exc.close()
        return {"status":"unavailable","error":f"MPI returned HTTP {code}. Confirm correct asset/port, --ai-read, and selection."}
    except (URLError,TimeoutError,OSError,ValueError):
        return {"status":"unavailable","error":"Local MPI evidence unavailable; check server, mode and capture. Do not invent data."}


def build_server(ports=None):
    from mcp.server.fastmcp import FastMCP
    from mcp.types import ToolAnnotations
    server=FastMCP("MPI read-only evidence",instructions=(
        "Research only. Use the live tool to identify observed facts, feed quality, causal frozen hypotheses and their uncertainties. "
        "Use the completed review tool for descriptive historical evaluation only. "
        "Distinguish observations, hypotheses, contradictions and unknowns; cite event keys and run IDs. "
        "No predictive probability, price target, broker order, autonomous adaptation or trade instruction. "
        "Do not treat missing/quiet/stale data as a market signal. "
        "Tools expose bounded derived market evidence only after operator opt-in. Do not bypass this interface or access credentials."
    ))
    read_only=ToolAnnotations(readOnlyHint=True,destructiveHint=False,idempotentHint=True,openWorldHint=False)

    @server.tool(annotations=read_only)
    def latest_market_evidence(asset: str="crypto",symbol: str="",limit: int=5) -> dict:
        """Fetch current derived observations and recent confirmed pulses from local MPI, not a forecast."""
        if type(limit) is not int or not 1<=limit<=10:
            return {"status":"unavailable","error":"Choose 1–10 signals."}
        if not isinstance(symbol,str) or len(symbol)>25:
            return {"status":"unavailable","error":"Invalid symbol."}
        return read_packet(asset,"live",{"symbol":symbol,"limit":limit},ports)

    @server.tool(annotations=read_only)
    def completed_session_evidence(asset: str="crypto",run_id: str="") -> dict:
        """Read a stopped-session aggregate evaluation, latest if run_id omitted; not live evidence."""
        if not isinstance(run_id,str) or len(run_id)>32:
            return {"status":"unavailable","error":"Invalid run ID."}
        return read_packet(asset,"review",{"run":run_id},ports)

    return server


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--equity-port",type=int,default=8000)
    parser.add_argument("--crypto-port",type=int,default=8001)
    args=parser.parse_args()
    if not all(1<=p<=65535 for p in (args.equity_port,args.crypto_port)):
        parser.error("Choose a valid local port.")
    build_server({"equity":args.equity_port,"crypto":args.crypto_port}).run(transport="stdio")


if __name__=="__main__":
    main()
