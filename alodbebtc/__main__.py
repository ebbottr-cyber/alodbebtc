import argparse
import json
import logging
import mimetypes
import os
import signal
import sqlite3
import subprocess
import sys
from contextlib import closing, contextmanager
from decimal import InvalidOperation
from logging.handlers import RotatingFileHandler
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Event, Thread
from time import time
from urllib.error import HTTPError
from urllib.parse import parse_qs, urlsplit

from .bealod import BEALOD
from .config import ROOT, Settings
from .markets import ETRE, retry_delay
from .navy import PARTS, Navy, config_navy, report_csv
from .news import News
from .paper import Paper
from .panel_auth import PanelAuth
from .pumpportal import PumpPortal
from .quant import SECTIONS, Quant, configure as config_quant
from .v7 import MARKETS, V7, config_sources

WEB = ROOT / "alodbebtc" / "web"
QUANT_VENDOR = {"lightweight.js", "echarts.js", "force-graph.js", "motion.js"}
PAGES = {"/": "navy.html", "/quant": "quant.html", "/quant.mjs": "quant.mjs", "/quant.css": "quant.css", "/legacy": "index.html", "/navy.css": "navy.css", "/navy.mjs": "navy.mjs", "/app.js": "app.js", "/styles.css": "styles.css",
         "/price-chart.mjs": "price-chart.mjs", "/v7-panel.mjs": "v7-panel.mjs",
         "/manifest.webmanifest": "manifest.webmanifest", "/sw.js": "sw.js",
         "/icon-192.png": "icon-192.png", "/icon-512.png": "icon-512.png"}


def poll(engine, adapter, interval, paper, stop):
    failures = 0
    while not stop.is_set():
        wait = interval
        try:
            positions = paper.positions(engine)
            watch = None
            if engine == "bealod":
                quotes, signals, watch = adapter.poll(positions)
            else:
                quotes, signals = adapter.poll(positions)
            if not stop.is_set():
                paper.step(engine, quotes, signals, int(time()), interval,
                           warming=engine == "etre" and not signals, watch=watch)
            failures = 0
        except HTTPError as error:
            logging.warning("%s market data HTTP %s", engine, error.code)
            paper.failed(engine, f"Piyasa kaynağı HTTP {error.code} döndürdü", int(time()))
            failures += 1
            wait = retry_delay(error.headers, max(60, interval)) if error.code in {418, 429} else (
                max(interval, min(300, interval * 2 ** min(failures, 4)))
            )
        except (OSError, ValueError, InvalidOperation, KeyError, TypeError, subprocess.SubprocessError):
            logging.exception("%s market data or simulator failed", engine)
            paper.failed(engine, "Veri okuması veya simülasyon döngüsü başarısız", int(time()))
            failures += 1
            wait = max(interval, min(300, interval * 2 ** min(failures, 4)))
        stop.wait(wait)


AI_STAGES = [
    {"name": "LightGBM", "version": "V2.3", "status": "Etiketli veri bekliyor",
     "detail": "Yeterli etiketli paper sonucu biriktiğinde başarı olasılığı modeli eğitilecek."},
    {"name": "River Online ML", "version": "V2.4", "status": "Planlandı",
     "detail": "Yeni piyasa verileri ve sonradan oluşan sonuç etiketleriyle sürekli öğrenme."},
    {"name": "Optuna", "version": "Aşama 4", "status": "Planlandı",
     "detail": "Strateji ve model parametrelerinin zaman sıralı doğrulamayla optimizasyonu."},
    {"name": "SHAP", "version": "Aşama 4", "status": "Planlandı",
     "detail": "Eğitilen modelin kararlarına özellik katkısı açıklaması."},
    {"name": "Bağımsız Akademi", "version": "V2.5", "status": "Planlandı",
     "detail": "Qlib ve VectorBT ile araştırma, backtest, strateji karşılaştırması ve shadow trading."},
]


def handler(paper, intervals, news, auth, discovery=None, v7=None, navy=None, quant=None):
    v7 = v7 if v7 is not None else V7({})
    navy = navy if navy is not None else Navy(v7)

    quant = quant if quant is not None else Quant(navy, paper, intervals)

    class Handler(BaseHTTPRequestHandler):
        timeout = 10

        def do_GET(self):
            request = urlsplit(self.path)
            route = request.path
            if route == "/api/health":
                self.json({"status": "running", "mode": "paper"})
                return
            if not auth.allows(self.headers.get("Authorization")):
                self.respond(401, b"Authentication required", "text/plain",
                             challenge='Basic realm="ALODBEBTC", charset="UTF-8"')
                return
            if route == "/api/dashboard":
                data = paper.dashboard(intervals)
                if discovery is not None:
                    data["bealod"]["discovery"] = discovery.state
                data["bealod"]["counterfactuals"] = paper.counterfactuals()
                self.json(data)
            elif route == "/api/v7/dashboard":
                self.json(v7.dashboard())
            elif route == "/api/v7/legacy":
                self.json(paper.transition_positions())
            elif route.startswith("/api/quant/"):
                section = route.removeprefix("/api/quant/").rstrip("/")
                if section not in SECTIONS:
                    self.send_error(404)
                    return
                try:
                    params = parse_qs(request.query, max_num_fields=12)
                    self.json(quant.read(section, params))
                except ValueError:
                    self.send_error(400)
            elif route.startswith("/api/v7/"):
                part = route.removeprefix("/api/v7/").rstrip("/")
                if part not in PARTS and part not in {f"markets/{name}" for name in MARKETS}:
                    self.send_error(404)
                    return
                try:
                    params = parse_qs(request.query, max_num_fields=20)
                except ValueError:
                    self.send_error(400)
                    return
                payload = navy.read(part, params)
                if part == "reports" and params.get("format") == ["csv"]:
                    self.respond(200, report_csv(payload).encode("utf-8-sig"), "text/csv; charset=utf-8",
                                 attachment="alodbebtc-v7-report.csv")
                elif part == "reports" and params.get("format") == ["json"]:
                    self.respond(200, json.dumps(payload, allow_nan=False).encode(), "application/json",
                                 attachment="alodbebtc-v7-report.json")
                else:
                    self.json(payload)
            elif route == "/api/news":
                self.json(news.snapshot())
            elif route == "/api/ai":
                self.json({"stages": AI_STAGES, "stats": paper.strategy_stats()})
            elif route == "/api/reconcile":
                self.json(paper.reconcile())
            elif route == "/api/counterfactuals":
                self.json(paper.counterfactuals())
            elif route == "/api/chart":
                params = parse_qs(request.query)
                engine = params.get("engine", [""])[0]
                asset = params.get("asset", [""])[0]
                if engine not in intervals or not asset or len(asset) > 44:
                    self.send_error(400)
                    return
                self.json({**paper.chart(engine, asset), "gap": intervals[engine] * 3})
            elif route.startswith("/quant/vendor/") and route.removeprefix("/quant/vendor/") in QUANT_VENDOR:
                path = WEB / "quant-vendor" / route.removeprefix("/quant/vendor/")
                if path.is_file():
                    self.respond(200, path.read_bytes(), "text/javascript; charset=utf-8")
                else:
                    self.send_error(404)
            elif route in PAGES:
                path = WEB / PAGES[route]
                media = {".mjs": "text/javascript", ".webmanifest": "application/manifest+json"}.get(
                    path.suffix, mimetypes.guess_type(path)[0])
                self.respond(200, path.read_bytes(), media if path.suffix == ".png" else f"{media}; charset=utf-8")
            else:
                self.respond(404, b"Not found", "text/plain")

        def json(self, value):
            self.respond(200, json.dumps(value, default=str).encode(), "application/json")

        def do_POST(self):
            self.send_error(405)

        def respond(self, status, body, media, challenge=None, attachment=None):
            self.send_response(status)
            self.send_header("Content-Type", media)
            if challenge:
                self.send_header("WWW-Authenticate", challenge)
            if attachment:
                self.send_header("Content-Disposition", f'attachment; filename="{attachment}"')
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


@contextmanager
def runtime_lock(directory):
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    with closing(sqlite3.connect(directory / "runtime.lock", timeout=0)) as lock:
        try:
            lock.execute("BEGIN EXCLUSIVE")
        except sqlite3.OperationalError as error:
            if error.sqlite_errorcode in {sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED}:
                raise ValueError("Bu veri dizininde başka bir ALODBEBTC süreci çalışıyor") from None
            raise
        yield


class TerminalServer(ThreadingHTTPServer):
    workers = ()

    def service_actions(self):
        if any(not worker.is_alive() for worker in self.workers):
            raise RuntimeError("ALODBEBTC arka plan görevi durdu")


def terminate(_signal, _frame):
    raise KeyboardInterrupt


def main():
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="backslashreplace")
    parser = argparse.ArgumentParser(description="ALODBEBTC — AI Crypto Trading Terminal")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", default=3000, type=int)
    parser.add_argument("--config", type=Path, default=ROOT / "settings.toml")
    parser.add_argument("--data-dir", type=Path, default=ROOT / "var")
    parser.add_argument("--log-file", type=Path)
    parser.add_argument("--v7-sources", type=Path, help="Harici paper motorları için kaynak tanımları")
    maintenance = parser.add_mutually_exclusive_group()
    maintenance.add_argument("--check", action="store_true", help="Kurulumu ve yapılandırmayı ağ erişimi olmadan doğrula")
    maintenance.add_argument("--backup", type=Path, help="Paper defterini yeni bir SQLite dosyasına yedekle")
    args = parser.parse_args()
    if os.environ.get("ALODBEBTC_MODE", "paper") != "paper":
        parser.error("ALODBEBTC_MODE must be paper")
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    database = args.data_dir / "alodbebtc.sqlite3"
    try:
        settings = Settings(args.config)
        source_config = args.v7_sources or args.data_dir / "v7-sources.toml"
        monitor_only = args.v7_sources is not None or source_config.exists()
        sources = config_sources(source_config) if monitor_only else {}
        navy_config = config_navy(source_config) if monitor_only else {}
        quant_config = config_quant(source_config) if monitor_only else {}
        adapters = {} if monitor_only else {"bealod": BEALOD(settings), "etre": ETRE(settings)}
        if not 0 <= args.port <= 65535:
            raise ValueError("Geçersiz port")
        if args.backup is not None:
            Paper.backup(database, args.backup)
            return
        if args.check:
            if args.data_dir.exists() and not args.data_dir.is_dir():
                raise ValueError("Veri yolu bir dizin olmalıdır")
            if database.exists():
                # WAL may need to open shared-memory sidecars even for a schema read.
                with closing(sqlite3.connect(database, timeout=5)) as db:
                    db.execute("PRAGMA query_only=ON")
                    Paper.check_schema(db)
            if any(not (WEB / page).is_file() for page in PAGES.values()):
                raise ValueError("Panel dosyaları eksik")
            if not (ROOT / "etre" / "strategy.py").is_file():
                raise ValueError("ETRE motoru eksik")
            print("ALODBEBTC paper kurulumu doğrulandı.")
            return
    except (OSError, ValueError, KeyError, InvalidOperation, TypeError, sqlite3.Error) as error:
        parser.error(str(error))

    intervals = {"bealod": settings.polling["solana_seconds"], "etre": settings.polling["binance_seconds"]}
    stop = Event()
    news = News()
    signal.signal(signal.SIGTERM, terminate)
    try:
        with TerminalServer((args.host, args.port), BaseHTTPRequestHandler) as server, runtime_lock(args.data_dir):
            paper = Paper(database, settings.risks, read_only=monitor_only)
            auth = PanelAuth(args.data_dir / "panel.password")
            if args.log_file is not None:
                log = RotatingFileHandler(args.log_file, maxBytes=2_000_000, backupCount=3, encoding="utf-8")
                log.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
                logging.getLogger().addHandler(log)
            discovery = None if monitor_only else PumpPortal(paper.save_pump_event)
            if discovery is not None:
                adapters["bealod"].pump_candidates = paper.pump_candidates
                adapters["bealod"].counterfactual_targets = paper.counterfactual_targets
            v7 = V7(sources)
            navy = Navy(v7, navy_config, args.data_dir if monitor_only else None)
            quant = Quant(navy, paper, intervals, quant_config)
            server.RequestHandlerClass = handler(paper, intervals, news, auth, discovery, v7, navy, quant)
            server.workers = [
                Thread(name=engine, target=poll, args=(engine, adapter, intervals[engine], paper, stop), daemon=True)
                for engine, adapter in adapters.items()
            ] + [
                Thread(name="news", target=news.run, args=(stop,), daemon=True),
            ]
            if discovery is not None:
                server.workers.append(Thread(name="pumpportal", target=discovery.run, args=(stop,), daemon=True))
            for worker in server.workers:
                worker.start()
            logging.info("ALODBEBTC paper terminal listening on %s:%s", args.host, server.server_port)
            try:
                server.serve_forever()
            finally:
                stop.set()
                for worker in server.workers:
                    worker.join(timeout=20)
    except KeyboardInterrupt:
        pass
    except (OSError, ValueError, sqlite3.Error) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
