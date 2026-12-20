"""Loopback-only market research dashboard and session/read API."""
import argparse
import json
import sqlite3
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse, parse_qs
from .application import Application, Conflict
from .config import Settings
from .data import from_csv
from .engine import analyze, Config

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
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Content-Security-Policy", "default-src 'self'; script-src 'self'; style-src 'self'; connect-src 'self'; object-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")
        self.send_header("Referrer-Policy","no-referrer")
        self.end_headers()
        self.wfile.write(body)

    def allowed(self):
        allowed_hosts = {f"127.0.0.1:{self.server.server_port}", f"localhost:{self.server.server_port}"}
        host = self.headers.get("Host","")
        origin=self.headers.get("Origin")
        if host not in allowed_hosts or (origin is not None and origin != "http://"+host) or self.headers.get("Sec-Fetch-Site")=="cross-site":
            self.respond({"error":"Only same-origin loopback requests are permitted."},403)
            return False
        return True

    def do_GET(self):
        if not self.allowed():
            return
        parsed=urlparse(self.path)
        path=parsed.path
        files = {"/": ("index.html", "text/html; charset=utf-8"),
                 "/app.js": ("app.js", "text/javascript; charset=utf-8"),
                 "/style.css": ("style.css", "text/css; charset=utf-8")}
        try:
            if path in files:
                file, content_type = files[path]
                self.respond((WEB / file).read_bytes(), content_type=content_type)
            elif path == "/api/health":
                self.respond({"status": "ok", "mode": "research_only"})
            elif path == "/api/live":
                self.respond(self.server.app.snapshot())
            elif path == "/api/evidence/live":
                query=parse_qs(parsed.query)
                if not self.server.app.ai_read:
                    return self.respond({"error":"AI read interface disabled. Enable --ai-read explicitly."},403)
                limit=int(query.get("limit",["5"])[0])
                self.respond(self.server.app.live_evidence(query.get("symbol",[""])[0],limit))
            elif path == "/api/evidence/review":
                if not self.server.app.ai_read:
                    return self.respond({"error":"AI read interface disabled. Enable --ai-read explicitly."},403)
                self.respond(self.server.app.evidence_review(parse_qs(parsed.query).get("run",[""])[0]))
            elif path == "/api/runs":
                self.respond({"runs":self.server.app.runs()})
            elif path == "/api/notes":
                self.respond({"notes":self.server.app.notes()})
            elif path == "/api/review":
                self.respond(self.server.app.review(parse_qs(parsed.query).get("run",[""])[0]))
            elif path == "/api/research":
                query=parse_qs(parsed.query)
                self.respond(self.server.app.research(query.get("run",[""])[0],query.get("symbol",[""])[0]))
            else:
                self.respond({"error": "Not found"}, 404)
        except ValueError as exc:
            self.respond({"error":str(exc)},400)
        except sqlite3.Error:
            self.respond({"error":"Local journal unavailable. Check database and disk space."},503)

    def do_POST(self):
        if not self.allowed():
            return
        path=urlparse(self.path).path
        if path not in {"/api/analyze","/api/session/start","/api/session/stop","/api/notes","/api/review/decision"}:
            return self.respond({"error": "Not found"}, 404)
        try:
            if self.headers.get_content_type() != "application/json":
                return self.respond({"error": "JSON required."}, 415)
            length = int(self.headers.get("Content-Length", "0"))
            if not 0 < length <= MAX_BODY:
                return self.respond({"error": "Request is empty or exceeds 8 MiB."}, 413)
            payload = json.loads(self.rfile.read(length))
            if not isinstance(payload, dict):
                raise ValueError("Expected JSON object.")
            if path == "/api/session/start":
                self.respond(self.server.app.start(payload))
            elif path == "/api/session/stop":
                self.respond(self.server.app.stop_capture())
            elif path == "/api/notes":
                self.respond(self.server.app.add_note(payload),201)
            elif path == "/api/review/decision":
                self.respond(self.server.app.decide_review(payload),201)
            else:
                if self.server.app.settings.asset == "crypto":
                    raise ValueError("Crypto research uses observed crypto journal data only.")
                if payload.get("source") != "csv":
                    raise ValueError("Only real-data CSV input is supported by the research endpoint.")
                cfg = Config(**payload.get("config", {}))
                bars = from_csv(payload["csv"])
                self.respond({"source": "User-imported CSV (provenance not verified)", **analyze(bars, cfg)})
        except Conflict as exc:
            self.respond({"error":str(exc)},409)
        except (ValueError, TypeError, AttributeError, KeyError, OverflowError) as exc:
            self.respond({"error": str(exc)}, 400)
        except sqlite3.Error:
            self.respond({"error":"Local journal unavailable. Check database and disk space."},503)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--asset",choices=("equity","crypto"),default="equity")
    parser.add_argument("--port", type=int)
    parser.add_argument("--offline", action="store_true", help="Start without connecting to the data provider.")
    parser.add_argument("--ai-read", action="store_true", help="Opt in to local derived AI evidence endpoints (review data-sharing permissions first).")
    parser.add_argument("--connect", action="store_true", help="Start a live capture immediately, if credentials are configured.")
    args = parser.parse_args()
    settings = Settings.from_env(args.asset)
    port = args.port if args.port is not None else 8001 if args.asset=="crypto" else 8000
    app = Application(settings, auto_connect=args.connect and not args.offline, ai_read=args.ai_read)
    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    server.app = app
    print(f"Market Pulse Intelligence ({args.asset}): http://127.0.0.1:{server.server_port}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
        app.close()


if __name__ == "__main__":
    main()
