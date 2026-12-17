import base64
import sqlite3
import struct
import tempfile
import unittest
from contextlib import closing
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path
from time import time
from unittest.mock import patch

from alodbebtc.bealod import BEALOD, DEX, TOKEN_PROGRAMS, DataIssue, Feed, Trade, trade_activity
from alodbebtc.config import ROOT, Settings
from alodbebtc.markets import D, PoolTransition, Quote, Signal
from alodbebtc.paper import DB_VERSION, Paper
from alodbebtc.pump_curve import DISCRIMINATOR, PROGRAM, PROGRAM_BYTES, program_address, public_key
from alodbebtc.pump_swap import AMM, POOL_DISCRIMINATOR, PumpSwap, address, canonical_pool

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
        self.shared_owner = None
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
            elif payload and payload["method"] == "getMultipleAccounts":
                value = [{"owner": self.program, "data": {"parsed": {"type": "account", "info": {
                    "owner": self.shared_owner or account["address"], "mint": MINT, "state": "initialized",
                    "tokenAmount": {"amount": account["amount"]},
                }}}} for account in self.holders]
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

    def test_gecko_quota_suppresses_requests_until_the_window_recovers(self):
        feed = Feed("Gecko", requests_per_minute=2)
        with patch("alodbebtc.bealod.time", return_value=100) as clock, patch(
                "alodbebtc.bealod.public_data", return_value={"data": []}) as source:
            feed.read("https://example.invalid")
            feed.read("https://example.invalid")
            self.assertEqual(feed.available(), 0)
            with self.assertRaises(DataIssue):
                feed.read("https://example.invalid")
            self.assertEqual(source.call_count, 2)
            clock.return_value = 161
            self.assertEqual(feed.available(), 2)
            feed.read("https://example.invalid")
            self.assertEqual(source.call_count, 3)

    def test_accounts_with_same_holder_are_combined(self):
        self.holders[0]["amount"] = "150"
        self.shared_owner = "F" * 44
        _, signals, rows = self.poll()
        self.assertFalse(signals)
        self.assertIn("Aynı sahipte yüksek", rows[0]["risk_status"])

    def test_public_trade_activity_uses_unique_valid_transactions(self):
        moment = self.now
        quote = Quote(MINT, "MEME", PAIR, D(1), D(1), moment, D(50000))
        first = Trade(moment - 8, 100, D(1), False, False, D(1500), "B" * 44, "D" * 88)
        duplicate = replace(first, amount_usd=D(1400))
        second = replace(first, wallet="C" * 44, signature="E" * 88, amount_usd=D(100))
        anomaly = replace(first, wallet="F" * 44, signature="G" * 88, anomalous=True)
        row = trade_activity([first, duplicate, second, anomaly], quote, moment - 60, moment)
        self.assertEqual(row["samples"], 2)
        self.assertEqual(row["large_buys"], 1)
        self.assertEqual(row["largest_same_slot_buyers"], 2)
        self.assertEqual(row["early_buyers"], 2)
        self.assertEqual(row["largest_trades"][0]["signature"], first.signature)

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
            db.execute("DROP TABLE position_pool_transitions")
            db.execute("PRAGMA user_version=1")
        Paper(self.path, self.settings.risks)
        with closing(sqlite3.connect(self.path)) as db:
            self.assertEqual(db.execute("PRAGMA user_version").fetchone(), (DB_VERSION,))
            self.assertEqual(db.execute("SELECT asset, mark, marked FROM positions").fetchone(),
                             (MINT, None, None))

    def test_migration_rpc_requires_complete_curve_matching_pool_and_recent_vaults(self):
        mint = "BXXwJP4bUsewHbPXjXVN39vimuGZJYXTbLXi5f9Dpump"
        counter = "So11111111111111111111111111111111111111112"
        base = public_key(mint)
        old = address(program_address(PROGRAM_BYTES, b"bonding-curve", base))
        new = address(canonical_pool(mint, counter))
        owner = program_address(PROGRAM_BYTES, b"pool-authority", base)
        pool = (POOL_DISCRIMINATOR + b"\xff" + bytes(2) + owner + base + public_key(counter)
                + bytes(32) + bytes([5]) * 32 + bytes([6]) * 32)

        def account(program, raw):
            return {"owner": program, "executable": False, "data": [base64.b64encode(raw).decode(), "base64"]}

        def vault(token):
            return {"owner": next(iter(TOKEN_PROGRAMS)), "data": {"parsed": {"type": "account", "info": {
                "mint": token, "owner": new, "state": "initialized",
                "tokenAmount": {"amount": "100000000000", "decimals": 6},
            }}}}

        def response(slot, values):
            return {"id": 1, "result": {"context": {"slot": slot}, "value": values}}

        curve = lambda complete: account(PROGRAM, DISCRIMINATOR + struct.pack("<5QB", 100, 200, 0, 140, 150, complete))
        quote = replace(self.quote, asset=mint, pair=new)
        pool_account = account(AMM, pool)
        call = iter([response(120, [curve(1), pool_account]), response(121, [vault(mint), vault(counter)])])
        proof = PumpSwap(lambda _: next(call)).verify(quote, counter, old, 119)
        self.assertEqual((proof.slot, proof.max_exit_qty), (121, D(500)))
        incomplete = PumpSwap(lambda _: response(120, [curve(0), pool_account]))
        self.assertIsNone(incomplete.verify(quote, counter, old, 119))
        stale = iter([response(120, [curve(1), pool_account]), response(119, [vault(mint), vault(counter)])])
        self.assertIsNone(PumpSwap(lambda _: next(stale)).verify(quote, counter, old, 119))

    def test_ledger_reports_rejected_position_size_without_opening(self):
        size_limited = replace(self.quote, liquidity=D(10000))
        self.ledger.step("bealod", [size_limited], self.signal, self.now, 30, watch=[
            {"asset": MINT, "signal": "long", "source_at": self.now},
        ])
        row = self.ledger.dashboard({"bealod": 30, "etre": 60})["bealod"]["market"]["watch"][0]
        self.assertEqual(row["paper_status"], "Paper işlem büyüklüğü likidite sınırını aşıyor")
        self.assertFalse(self.ledger.positions("bealod"))

    def test_canonical_migration_preserves_position_and_reconciles(self):
        mint = "BXXwJP4bUsewHbPXjXVN39vimuGZJYXTbLXi5f9Dpump"
        counter = "So11111111111111111111111111111111111111112"
        old = address(program_address(PROGRAM_BYTES, b"bonding-curve", public_key(mint)))
        new = address(canonical_pool(mint, counter))
        self.assertEqual(new, "5NzzrrGN1pko7RDaNL1oHhmskmgFnyKFvG95UDnWf7Kj")
        first = replace(self.quote, asset=mint, pair=old)
        self.ledger.step("bealod", [first], {mint: Signal("long", "test", self.now)}, self.now, 30)
        nxt = replace(first, pair=new, entry_verified_until=None)
        self.ledger.step("bealod", [nxt], {}, self.now + 1, 30)
        self.assertEqual(self.ledger.positions("bealod"), {mint: old})
        evidence = PoolTransition(old, counter, 101, D(1), self.now + 120)
        self.ledger.step("bealod", [replace(nxt, transition=evidence)], {}, self.now + 2, 30)
        self.assertEqual(self.ledger.positions("bealod"), {mint: old})
        evidence = replace(evidence, max_exit_qty=D(300))
        self.ledger.step("bealod", [replace(nxt, transition=evidence)], {}, self.now + 3, 30)
        self.assertEqual(self.ledger.positions("bealod"), {mint: new})
        self.assertEqual(self.ledger.reconcile()["bealod"]["status"], "PASS")
        self.assertEqual(self.ledger.reconcile()["bealod"]["checked_fills"], 1)
        with closing(self.ledger.connect()) as db:
            self.assertEqual(db.execute("SELECT old_pair,new_pair,verified_slot FROM position_pool_transitions").fetchone()[:],
                             (old, new, 101))

    def test_last_mark_is_hidden_after_liquidity_or_price_failure(self):
        self.ledger.step("bealod", [self.quote], self.signal, self.now, 30)
        illiquid = replace(self.quote, liquidity=D(10), bid=D(".5"), ask=D(".5"))
        self.ledger.step("bealod", [illiquid], {}, self.now + 1, 30)
        data = self.ledger.dashboard({"bealod": 30, "etre": 60})["bealod"]
        self.assertIsNone(data["positions"][0]["mark"])
        self.assertIsNone(data["equity"])
        self.assertEqual(len(data["fills"]), 1)
