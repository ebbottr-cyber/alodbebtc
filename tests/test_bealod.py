import sqlite3
import tempfile
import unittest
from contextlib import closing
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path
from time import time
from unittest.mock import patch

from alodbebtc.bealod import BEALOD, DEX, TOKEN_PROGRAMS
from alodbebtc.config import ROOT, Settings
from alodbebtc.markets import D, Quote, Signal
from alodbebtc.paper import DB_VERSION, Paper

MINT = "A" * 38 + "pump"
PAIR = "B" * 44
COUNTER = "C" * 44


class BEALODMarketTests(unittest.TestCase):
    def setUp(self):
        self.settings = Settings(ROOT / "settings.toml")
        self.adapter = BEALOD(self.settings)
        self.now = int(time())
        self.pool = {
            "chainId": "solana", "baseToken": {"address": MINT, "symbol": "MEME"},
            "quoteToken": {"address": COUNTER}, "pairAddress": PAIR, "priceUsd": "0.01",
            "liquidity": {"usd": "75000"}, "volume": {"m5": 6000, "h1": 30000},
            "priceChange": {"m5": "3", "h1": "8"}, "pairCreatedAt": (self.now - 2700) * 1000, "txns": {"m5": {"buys": 90, "sells": 30}},
        }
        self.mint_info = {
            "isInitialized": True, "mintAuthority": None, "freezeAuthority": None, "supply": "1000",
        }
        self.program = next(owner for owner in TOKEN_PROGRAMS if owner.startswith("Tokenkeg"))
        self.holders = [{"address": "D" * 44, "amount": "100"}, {"address": "E" * 44, "amount": "90"}]
        self.trade = {
            "from_token_address": MINT, "to_token_address": COUNTER, "kind": "sell",
            "price_from_in_usd": "0.0102", "volume_in_usd": "18", "block_number": 100,
            "block_timestamp": datetime.fromtimestamp(self.now - 5, UTC).isoformat(),
            "is_anomalous": False,
        }

    def poll(self, positions=None):
        def service(url, *, payload=None, timeout=None):
            if url.endswith("/token-boosts/latest/v1"):
                return [{"chainId": "solana", "tokenAddress": MINT}]
            if url == DEX + "/tokens/v1/solana/" + MINT:
                return [{**self.pool, "pairAddress": "F" * 44, "liquidity": {"usd": 50}}, self.pool]
            if url.endswith(f"/{PAIR}/trades"):
                return {"data": [{"attributes": self.trade}]}
            if payload and payload["method"] == "getAccountInfo":
                value = {"owner": self.program,
                         "data": {"parsed": {"type": "mint", "info": self.mint_info}}}
            elif payload and payload["method"] == "getTokenLargestAccounts":
                value = self.holders
            else:
                raise AssertionError(f"Unexpected market request: {url}")
            return {"id": 1, "result": {"context": {"slot": 100}, "value": value}}

        with patch("alodbebtc.bealod.public_data", side_effect=service):
            return self.adapter.poll(positions or {})

    def test_verified_price_uses_timestamped_trade(self):
        quotes, signals, rows = self.poll()
        self.assertEqual(quotes[0].pair, PAIR)
        self.assertEqual(quotes[0].mid, D("0.0102"))
        self.assertEqual(quotes[0].source_at, self.now - 5)
        self.assertEqual(quotes[0].entry_verified_until, self.now + 115)
        self.assertEqual(signals[MINT].side, "long")
        self.assertEqual(rows[0]["dex_price"], D(".01"))

    def test_discovery_can_seed_a_candidate_without_dex_boosts(self):
        self.adapter.pump_candidates = lambda: {MINT: {"kind": "create", "creator": COUNTER}}
        with patch("alodbebtc.bealod.public_data", side_effect=[
            OSError("discovery feed unavailable"), [self.pool], {"data": []}
        ]):
            quotes, signals, rows = self.adapter.poll({})
        self.assertFalse(quotes or signals)
        self.assertEqual(rows[0]["discovery"]["kind"], "create")
        self.assertEqual(rows[0]["asset"], MINT)

    def test_counterfactual_candidate_never_trades_when_discovery_is_down(self):
        self.adapter.counterfactual_targets = lambda: {MINT: PAIR}
        with patch("alodbebtc.bealod.public_data", side_effect=[
            OSError("discovery unavailable"), [self.pool], {"data": [{"attributes": self.trade}]}
        ]):
            quotes, signals, rows = self.adapter.poll({})
        self.assertEqual(quotes[0].pair, PAIR)
        self.assertFalse(signals)
        self.assertTrue(rows[0]["research_only"])

    def test_bad_price_retains_reason_without_tradable_quote(self):
        for change, reason in (
            ({"price_from_in_usd": "0.02"}, "Fiyat kaynakları uyuşmuyor"),
            ({"block_timestamp": "2025-01-01T00:00:00+00:00"}, "Son 120 sn içinde uygun havuz işlemi yok"),
            ({"is_anomalous": True}, "Son işlem anomali işaretli"),
            ({"to_token_address": "G" * 44}, "Son 120 sn içinde uygun havuz işlemi yok"),
        ):
            with self.subTest(reason=reason):
                original = self.trade
                self.trade = {**original, **change}
                quotes, signals, rows = self.poll()
                self.trade = original
                self.assertFalse(quotes or signals)
                self.assertIsNone(rows[0]["price"])
                self.assertEqual(rows[0]["data_status"], reason)

    def test_mint_authority_concentration_and_unknown_risk_block_entry(self):
        self.mint_info["freezeAuthority"] = "A" * 44
        quotes, signals, rows = self.poll()
        self.assertFalse(signals or quotes[0].entry_verified_until)
        self.assertIn("dondurma", rows[0]["risk_status"])
        self.mint_info["freezeAuthority"] = None
        self.holders[0]["amount"] = "800"
        _, signals, rows = self.poll()
        self.assertFalse(signals)
        self.assertIn("yoğunlaşma", rows[0]["risk_status"])
        self.holders = []
        _, signals, rows = self.poll()
        self.assertFalse(signals)
        self.assertEqual(rows[0]["risk_status"], "Token hesapları doğrulanamadı")

    def test_token_2022_allows_metadata_and_blocks_transfer_extensions(self):
        self.program = next(owner for owner in TOKEN_PROGRAMS if owner.startswith("Tokenz"))
        self.mint_info["extensions"] = [{"extension": "metadataPointer"}]
        _, signals, _ = self.poll()
        self.assertIn(MINT, signals)
        self.mint_info["extensions"].append({"extension": "transferHook"})
        _, signals, watch = self.poll()
        self.assertFalse(signals)
        self.assertIn("uzantısı", watch[0]["risk_status"])

    def test_missing_metrics_leave_verified_exit_price(self):
        self.pool.pop("txns")
        quotes, signals, rows = self.poll()
        self.assertFalse(signals)
        self.assertIsNone(quotes[0].buy_ratio)
        self.assertEqual(rows[0]["strategy"]["reason"], "5 dk veya 1 saat verisi eksik")
        quotes, signals, _ = self.poll({MINT: PAIR})
        self.assertEqual(quotes[0].mid, D("0.0102"))
        self.assertFalse(signals)

    def test_buy_only_pool_has_no_entry(self):
        self.trade.update(from_token_address=COUNTER, to_token_address=MINT, kind="buy",
                          price_to_in_usd="0.01")
        quotes, signals, rows = self.poll()
        self.assertFalse(signals)
        self.assertFalse(quotes[0].entry_verified_until)
        self.assertEqual(rows[0]["risk_status"], "Yakın zamanda satış doğrulanamadı")


class BEALODLedgerTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.settings = Settings(ROOT / "settings.toml")
        self.path = Path(folder.name) / "ledger.sqlite3"
        self.ledger = Paper(self.path, self.settings.risks)
        self.now = int(time())
        self.quote = Quote(MINT, "MEME", PAIR, D(1), D(1), self.now, D(100000),
                           source_at=self.now, entry_verified_until=self.now + 120)
        self.signal = {MINT: Signal("long", "test", self.now)}

    def test_ledger_rejects_unverified_stale_and_unapproved_entries(self):
        for offset, blocked in enumerate((
            replace(self.quote, source_at=None),
            replace(self.quote, source_at=self.now - 121),
            replace(self.quote, entry_verified_until=None),
            replace(self.quote, entry_verified_until=self.now - 1),
        )):
            self.ledger.step("bealod", [blocked], self.signal, self.now + offset, 30)
            self.assertFalse(self.ledger.positions("bealod"))
        self.ledger.step("bealod", [self.quote], self.signal, self.now + 4, 30)
        self.assertEqual(self.ledger.positions("bealod"), {MINT: PAIR})

    def test_migration_invalidates_v1_price_and_leaves_position(self):
        self.ledger.step("bealod", [self.quote], self.signal, self.now, 30)
        with closing(sqlite3.connect(self.path)) as db:
            db.execute("DROP TABLE strategy_decisions")
            db.execute("DROP TABLE price_observations")
            db.execute("DROP TABLE ledger_baselines")
            db.execute("DROP TABLE ledger_events")
            db.execute("DROP TABLE pump_events")
            db.execute("DROP TABLE counterfactuals")
            db.execute("PRAGMA user_version=1")
        Paper(self.path, self.settings.risks)
        with closing(sqlite3.connect(self.path)) as db:
            self.assertEqual(db.execute("PRAGMA user_version").fetchone(), (DB_VERSION,))
            self.assertEqual(db.execute("SELECT asset, mark, marked FROM positions").fetchone(),
                             (MINT, None, None))

    def test_last_mark_is_hidden_after_liquidity_or_price_failure(self):
        self.ledger.step("bealod", [self.quote], self.signal, self.now, 30)
        illiquid = replace(self.quote, liquidity=D(10), bid=D(".5"), ask=D(".5"))
        self.ledger.step("bealod", [illiquid], {}, self.now + 1, 30)
        data = self.ledger.dashboard({"bealod": 30, "etre": 60})["bealod"]
        self.assertIsNone(data["positions"][0]["mark"])
        self.assertIsNone(data["equity"])
        self.assertEqual(len(data["fills"]), 1)
