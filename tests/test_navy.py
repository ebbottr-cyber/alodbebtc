import base64
import json
import os
import shutil
import tempfile
import unittest
from pathlib import Path
from threading import Thread
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from alodbebtc import navy_fx
from alodbebtc.__main__ import TerminalServer, handler
from alodbebtc.navy import CURRENCY, PARTS, EventStore, Navy, market_view, portfolio, read_report, report_csv, risk_view
from alodbebtc.panel_auth import PanelAuth
from alodbebtc.v7 import V7

NOW = 1_760_000_000


class PortfolioTests(unittest.TestCase):
    def setUp(self):
        self.markets = {name: market_view(name, {"data_status": "FRESH", "currency": unit,
                                                "max_positions": 20, "positions": [], "status": "RUNNING",
                                                "account": {"equity": 100, "cash": 20, "daily_pnl": -2,
                                                            "win_count": 3, "closed_trade_count": 4},
                                                "history": [{"bucket": NOW - 10, "value": 100},
                                                            {"bucket": NOW, "value": 90}]}, NOW)
                        for name, unit in CURRENCY.items()}
        self.rates = navy_fx.normalized({
            "USDT": [{"at": NOW - 30, "source": "test", "usd_per_unit": 0.98}],
            "TRY": [{"at": NOW - 900, "source": "test", "usd_per_unit": 0.025}],
        }, lambda: NOW)

    def test_currency_conversion_keeps_cash_and_equity_separate(self):
        result = portfolio(self.markets, self.rates, NOW)
        self.assertAlmostEqual(result["totals"]["equity"], 300.5)
        self.assertAlmostEqual(result["totals"]["cash"], 60.1)
        self.assertAlmostEqual(result["totals"]["daily_pnl"], -6.01)
        self.assertEqual(result["win_rate"], .75)
        self.assertIsNone(result["totals"]["used_capital"])
        self.assertAlmostEqual(result["drawdown"], .1)

    def test_missing_data_currency_and_rates_cannot_produce_combined_totals(self):
        self.assertIsNone(portfolio(self.markets, {}, NOW)["totals"]["equity"])
        self.assertIsNone(portfolio(self.markets, self.rates, NOW + 3600)["totals"]["equity"])
        self.markets["bist"]["currency_verified"] = False
        self.assertIsNone(portfolio(self.markets, self.rates, NOW)["totals"]["equity"])
        self.markets["bist"]["currency_verified"] = True
        self.markets["kaiser"]["data_status"] = "STALE"
        self.assertIsNone(portfolio(self.markets, self.rates, NOW)["totals"]["equity"])

    def test_historical_conversion_cannot_look_ahead(self):
        self.rates["TRY"][0]["at"] = NOW
        self.assertEqual(len(portfolio(self.markets, self.rates, NOW)["history"]), 1)

    def test_risk_uses_source_limit_instead_of_target(self):
        self.markets["bist"]["max_positions"] = 10
        self.markets["bist"]["account"]["open_positions"] = 11
        result = risk_view(self.markets)
        self.assertEqual(result["verified_capacity"], 70)
        self.assertEqual(result["target_capacity"], 90)
        self.assertTrue(next(row for row in result["markets"] if row["market"] == "bist")["over_limit"])


class EvidenceTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)

    def test_training_never_promotes_and_classification_metrics_do_not_leak_to_regression(self):
        path = self.root / "training.json"
        path.write_text(json.dumps({"mode": "paper", "live_orders": False, "kind": "training",
                                    "observed_at": NOW, "password": "secret",
                                    "rows": [{"market": "freqai", "model_type": "regression", "accuracy": .99,
                                              "rmse": .005, "auc": 1},
                                             {"market": "kaiser", "model_type": "classification", "accuracy": .7778,
                                              "baseline": .8254, "validation": "COMPLETED", "promotion": True}]}))
        _, (regression, kaiser), _source = read_report(path, "training", lambda: NOW)
        self.assertNotIn("accuracy", regression)
        self.assertNotIn("auc", regression)
        self.assertEqual(regression["rmse"], .005)
        self.assertEqual(kaiser["validation"], "FAILED")
        self.assertFalse(kaiser["automatic_promotion"])
        self.assertNotIn("promotion", kaiser)

    def test_shared_lock_is_observed_and_untouched(self):
        path = self.root / "shared_ai.lock"
        path.write_text("unverified owner")
        navy = Navy(V7({}), {"shared_lock": str(path)})
        result = navy.read("academy", {})["data"]["shared_lock"]
        self.assertEqual(result["status"], "PRESENT")
        self.assertNotIn("owner", result)
        self.assertEqual(path.read_text(), "unverified owner")

    def test_public_fx_uses_decimal_prices_and_verified_closed_bars(self):
        from decimal import Decimal
        from unittest.mock import patch

        with patch("alodbebtc.navy_fx.public_data", return_value={
             "base":"USD", "amount":1, "rates":{"TRY":Decimal("40")}, "date":"2025-10-09"}):
            self.assertEqual(navy_fx.public_try()[0]["usd_per_unit"], .025)
        with patch("alodbebtc.navy_fx.public_data", return_value={
             "error":[], "result":{"USDTUSD":[[NOW - 600,0,0,0,".99",0,0,2],
                                             [NOW - 300,0,0,0,"1.02",0,0,2]], "last":NOW}}):
            self.assertEqual(navy_fx.public_usdt(), [{"at":NOW - 300,"usd_per_unit":.99,"source":"Kraken · USDT/USD"}])

    def test_notifications_deduplicate_and_persist(self):
        risks = {"markets": [{"market": "bist", "over_limit": True, "data_status": "STALE"}]}
        markets = {"bist": {"status": "OFFLINE"}}
        lock = {"status": "UNAVAILABLE"}
        spec = (risks, markets, {"ram_percent": 90, "disk_free": 2 * 1024**3}, lock)
        self.assertEqual(len(EventStore(self.root).read(*spec,NOW)), 5)
        rows = EventStore(self.root).read(*spec,NOW + 60)
        self.assertEqual(len(rows), 5)
        self.assertTrue(all(row["first_at"] == NOW and row["last_at"] == NOW + 60 for row in rows))

    def test_csv_formula_is_literal(self):
        result = report_csv({"data":{"days":1,"period_pnl":None,"currency":"USD",
                                     "trades":{"sample_count":1,"rows":[{"asset":" =1+2","pnl":-1.5}]}}})
        self.assertIn("' =1+2", result)
        self.assertIn("-1.5", result)

    def server(self):
        auth = PanelAuth(self.root / "password")
        v7 = V7({})
        navy = Navy(v7, operations=False)
        server = TerminalServer(("127.0.0.1",0), handler(None,{},None,auth,v7=v7,navy=navy))
        Thread(target=server.serve_forever,daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        return f"http://127.0.0.1:{server.server_port}", auth.expected.decode()

    def test_navy_endpoints_preserve_authentication_and_have_no_order_actions(self):
        base, auth = self.server()
        def request(path, method="GET", authenticated=True):
            headers = {"Authorization": f"Basic {auth}"} if authenticated else {}
            return urlopen(Request(base + path, headers=headers, method=method), timeout=5)
        for part in sorted(PARTS | {f"markets/{market}" for market in CURRENCY}):
            path = f"/api/v7/{part}"
            with self.assertRaises(HTTPError) as denied:
                request(path, authenticated=False)
            self.assertEqual(denied.exception.code,401)
            with request(path) as response:
                self.assertIn("data_status", json.load(response))
                self.assertEqual(response.headers["Cache-Control"],"no-store")
        with self.assertRaises(HTTPError) as method:
            request("/api/v7/orders", "POST")
        self.assertEqual(method.exception.code,405)
        with request("/api/v7/reports?format=csv") as response:
            self.assertIn("attachment",response.headers["Content-Disposition"])

    @unittest.skipUnless(os.environ.get("V7_BROWSER"), "Set V7_BROWSER=1 for Chromium verification")
    def test_desktop_mobile_pwa_and_navigation(self):
        from playwright.sync_api import expect, sync_playwright

        base, _ = self.server()
        with sync_playwright() as playwright:
            chromium = playwright.chromium.launch(executable_path=shutil.which("chromium"), args=["--no-sandbox"])
            try:
                for width, height in ((1920, 1080), (390, 844)):
                    context = chromium.new_context(viewport={"width":width,"height":height},
                        is_mobile=width == 390, has_touch=width == 390, http_credentials={
                            "username":"operator","password":(self.root / "password").read_text().strip()})
                    tab = context.new_page()
                    errors = []
                    tab.on("pageerror", lambda error: errors.append(str(error)))
                    tab.goto(base)
                    expect(tab.get_by_role("heading",name="MARKET ENGINES")).to_be_visible()
                    self.assertEqual(tab.locator(".engine").count(),4)
                    expect(tab.get_by_text("Güncel piyasa verisi yok.", exact=False)).to_be_visible()
                    self.assertTrue(tab.evaluate("document.documentElement.scrollWidth <= innerWidth"))
                    self.assertEqual(tab.evaluate("navigator.serviceWorker.ready.then(r => r.active.state)"),"activated")
                    if capture := os.environ.get("NAVY_CAPTURE"):
                        tab.screenshot(path=str(Path(capture) / f"navy-{width}.png"),full_page=False)
                        tab.screenshot(path=str(Path(capture) / f"navy-{width}-full.png"),full_page=True)
                    if width == 390:
                        tab.get_by_role("button",name="Menüyü aç").click()
                    tab.locator("#navigation [data-page=kaiser]").click()
                    expect(tab.get_by_role("heading",name="KAISER — Solana Meme Coin")).to_be_visible()
                    tab.goto(base + "/#positions")
                    tab.get_by_role("searchbox").fill("BTC")
                    tab.get_by_role("button",name="Filtrele").click()
                    expect(tab.get_by_text("Veri yok",exact=True)).to_be_visible()
                    self.assertEqual(errors,[])
                    context.close()
            finally:
                chromium.close()


if __name__ == "__main__":
    unittest.main()
