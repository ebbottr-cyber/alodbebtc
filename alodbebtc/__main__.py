import argparse
import json
import logging
import mimetypes
import os
import subprocess
from decimal import InvalidOperation
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Event, Thread
from time import time
from urllib.error import HTTPError
from urllib.parse import urlsplit

from .bealod import BEALOD
from .config import ROOT, Settings
from .markets import ETRE
from .paper import Paper

WEB = ROOT / "alodbebtc" / "web"
PAGES = {"/": "index.html", "/app.js": "app.js", "/styles.css": "styles.css"}


def poll(engine, adapter, interval, paper, stop):
    while not stop.is_set():
        wait = interval
        try:
            positions = paper.positions(engine)
            watch = None
            if engine == "bealod":
                quotes, signals, watch = adapter.poll(positions)
            else:
                quotes, signals = adapter.poll(positions)
            paper.step(engine, quotes, signals, int(time()), interval,
                       warming=engine == "etre" and not signals, watch=watch)
        except HTTPError as error:
            logging.warning("%s market data HTTP %s", engine, error.code)
            paper.failed(engine, f"Piyasa kaynağı HTTP {error.code} döndürdü", int(time()))
            if error.code in {418, 429}:
                retry = error.headers.get("Retry-After", "")
                wait = max(60, int(retry)) if retry.isdigit() else 300
        except (OSError, ValueError, InvalidOperation, KeyError, TypeError, subprocess.SubprocessError):
            logging.exception("%s market data or simulator failed", engine)
            paper.failed(engine, "Veri okuması veya simülasyon döngüsü başarısız", int(time()))
        stop.wait(wait)


def handler(paper, intervals):
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            route = urlsplit(self.path).path
            if route == "/api/dashboard":
                payload = json.dumps(paper.dashboard(intervals), default=str).encode()
                self.respond(200, payload, "application/json")
            elif route in PAGES:
                path = WEB / PAGES[route]
                media = mimetypes.guess_type(path)[0]
                self.respond(200, path.read_bytes(), f"{media}; charset=utf-8")
            else:
                self.respond(404, b"Not found", "text/plain")

        def do_POST(self):
            self.send_error(405)

        def respond(self, status, body, media):
            self.send_response(status)
            self.send_header("Content-Type", media)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Content-Security-Policy",
                             "default-src 'self'; base-uri 'none'; frame-ancestors 'none'")
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, format, *args):
            logging.debug(format, *args)

    return Handler


def main():
    parser = argparse.ArgumentParser(description="ALODBEBTC — AI Crypto Trading Terminal")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", default=3000, type=int)
    parser.add_argument("--config", type=Path, default=ROOT / "settings.toml")
    args = parser.parse_args()
    if os.environ.get("ALODBEBTC_MODE", "paper") != "paper":
        parser.error("ALODBEBTC_MODE must be paper")
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    settings = Settings(args.config)
    intervals = {"bealod": settings.polling["solana_seconds"], "etre": settings.polling["binance_seconds"]}
    stop = Event()
    with ThreadingHTTPServer((args.host, args.port), BaseHTTPRequestHandler) as server:
        paper = Paper(ROOT / "var" / "alodbebtc.sqlite3", settings.risks)
        server.RequestHandlerClass = handler(paper, intervals)
        for engine, adapter in (("bealod", BEALOD(settings)), ("etre", ETRE(settings))):
            Thread(target=poll, args=(engine, adapter, intervals[engine], paper, stop), daemon=True).start()
        logging.info("ALODBEBTC paper terminal listening on %s:%s", args.host, args.port)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            stop.set()


if __name__ == "__main__":
    main()
