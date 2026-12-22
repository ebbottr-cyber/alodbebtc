import os
import shutil
import tempfile
import unittest
from pathlib import Path
from threading import Thread
from time import time

from alodbebtc.__main__ import TerminalServer, handler
from alodbebtc.config import ROOT, Settings
from alodbebtc.news import News
from alodbebtc.panel_auth import PanelAuth
from alodbebtc.paper import Paper
from alodbebtc.v7 import LIMITS


class MobileFixture:
    failed = False

    def dashboard(self):
        if self.failed:
            return {"mode": "paper", "markets": {
                market: {"status": "RUNNING", "data_status": "STALE" if market == "kaiser" else "FRESH",
                         "data_at": time() - 70, "account": {"cash": 9000}, "max_positions": limit}
                for market, limit in LIMITS.items()
            }}
        return {"mode": "paper", "markets": {
            market: {"status": "RUNNING", "data_status": "FRESH", "data_at": time(),
                     "account": {"cash": 9000}, "max_positions": limit, "limit_verified": True}
            for market, limit in LIMITS.items()
        }}


@unittest.skipUnless(os.environ.get("V7_BROWSER"), "Set V7_BROWSER=1 for Chromium PWA verification")
class MobileTests(unittest.TestCase):
    def test_mobile_pwa_kaiser_timeout_and_recovery(self):
        from playwright.sync_api import expect, sync_playwright

        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        root = Path(folder.name)
        config = Settings(ROOT / "settings.toml")
        ledger = Paper(root / "paper.sqlite3", config.risks)
        auth = PanelAuth(root / "password")
        payload = MobileFixture()
        intervals = {"etre": 60, "bealod": 30}
        server = TerminalServer(("127.0.0.1", 0), handler(ledger, intervals, News(), auth, v7=payload))
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        with sync_playwright() as playwright:
            chromium = playwright.chromium.launch(executable_path=shutil.which("chromium"),
                                                   args=["--no-sandbox"])
            try:
                device = playwright.devices["Pixel 7"]
                context = chromium.new_context(**device, http_credentials={
                    "username": "operator", "password": (root / "password").read_text().strip(),
                })
                page = context.new_page()
                errors = []
                page.on("pageerror", lambda error: errors.append(str(error)))
                page.clock.install()
                page.goto(f"http://127.0.0.1:{server.server_port}/legacy")
                expect(page.get_by_role("heading", name="Merkezi portföy")).to_be_visible()
                menu = page.locator(".workspace-tabs a[data-page='kaiser']")
                expect(menu).to_be_visible()
                expect(page.locator(".v7-grid article").filter(has_text="KAISER")).to_contain_text("FRESH")
                active = page.evaluate("navigator.serviceWorker.ready.then(reg => reg.active.state)")
                self.assertEqual(active, "activated")
                manifest = page.evaluate("fetch('/manifest.webmanifest').then(response => response.json())")
                self.assertEqual(manifest["display"], "standalone")
                for icon in manifest["icons"]:
                    self.assertEqual(context.request.get(f"http://127.0.0.1:{server.server_port}" + icon["src"]).status, 200)
                self.assertTrue(page.evaluate("document.documentElement.scrollWidth <= innerWidth"))

                payload.failed = True
                page.clock.fast_forward(11_000)
                expect(menu).to_be_visible()
                expect(page.locator(".v7-grid article").filter(has_text="KAISER")).to_contain_text("STALE")
                menu.click()
                expect(page.get_by_role("heading", name="Solana Meme Coin", exact=True)).to_be_visible()
                expect(page.get_by_text("STALE ·", exact=False)).to_be_visible()

                payload.failed = False
                page.clock.fast_forward(11_000)
                expect(page.get_by_text("FRESH ·", exact=False)).to_be_visible()
                if capture := os.environ.get("V7_CAPTURE"):
                    page.locator(".workspace-tabs a[data-page='portfoy']").click()
                    page.screenshot(path=capture, full_page=True)
                self.assertEqual(errors, [])
            finally:
                chromium.close()


if __name__ == "__main__":
    unittest.main()
