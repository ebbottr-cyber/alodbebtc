import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from alodbebtc.config import ROOT, Settings
from alodbebtc.paper import Paper
from alodbebtc.v7 import LIMITS, MarketSource, V7, freqai_trades, load_json
from alodbebtc.v7_memory import windows_job
from alodbebtc.v7_research import BUDGET, freqai_idle, rows_from_csv, walk_forward
from scripts.v7_deploy import backup, digest, verify_tree


class MarketTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.root = Path(self.folder.name)
        self.now = 1_760_000_000
        self.running = True

    def write(self, name, payload):
        destination = self.root / name
        destination.write_text(json.dumps(payload), encoding="utf-8")
        return destination

    def source(self, market):
        paper = {"mode": "paper", "live_orders": False, "observed_at": self.now, "market": market}
        return {
            "heartbeat": self.write(market + "-heartbeat.json", {
                **paper, "state": "RUNNING", "process": {"pid": 10, "created_at": 20},
            }),
            "snapshot": self.write(market + "-snapshot.json", {
                **paper, "max_positions": LIMITS[market], "account": {"cash": 9000},
                "signals": [{"asset": "ABC", "signal": "LONG", "observed_at": self.now, "expires_at": self.now + 60}],
            }),
        }

    def read(self, market, source):
        return MarketSource(market, source, lambda _: (self.running, 123_456), lambda: self.now)

    def test_kaiser_timeout_keeps_last_good_and_recovers(self):
        source = self.source("kaiser")
        market = self.read("kaiser", source)
        self.assertEqual(market.snapshot()["data_status"], "FRESH")
        self.now += 11
        def timed_out(path, *args):
            if path == source["snapshot"]:
                raise TimeoutError()
            return load_json(path, *args)

        with patch("alodbebtc.v7.load_json", side_effect=timed_out):
            result = market.snapshot()
        self.assertEqual(result["status"], "RUNNING")
        self.assertEqual(result["data_status"], "STALE")
        self.assertEqual(result["age_seconds"], 11)
        self.assertEqual(result["account"]["cash"], 9000)
        self.assertEqual(result["signals"], [])
        self.now += 11
        self.source("kaiser")
        self.assertEqual(market.snapshot()["data_status"], "FRESH")
        self.now += 11
        self.running = False
        self.assertEqual(market.snapshot()["status"], "OFFLINE")

    def test_cached_heartbeat_expires_before_next_source_read(self):
        source = self.source("kaiser")
        self.now += 89
        report = json.loads(source["snapshot"].read_text())
        report["observed_at"] = self.now
        report["signals"][0].update(observed_at=self.now, expires_at=self.now + 60)
        source["snapshot"].write_text(json.dumps(report))
        market = self.read("kaiser", source)
        self.assertEqual(len(market.snapshot()["signals"]), 1)
        self.now += 2
        result = market.snapshot()
        self.assertEqual(result["status"], "STALE")
        self.assertEqual(result["age_seconds"], 2)
        self.assertFalse(result["limit_verified"])
        self.assertEqual(result["signals"], [])

    def test_explicit_waiting_and_ram_hold_suppress_signals(self):
        source = self.source("freqai")
        heartbeat = json.loads(source["heartbeat"].read_text())
        for state in ("WAITING", "RAM HOLD"):
            with self.subTest(state=state):
                source["heartbeat"].write_text(json.dumps({**heartbeat, "state": state}))
                result = self.read("freqai", source).snapshot()
                self.assertEqual(result["status"], state)
                self.assertEqual(result["data_status"], "STALE")
                self.assertEqual(result["signals"], [])

    def test_kaiser_local_api_timeout_and_recovery(self):
        source = self.source("kaiser")
        raw = json.loads(source.pop("snapshot").read_text())
        source["snapshot_url"] = "http://127.0.0.1:38600/export"
        market = self.read("kaiser", source)
        with patch("alodbebtc.v7.HTTPConnection") as connection:
            client = connection.return_value
            client.getresponse.return_value.__enter__.return_value.status = 200
            client.getresponse.return_value.__enter__.return_value.read.return_value = json.dumps(raw).encode()
            self.assertEqual(market.snapshot()["data_status"], "FRESH")
            self.now += 11
            client.getresponse.side_effect = TimeoutError()
            self.assertEqual(market.snapshot()["data_status"], "STALE")
            self.now += 11
            client.getresponse.side_effect = None
            self.assertEqual(market.snapshot()["data_status"], "FRESH")
            self.assertTrue(client.close.called)

    def test_kaiser_rejects_live_report_and_discards_cache(self):
        source = self.source("kaiser")
        market = self.read("kaiser", source)
        self.assertEqual(market.snapshot()["status"], "RUNNING")
        self.now += 11
        report = json.loads(source["snapshot"].read_text())
        report["live_orders"] = True
        source["snapshot"].write_text(json.dumps(report))
        self.assertEqual(market.snapshot()["reason"], "PAPER_MODE_UNVERIFIED")
        self.assertNotIn("account", market.snapshot())

    def test_limits_are_verified_from_runtime_and_no_double_count(self):
        for name in ("bist", "nasdaq"):
            source = self.source(name)
            market = self.read(name, source)
            self.assertEqual(market.snapshot()["max_positions"], 10)
            self.assertTrue(market.snapshot()["limit_verified"])
            self.now += 11
            report = json.loads(source["snapshot"].read_text())
            report["max_positions"] = 3
            source["snapshot"].write_text(json.dumps(report))
            self.assertEqual(market.snapshot()["max_positions"], 3)
            self.assertFalse(market.snapshot()["limit_verified"])
        self.assertEqual(set(V7({}).dashboard()["markets"]), set(LIMITS))

    def test_freqai_process_heartbeat_model_files_and_log(self):
        source = self.source("freqai")
        pairs = ["BTC/USDT:USDT"] + [f"TEST{i}/USDT:USDT" for i in range(99)]
        source["freqai_config"] = self.write("freqtrade.json", {
            "dry_run": True, "dry_run_wallet": 10000, "max_open_trades": 20, "stake_amount": 100,
            "timeframe": "15m", "trading_mode": "futures", "stake_currency": "USDT",
            "exchange": {"name": "binance", "pair_whitelist": pairs},
            "freqai": {"train_period_days": 90, "live_retrain_hours": 24},
            "freqaimodel": "LightGBMRegressor",
        })
        source["model_dir"] = self.root
        source["log"] = self.write("freq.log", {})
        os.utime(source["log"], (self.now, self.now))
        stamp = self.now - 20
        folder = self.root / f"sub-train-BTC_{stamp}"
        folder.mkdir()
        (folder / "cb_btc_model.joblib").write_bytes(b"artifact")
        (folder / "cb_btc_metadata.json").write_text("{}")
        self.write("pair_dictionary.json", {
            pairs[0]: {"model_filename": "cb_btc", "trained_timestamp": stamp},
            pairs[1]: {"model_filename": "missing", "trained_timestamp": stamp},
            "OLD/USDT:USDT": {"model_filename": "cb_btc", "trained_timestamp": stamp},
        })
        market = self.read("freqai", source)
        self.assertEqual(market.snapshot()["status"], "RUNNING")
        self.assertEqual(market.snapshot()["rss_bytes"], 123_456)
        self.now += 11
        heartbeat = json.loads(source["heartbeat"].read_text())
        heartbeat.update(state="TRAINING", active_pair=pairs[1], training_cycle_started=stamp - 1)
        source["heartbeat"].write_text(json.dumps(heartbeat))
        result = market.snapshot()
        self.assertEqual(result["status"], "TRAINING")
        self.assertEqual(result["training"]["trained_pairs"], 1)
        self.assertEqual(result["training"]["cycle_pct"], 1)
        self.assertEqual(result["training"]["active_pair"], pairs[1])
        self.now += 91
        result = market.snapshot()
        self.assertEqual(result["status"], "STALE")
        self.assertEqual(result["signals"], [])
        self.assertIsNone(result["training"]["active_pair"])
        self.now += 11
        self.running = False
        self.assertEqual(market.snapshot()["status"], "STOPPED")

    def test_freqai_db_reads_existing_open_and_closed_trades(self):
        path = self.root / "trades.sqlite3"
        with closing(sqlite3.connect(path)) as db, db:
            db.execute("""CREATE TABLE trades (id INTEGER PRIMARY KEY, pair, is_short, open_rate,
                        stake_amount, open_date, is_open, close_rate, close_profit_abs, close_date)""")
            db.execute("INSERT INTO trades VALUES (1, 'BTC', 1, 100, 100, '2025-01-01', 1, NULL, NULL, NULL)")
            db.execute("INSERT INTO trades VALUES (2, 'ETH', 0, 100, 100, '2025-01-01', 0, 99, -1, '2025-01-02')")
        before = path.read_bytes()
        positions, fills = freqai_trades(path)
        self.assertEqual(positions[0]["side"], "SHORT")
        self.assertEqual(fills[0]["pnl"], -1)
        self.assertEqual(path.read_bytes(), before)

    def test_sqlite_backup_and_monitor_leave_open_position_and_balance(self):
        path = self.root / "paper.sqlite3"
        risks = Settings(ROOT / "settings.toml").risks
        ledger = Paper(path, risks)
        with ledger.write() as db:
            db.execute("UPDATE accounts SET cash='4321' WHERE engine='etre'")
            db.execute("""INSERT INTO positions
                VALUES('etre', 'BTC', 'BTC', 'BTC', 'long', '100', '1', '100', '1', '90',
                NULL, NULL, 100, 100, '100', 101, '0')""")
        monitor = Paper(path, risks, read_only=True)
        self.assertEqual(monitor.transition_positions()["etre"]["open_positions"], 1)
        with self.assertRaises(sqlite3.OperationalError):
            with monitor.write() as db:
                db.execute("DELETE FROM positions")
        destination = self.root / "backup.sqlite3"
        backup(path, destination)
        with closing(sqlite3.connect(destination)) as db:
            self.assertEqual(db.execute("PRAGMA integrity_check").fetchone()[0], "ok")
            self.assertEqual(db.execute("SELECT cash FROM accounts WHERE engine='etre'").fetchone()[0], "4321")
            self.assertEqual(db.execute("SELECT COUNT(*) FROM positions").fetchone()[0], 1)

    def test_deploy_rejects_local_patches(self):
        target = self.root / "active"
        (target / "alodbebtc").mkdir(parents=True)
        app = target / "alodbebtc/app.py"
        app.write_bytes(b"paper = True\r\n")
        reference = self.write("manifest.json", {"base": {"alodbebtc/app.py": digest(b"paper = True\n", app)}})
        verify_tree(target, reference, "base")
        app.write_bytes(b"paper = False\n")
        with self.assertRaises(ValueError):
            verify_tree(target, reference, "base")

    def test_training_guard_requires_safe_freqai_state(self):
        source = self.source("freqai")
        with patch("alodbebtc.v7_research.read_process", return_value=(True, BUDGET)):
            self.assertFalse(freqai_idle(source["heartbeat"]))
        heartbeat = json.loads(source["heartbeat"].read_text())
        heartbeat["state"] = "STOPPED"
        source["heartbeat"].write_text(json.dumps(heartbeat))
        with (patch("alodbebtc.v7_research.read_process", return_value=(False, None)),
              patch("alodbebtc.v7_research.time", return_value=self.now)):
            self.assertTrue(freqai_idle(source["heartbeat"]))
        with (patch("alodbebtc.v7_research.read_process", return_value=(False, None)),
              patch("alodbebtc.v7_research.time", return_value=self.now + 60)):
            self.assertFalse(freqai_idle(source["heartbeat"]))

    @unittest.skipUnless(os.name == "nt", "Windows Job Object test")
    def test_windows_job_limits_worker_commit(self):
        code = ("import sys\n"
                "sys.stdin.readline()\n"
                "try:\n"
                "    data = bytearray(128 * 1024 ** 2)\n"
                "except MemoryError:\n"
                "    print('blocked')\n"
                "else:\n"
                "    print('unbounded')\n")
        with subprocess.Popen([sys.executable, "-c", code], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                              text=True) as worker:
            try:
                with windows_job(worker.pid, 64 * 1024 ** 2):
                    output, _ = worker.communicate("start\n", timeout=10)
                self.assertEqual(output.strip(), "blocked")
            finally:
                if worker.poll() is None:
                    worker.kill()

    def test_session_folds_purge_forward_labels(self):
        try:
            import numpy as np
        except ImportError:
            self.skipTest("Research environment is not installed")
        ts = np.arange(600)
        for train, test in walk_forward(ts, ts + 12):
            self.assertLess(max(ts[train] + 12), min(ts[test]))

    def test_future_data_rejected(self):
        path = self.root / "future.csv"
        path.write_text("market,asset,observed_at,feature_at,label_at,gross_return,cost,momentum,volatility,trend,volume_change\n"
                        "freqai,BTC,100,101,200,0.01,0.001,0.1,0.1,0.1,0.1\n")
        with self.assertRaisesRegex(ValueError, "INVALID_OR_DUPLICATE_DATA"):
            rows_from_csv(path, "freqai", .001)


if __name__ == "__main__":
    unittest.main()
