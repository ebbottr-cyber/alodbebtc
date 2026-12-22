import base64
import hashlib
import io
import json
import math
import os
import shutil
import sqlite3
import tempfile
import unittest
from contextlib import closing
from datetime import date
from pathlib import Path
from threading import Thread
from time import time
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from zipfile import ZipFile

from alodbebtc.__main__ import TerminalServer, handler
from alodbebtc.navy import Navy
from alodbebtc.panel_auth import PanelAuth
from alodbebtc.quant import MARKETS, SECTIONS, Quant
from alodbebtc.quant_analytics import clean_bars, indicators, pair_correlation, simulate, walk_forward
from alodbebtc.quant_data import archive, bars_from_store, connect, ingest
from alodbebtc.quant_features import STEP, examples
from alodbebtc.quant_providers import PublicExchange, read_whales
from alodbebtc.v7 import MarketSource, V7

NOW = int(time()) // 60 * 60


def sample(count=240):
    result = []
    for index in range(count):
        price = 100 + index / 22 + math.sin(index/7) * 1.5
        result.append((NOW - (count + 1 - index) * 60,price,price+1,price-1,price+.1,20))
    return result


class AnalyticsTests(unittest.TestCase):
    def test_closed_candle_filter_and_disagreeing_duplicates(self):
        rows = sample(3)
        changed = (rows[0][0],100,120,90,110,21)
        self.assertEqual(clean_bars([*rows,changed,(NOW,1,2,1,2,1)],NOW,60),rows[1:])

    def test_sparse_data_never_invents_indicator_or_correlation(self):
        rows = sample(2)
        self.assertIsNone(indicators(rows)["ema_26"])
        self.assertEqual(pair_correlation(rows,rows,60),(None,1))
        self.assertIsNone(walk_forward(rows,60,.0005,.0003))

    def test_academy_features_precede_strictly_mature_future_labels(self):
        rows = [(NOW-(60-index)*STEP,*item[1:]) for index,item in enumerate(sample(60))]
        records = list(examples(rows,"BTCUSDT",4,.0016))
        self.assertTrue(records)
        for row in records:
            self.assertEqual(row[2],row[3])
            self.assertEqual(row[4]-row[3],4*STEP)
            self.assertLessEqual(row[4],NOW)
        self.assertFalse(list(examples(rows[::2],"BTCUSDT",4,.0016)))

    def test_regimes_and_drawdowns(self):
        rows = sample()
        evidence = indicators(rows)
        self.assertTrue(0 <= evidence["rsi_14"] <= 100)
        self.assertGreater(evidence["atr_14"],0)
        self.assertAlmostEqual(pair_correlation(rows,rows,60)[0],1)

    def test_walk_forward_uses_prior_candle_and_positive_costs(self):
        rows = sample()
        result = walk_forward(rows,60,.0005,.0004)
        self.assertTrue(result["folds"])
        for fold in result["folds"]:
            self.assertGreaterEqual(fold["test_start"]-fold["train_end"],120)
            self.assertTrue(all(mark["time"] >= fold["test_start"] for mark in fold["markers"]))
        fast, slow, start, stop = (8,21,32,120)
        initial = simulate(rows,start,stop,(fast,slow),0)["curve"]
        priced = simulate(rows,start,stop,(fast,slow),.001)["curve"]
        self.assertLess(priced[-1],initial[-1])
        replacement = (rows[stop][0],1000,1001,999,1000,20)
        observed = simulate(rows[:stop] + [replacement] + rows[stop+1:],start,stop,(fast,slow),.001)["curve"]
        self.assertEqual(priced,observed)


class SourceTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)

    def test_archive_checksum_and_member_shape(self):
        day = date(2024,1,3)
        stamp = 1704240000000
        name = f"BTCUSDT-1m-{day}"
        buffer = io.BytesIO()
        with ZipFile(buffer,"w") as zipped:
            zipped.writestr(f"{name}.csv",f"{stamp},10,14,9,11,100,{stamp+59999}\n")
        data = buffer.getvalue()
        def download(url, limit):
            return (hashlib.sha256(data).hexdigest() + f"  {name}.zip").encode() if url.endswith(".CHECKSUM") else data
        self.assertEqual(list(archive("BTCUSDT",day,"klines",download)),[(stamp//1000,10,14,9,11,100)])
        with self.assertRaises(ValueError):
            list(archive("BTCUSDT",day,"klines", lambda url,limit: b"mismatch" if url.endswith(".CHECKSUM") else data))

    @patch("alodbebtc.quant_data.ram_allowed",return_value=True)
    def test_import_idempotence_and_read_only_snapshot(self,_):
        path = self.root / "quant.sqlite3"
        day = date(2024,1,3)
        rows = sample(12)
        self.assertEqual(ingest(path,"BTCUSDT",day,"klines",lambda *args: rows),12)
        self.assertEqual(ingest(path,"BTCUSDT",day,"klines",lambda *args: rows),0)
        stamp, _, _, _, _, _ = rows[0]
        with self.assertRaises(sqlite3.IntegrityError):
            ingest(path,"BTCUSDT",day,"klines",lambda *args:[(stamp,20,21,19,20,5)])
        self.assertEqual(bars_from_store(path,"BTCUSDT"),rows)
        with closing(connect(path)) as db, self.assertRaises(sqlite3.OperationalError):
            db.execute("DELETE FROM bars")

    @patch("alodbebtc.quant_data.ram_allowed",return_value=False)
    def test_ram_guard_blocks_storage_mutation(self,_):
        path = self.root / "quant.sqlite3"
        with self.assertRaises(RuntimeError):
            ingest(path,"BTCUSDT",date(2024,1,3),"klines")
        self.assertFalse(path.exists())

    def test_foreign_db_is_never_modified(self):
        path = self.root / "paper.sqlite3"
        with closing(sqlite3.connect(path)) as db, db:
            db.execute("CREATE TABLE trades(id INTEGER)")
        with self.assertRaises(ValueError):
            connect(path,read_only=False)
        with closing(sqlite3.connect(path)) as db:
            self.assertEqual(db.execute("SELECT name FROM sqlite_schema").fetchall(),[("trades",)])

    def test_external_market_and_whales_are_evidence_scoped(self):
        path = self.root / "whales.json"
        a,b,c = "A"*32,"B"*32,"C"*32
        event = {"id":"tx-1:0","from":a,"to":b,"quantity":42,"at":NOW-30}
        path.write_text(json.dumps({"kind":"solana_transfers","mode":"paper","live_orders":False,
                                   "observed_at":NOW,"mint":c,"transfers":[event,event]}))
        _, report = read_whales(path,NOW)
        self.assertEqual(report["scope"],"SHADOW")
        self.assertEqual(report["transfer_count"],1)
        self.assertEqual(len(report["nodes"]),2)
        self.assertEqual(len({node["cluster"] for node in report["nodes"]}),1)
        heartbeat, snapshot = self.root/"heartbeat.json", self.root/"snapshot.json"
        evidence = {"market":"xetra","mode":"paper","live_orders":False,"observed_at":NOW}
        heartbeat.write_text(json.dumps({**evidence,"state":"RUNNING","process":{}}))
        snapshot.write_text(json.dumps({**evidence,"currency":"EUR","max_positions":7,"account":{"equity":200}}))
        view = MarketSource("xetra",{"heartbeat":heartbeat,"snapshot":snapshot},
                            process=lambda *_: (True,1024),clock=lambda:NOW).snapshot()
        self.assertEqual(view["data_status"],"FRESH")
        self.assertEqual(view["max_positions"],7)

    def test_ccxt_public_method_allowlist(self):
        calls = []
        class Stub:
            has = {"fetchTicker":True,"fetchFundingRate":True,"fetchOpenInterest":True}
            def fetch_order_book(self,*args):
                calls.append("book")
                return {"bids":[[100,2]],"asks":[[101,3]],"timestamp":NOW*1000}
            def fetch_ticker(self,*args): calls.append("ticker"); return {"last":100.5,"baseVolume":93.5}
            def fetch_funding_rate(self,*args): calls.append("funding"); return {"fundingRate":.0001}
            def fetch_open_interest(self,*args): calls.append("interest"); return {"openInterestAmount":500}
            def create_order(self,*args): raise AssertionError("Order API invoked")
        obj = PublicExchange("binanceusdm","BTC/USDT:USDT")
        obj.client = Stub()
        snapshot = obj._load(None)
        self.assertEqual(calls,["book","ticker","funding","interest"])
        self.assertEqual(snapshot["spread"],1)
        self.assertEqual(snapshot["price"],100.5)


class APIAndBrowserTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        exports = self.root/"bars.json"
        exports.write_text(json.dumps({"kind":"quant_bars","mode":"paper","live_orders":False,"market":"etre",
                                       "asset":"BTCUSDT","currency":"USDT","observed_at":NOW,"interval_seconds":60,
                                       "rows":sample()}))
        self.auth = PanelAuth(self.root/"password")
        v7 = V7({})
        navy = Navy(v7,operations=False)
        quant = Quant(navy,config={"bars":{"etre":str(exports)}})
        self.server = TerminalServer(("127.0.0.1",0),handler(None,{},None,self.auth,v7=v7,navy=navy,quant=quant))
        Thread(target=self.server.serve_forever,daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.base = f"http://127.0.0.1:{self.server.server_port}"
        self.headers = {"Authorization":"Basic "+ self.auth.expected.decode()}

    def test_all_api_routes_require_authentication_and_no_order_paths(self):
        for name in sorted(SECTIONS):
            url = f"{self.base}/api/quant/{name}"
            with self.assertRaises(HTTPError) as denied:
                urlopen(url,timeout=5)
            self.assertEqual(denied.exception.code,401)
            with urlopen(Request(url,headers=self.headers),timeout=5) as response:
                payload = json.load(response)
                self.assertIn("data_status",payload)
                if name == "overview":
                    self.assertEqual(len(payload["data"]["markets"]),len(MARKETS))
                    self.assertIsNone(payload["data"]["portfolio"]["equity"])
                    self.assertFalse(payload["data"]["execution"]["live_orders"])
        for route in ("order","live","manual","withdraw"):
            for method,code in (("GET",404),("POST",405)):
                with self.assertRaises(HTTPError) as error:
                    urlopen(Request(self.base+"/api/quant/"+route,headers=self.headers,method=method),timeout=5)
                self.assertEqual(error.exception.code,code)

    @unittest.skipUnless(os.environ.get("V7_BROWSER"),"Set V7_BROWSER=1 for Chromium")
    def test_chromium_mobile_and_chart_loaded_on_demand(self):
        from playwright.sync_api import expect, sync_playwright

        with sync_playwright() as p:
            browser=p.chromium.launch(executable_path=shutil.which("chromium"),args=["--no-sandbox"])
            try:
                for width in (1440,390):
                    context=browser.new_context(viewport={"width":width,"height":900},has_touch=width==390,
                        http_credentials={"username":"operator","password":(self.root/"password").read_text().strip()})
                    page=context.new_page()
                    errors=[]
                    requests=[]
                    page.on("pageerror", lambda error:errors.append(str(error)))
                    page.on("request", lambda event:requests.append(event.url))
                    page.goto(self.base+"/quant")
                    expect(page.get_by_role("heading",name="Altı Piyasa Motoru")).to_be_visible()
                    self.assertFalse(any("force-graph" in url for url in requests))
                    self.assertFalse(any("lightweight.js" in url for url in requests))
                    page.get_by_role("link",name="Canlı Piyasa").click()
                    expect(page.get_by_role("heading",name="BTCUSDT · 1 dk")).to_be_visible()
                    expect(page.locator("#market-chart canvas, #market-chart svg").first).to_be_visible()
                    self.assertTrue(page.evaluate("document.documentElement.scrollWidth <= innerWidth"))
                    page.get_by_role("link",name="Quant Analyst").click()
                    page.get_by_role("button",name="BEALOD neden işlem açmıyor?").click()
                    expect(page.get_by_text("Doğrulanmış BEALOD kararı yok.")).to_be_visible()
                    self.assertEqual(errors,[])
                    context.close()
            finally:
                browser.close()


if __name__ == "__main__":
    unittest.main()
