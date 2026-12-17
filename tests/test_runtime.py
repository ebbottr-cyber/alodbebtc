import base64
import json
import os
import struct
import subprocess
import sys
import tempfile
import unittest
from contextlib import closing
from datetime import UTC, datetime
from email.utils import format_datetime
from pathlib import Path
from threading import Thread
from time import time
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from alodbebtc.__main__ import TerminalServer, handler, runtime_lock
from alodbebtc.bealod_strategy import PoolContext, evaluate
from alodbebtc.config import ROOT, Settings
from alodbebtc.markets import D, Quote, Signal, retry_delay
from alodbebtc.news import News, parse_feed
from alodbebtc.panel_auth import PanelAuth
from alodbebtc.paper import Paper
from alodbebtc.pump_curve import DISCRIMINATOR, PROGRAM, decode_curve, matching_curve
from alodbebtc.pumpportal import parse_event


class RuntimeTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.data = self.root / "alodbebtc.sqlite3"
        self.settings = Settings(ROOT / "settings.toml")
        self.now = int(time())
        self.ledger = Paper(self.data, self.settings.risks)
        self.intervals = {"bealod": 30, "etre": 60}

    def test_process_lock_spans_ports_and_releases(self):
        with runtime_lock(self.root):
            with self.assertRaisesRegex(ValueError, "başka"):
                with runtime_lock(self.root):
                    self.fail("duplicate instance entered")
        with runtime_lock(self.root):
            self.assertTrue(self.data.exists())

    def test_restarts_preserve_positions_cash_and_chart(self):
        signal = {"BTCUSDT": Signal("short", "ETRE test", self.now)}
        quote = Quote("BTCUSDT", "BTCUSDT", "BTCUSDT", D(99), D(101), self.now - 10,
                      source_at=self.now - 11)
        self.ledger.step("etre", [quote], signal, self.now - 10, 60)
        self.ledger = Paper(self.data, self.settings.risks)
        self.ledger.step("etre", [quote], signal, self.now - 10, 60)
        first = self.ledger.chart("etre", "BTCUSDT")
        self.assertEqual(first["fills"][0]["price"], "99")
        self.assertEqual(first["points"][0]["price"], "100")
        self.assertEqual(first["points"][0]["ts"], self.now - 11)
        self.assertEqual(len(first["fills"]), 1)
        current = Quote("BTCUSDT", "BTCUSDT", "BTCUSDT", D(88), D(89), self.now, source_at=self.now)
        self.ledger.step("etre", [current], {"BTCUSDT": Signal("flat", "ETRE test", self.now)}, self.now, 60)
        result = self.ledger.reconcile()["etre"]
        self.assertEqual(result["checked_fills"], 2)
        self.assertEqual(result["status"], "PASS")
        self.assertGreater(result["calculated"]["realized"], 0)
        with self.ledger.write() as db:
            db.execute("UPDATE accounts SET cash='0' WHERE engine='etre'")
        self.assertEqual(self.ledger.reconcile()["etre"]["status"], "FAIL")

    def test_reconciliation_detects_position_quantity_corruption(self):
        signal = {"ETHUSDT": Signal("long", "test", self.now)}
        quote = Quote("ETHUSDT", "ETHUSDT", "ETHUSDT", D(100), D(100), self.now, source_at=self.now)
        self.ledger.step("etre", [quote], signal, self.now, 60)
        self.assertEqual(self.ledger.reconcile()["etre"]["status"], "PASS")
        with self.ledger.write() as db:
            db.execute("UPDATE positions SET qty='999' WHERE engine='etre'")
        report = self.ledger.reconcile()["etre"]
        self.assertEqual(report["status"], "FAIL")
        self.assertEqual(report["invalid_positions"], ["ETHUSDT"])

    def test_archive_preserves_rejected_decisions_and_mismatched_source_age(self):
        signal = {"BTCUSDT": Signal("long", "test", self.now)}
        quote = Quote("BTCUSDT", "BTCUSDT", "BTCUSDT", D(99), D(101), self.now, source_at=self.now - 17)
        self.ledger.step("etre", [quote], signal, self.now, 60)
        self.assertFalse(self.ledger.chart("etre", "BTCUSDT")["points"])
        self.ledger.step("bealod", [], {}, self.now, 30, watch=[
            {"asset": "mint", "symbol": "TOKEN", "risk_status": "Fiyat doğrulanamadı"},
        ])
        archived = self.ledger.dashboard(self.intervals)["bealod"]["decisions"]
        self.assertEqual(archived[0]["risk_status"], "Fiyat doğrulanamadı")
        self.assertFalse(self.ledger.positions("bealod"))

    def test_pumpportal_replay_and_graduation_keep_mint_and_creator(self):
        mint, creator, curve = "A" * 38 + "pump", "B" * 44, "C" * 44
        created = parse_event({"txType": "create", "mint": mint, "traderPublicKey": creator,
                               "bondingCurveKey": curve, "signature": "D" * 88, "pool": "pump"}, self.now)
        migrated = parse_event({"txType": "migrate", "mint": mint, "signature": "E" * 88,
                                "pool": "pump-amm"}, self.now + 1)
        self.assertIsNone(parse_event({"txType": "sell", "mint": mint}, self.now))
        self.assertIsNone(parse_event({"txType": "migrate", "mint": mint, "signature": "bad"}, self.now))
        self.ledger.save_pump_event(migrated)
        self.ledger.save_pump_event(created)
        self.ledger.save_pump_event(created)
        reopened = Paper(self.data, self.settings.risks)
        row = reopened.pump_candidates()[mint]
        self.assertEqual((row["kind"], row["pool"], row["creator"], row["curve"]),
                         ("migrate", "pump-amm", creator, curve))
        with closing(reopened.connect()) as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM pump_events").fetchone()[0], 2)
        self.assertEqual(row["creator_history"]["observed_launches"], 1)
        self.assertEqual(row["creator_history"]["observed_graduations"], 1)
        self.assertFalse(reopened.positions("bealod"))

    def test_counterfactual_only_uses_same_pool_and_timely_verified_price(self):
        start = self.now - 3700
        watch = [{"asset": "MEME", "symbol": "MEME", "strategy": {
            "eligible": False, "reason": "Hacim ivmesi yetersiz",
        }}]

        def quote(pair, price, age):
            stamp = start + age
            return Quote("MEME", "MEME", pair, D(price), D(price), stamp,
                         liquidity=D(10000), source_at=stamp)

        self.ledger.step("bealod", [quote("original", "1", 0)], {}, start, 30, watch=watch)
        samples = self.ledger.counterfactuals()
        self.assertEqual({row["due"] - start for row in samples}, {900, 3600})
        self.ledger.step("bealod", [quote("different", "9", 900)], {}, start + 900, 30)
        self.assertTrue(all(row["evaluated"] is None for row in self.ledger.counterfactuals()))
        self.ledger.step("bealod", [quote("original", "1.2", 940)], {}, start + 940, 30)
        items = {row["due"] - start: row for row in self.ledger.counterfactuals()}
        self.assertEqual(items[900]["change_pct"], D(20))
        self.assertIsNone(items[3600]["evaluated"])
        self.assertFalse(self.ledger.positions("bealod"))
        self.assertEqual(self.ledger.reconcile()["bealod"]["checked_fills"], 0)

    def test_pump_discovery_keeps_mature_and_migrated_mints_in_a_launch_burst(self):
        migrated, mature = "A" * 38 + "pump", "B" * 38 + "pump"
        for index in range(23):
            suffix = "123456789ABCDEFGHJKLMNPQRSTUVWXYZ"[index]
            mint = "C" * 37 + suffix + "pump"
            self.ledger.save_pump_event(parse_event({
                "txType": "create", "mint": mint, "signature": "D" * 87 + suffix,
            }, self.now-index))
        for kind, mint in (("create", mature), ("migrate", migrated)):
            self.ledger.save_pump_event(parse_event({
                "txType": kind, "mint": mint, "signature": "E" * 88,
            }, self.now - 3600))
        universe = self.ledger.pump_candidates()
        self.assertEqual(len(universe), 20)
        self.assertIn(mature, universe)
        self.assertEqual(next(iter(universe)), migrated)

    def test_backup_is_consistent_and_does_not_overwrite(self):
        destination = self.root / "backup.sqlite3"
        Paper.backup(self.data, destination)
        copied = Paper(destination, self.settings.risks)
        self.assertEqual(copied.reconcile(), self.ledger.reconcile())
        with self.assertRaises(FileExistsError):
            Paper.backup(self.data, destination)

    def test_protected_panel_endpoints_and_read_only_execution(self):
        auth = PanelAuth(self.root / "panel.password")
        service = TerminalServer(("127.0.0.1", 0), handler(self.ledger, self.intervals, News(), auth))
        thread = Thread(target=service.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(service.server_close)
        self.addCleanup(service.shutdown)
        base = f"http://127.0.0.1:{service.server_port}"
        with urlopen(base + "/api/health", timeout=3) as result:
            self.assertEqual(json.load(result)["mode"], "paper")
        for endpoint in ("/", "/api/dashboard", "/api/news", "/api/chart?engine=etre&asset=BTCUSDT",
                         "/api/reconcile", "/api/ai", "/api/counterfactuals"):
            with self.assertRaises(HTTPError) as error:
                urlopen(base + endpoint, timeout=3)
            self.assertEqual(error.exception.code, 401)
        password = (self.root / "panel.password").read_text().strip()
        encoded = base64.b64encode(f"operator:{password}".encode()).decode()
        headers = {"Authorization": f"Basic {encoded}"}
        with urlopen(Request(base + "/api/reconcile", headers=headers), timeout=3) as result:
            self.assertEqual(json.load(result)["bealod"]["status"], "PASS")
        with self.assertRaises(HTTPError) as error:
            urlopen(Request(base + "/api/orders", method="POST", headers=headers), timeout=3)
        self.assertEqual(error.exception.code, 405)

    def test_live_mode_rejected_before_initializing_data(self):
        directory = self.root / "live"
        result = subprocess.run(
            [sys.executable, "-m", "alodbebtc", "--data-dir", str(directory)], cwd=ROOT,
            env={**os.environ, "ALODBEBTC_MODE": "live"}, capture_output=True, text=True, timeout=5,
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("must be paper", result.stderr)
        self.assertFalse(directory.exists())


class FeaturesTests(unittest.TestCase):
    def test_strategy_respects_market_lifecycle_and_volume(self):
        limits = Settings(ROOT / "settings.toml").bealod
        now = int(time())
        quote = Quote("MEME", "MEME", "pair", D(1), D(1), now, D(60000), D(5), D(7000), D(".65"))
        decision = evaluate(quote, PoolContext(now - 600, D(30000), D(8), 25), limits, now)
        self.assertEqual(decision.phase, "Açılış")
        self.assertFalse(decision.eligible)
        context = PoolContext(now - 2700, D(30000), D(8), 25)
        scored = evaluate(quote, context, limits, now)
        self.assertTrue(scored.eligible)
        self.assertEqual(scored.score, sum(scored.components.values()))
        self.assertIn("Puan", scored.rule)
        slow = PoolContext(now - 2700, D(60000), D(8), 25)
        rejected = evaluate(quote, slow, limits, now)
        self.assertEqual(rejected.reason, "Hacim ivmesi yetersiz")
        self.assertFalse(rejected.eligible)
        self.assertLess(rejected.score, scored.score)

    def test_pump_curve_pda_and_account_layout(self):
        mint = "41johMKbjXEKzbGSwx3o9Mdf7yEd8bLZR4Lee4T7pump"
        curve = "E1mtZamPa1CJUJoBRxgNruHUkexAE26SXeocYWfih8VT"
        self.assertTrue(matching_curve(mint, curve))
        self.assertFalse(matching_curve(mint, "GLvYguBXJA5c5aGNncZqLLE3aDWuX15qfj4ev7H22n1P"))
        encoded = base64.b64encode(DISCRIMINATOR + struct.pack("<5QB", 100, 200, 30, 140, 150, 0)).decode()
        account = {"owner": PROGRAM, "executable": False, "data": [encoded, "base64"]}
        decoded = decode_curve(account, 10, 1000)
        self.assertEqual((decoded["remaining_token_raw"], decoded["quote_reserve_raw"], decoded["slot"]),
                         ("30", "140", 10))
        self.assertFalse(decoded["complete"])
        with self.assertRaises(ValueError):
            decode_curve({**account, "owner": mint}, 10, 1000)

    def test_rss_picks_real_source_domain_and_drops_invalid_records(self):
        now = int(time())
        published = format_datetime(datetime.fromtimestamp(now - 60, UTC))
        raw = f"""<rss><channel>
          <item><title>Market news</title><link>https://decrypt.co/123</link><pubDate>{published}</pubDate></item>
          <item><title>Invalid URL</title><link>https://invalid.example/123</link><pubDate>{published}</pubDate></item>
          <item><title>Missing date</title><link>https://decrypt.co/456</link></item>
        </channel></rss>""".encode()
        self.assertEqual([item["url"] for item in parse_feed(raw, "Decrypt", "decrypt.co", now)],
                         ["https://decrypt.co/123"])
        with self.assertRaises(ValueError):
            parse_feed(b"<!DOCTYPE rss><rss/>", "Decrypt", "decrypt.co", now)

    def test_retry_after_supports_seconds_and_http_date(self):
        self.assertEqual(retry_delay({"Retry-After": "120"}), 120)
        stamp = format_datetime(datetime.fromtimestamp(time() + 120, UTC))
        self.assertGreaterEqual(retry_delay({"Retry-After": stamp}), 119)
        self.assertEqual(retry_delay({"Retry-After": "bogus"}, 90), 90)
