"""Local research dashboard and read-only JSON API."""
import argparse
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse
from .config import Settings
from .data import from_csv
from .engine import analyze, Config
from .live import Collector
from .provider import AlpacaStream

WEB = Path(__file__).parent / "web"
MAX_BODY = 8 * 1024 * 1024


class Handler(BaseHTTPRequestHandler):
    def respond(self, body, status=200, content_type="application/json"):
        if content_type == "application/json":
            body = json.dumps(body, allow_nan=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        path = urlparse(self.path).path
        files = {"/": ("index.html", "text/html; charset=utf-8"),
                 "/app.js": ("app.js", "text/javascript; charset=utf-8"),
                 "/style.css": ("style.css", "text/css; charset=utf-8")}
        if path in files:
            file, content_type = files[path]
            self.respond((WEB / file).read_bytes(), content_type=content_type)
        elif path == "/api/health":
            self.respond({"status": "ok", "mode": "research_only"})
        elif path == "/api/live":
            self.respond(self.server.collector.snapshot())
        else:
            self.respond({"error": "Not found"}, 404)

    def do_POST(self):
        if urlparse(self.path).path != "/api/analyze":
            return self.respond({"error": "Not found"}, 404)
        try:
            if self.headers.get_content_type() != "application/json":
                return self.respond({"error": "JSON required."}, 415)
            length = int(self.headers.get("Content-Length", "0"))
            if not 0 < length <= MAX_BODY:
                return self.respond({"error": "Request is empty or exceeds 8 MiB."}, 413)
            payload = json.loads(self.rfile.read(length))
            if not isinstance(payload, dict) or payload.get("source") != "csv":
                raise ValueError("Only real-data CSV input is supported by the research endpoint.")
            cfg = Config(**payload.get("config", {}))
            bars = from_csv(payload["csv"])
            self.respond({"source": "User-imported CSV (provenance not verified)", **analyze(bars, cfg)})
        except (ValueError, TypeError, AttributeError, KeyError, OverflowError) as exc:
            self.respond({"error": str(exc)}, 400)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", default=8000, type=int)
    parser.add_argument("--offline", action="store_true", help="Start without connecting to the data provider.")
    args = parser.parse_args()
    settings = Settings.from_env()
    collector = Collector(settings)
    stream = AlpacaStream(settings, collector)
    server = ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
    server.collector = collector
    if not args.offline:
        stream.start()
    else:
        collector.status("offline","Offline mode; no simulated observations.")
    print(f"Market Pulse Intelligence: http://127.0.0.1:{args.port}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
        if stream.close():
            collector.close()


if __name__ == "__main__":
    main()
