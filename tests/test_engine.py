import datetime
import os
import tempfile
import unittest

from paperbot import report
from paperbot.broker.sim import SimBroker
from paperbot.engine import run_cycle
from paperbot.market import parse_cnb
from paperbot.state import State
from tests.helpers import FakeFeed, FakeRunner, analysis, cfg


class Cycle(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp()
        self.c = cfg(watchlist=["GOOD", "PRICEY", "LOW"])
        self.data = {"GOOD": analysis(score=80), "PRICEY": analysis(score=90, ig=0.2), "LOW": analysis(score=40)}
        self.prices = {"GOOD": 97.0, "PRICEY": 97.0, "LOW": 97.0, "SPY": 500.0}

    def run_day(self, day, prices=None, date="2026-11-03", **kw):
        st = State(os.path.join(self.root, "state"))
        b = SimBroker(os.path.join(self.root, "state"), 10000, self.c["costs"])
        r = run_cycle(self.c, self.root, FakeRunner(self.data), FakeFeed(prices or self.prices, date), b, st,
                      today=day, usd_czk=(21.762, "test"), log=lambda *a: None, **kw)
        return r, b, st

    def test_buys_only_qualified_and_reports(self):
        r, b, st = self.run_day(datetime.date(2026, 11, 4))
        self.assertEqual([t["ticker"] for t in r["trades"]], ["GOOD"])
        self.assertEqual(b.positions()["GOOD"]["qty"], 12)          # 1200 USD / 97.05
        self.assertEqual({x["ticker"] for x in r["rejected"]}, {"PRICEY", "LOW"})
        self.assertEqual(st["benchmark"]["start_price"], 500.0)
        text = report.render(r)
        self.assertIn("🟢 nákup | GOOD", text)
        self.assertIn("Kč", text)
        self.assertTrue(os.path.exists(os.path.join(self.root, "state", "equity.csv")))

    def test_same_session_skipped_then_stop_loss(self):
        self.run_day(datetime.date(2026, 11, 4))
        r, _, _ = self.run_day(datetime.date(2026, 11, 4))
        self.assertIn("žádné nové", r["skipped"])
        p = dict(self.prices, GOOD=80.0)
        r, b, _ = self.run_day(datetime.date(2026, 11, 5), p, date="2026-11-04")
        self.assertEqual(r["trades"][0]["side"], "sell")
        self.assertIn("stop-loss", r["trades"][0]["reason"])
        self.assertNotIn("GOOD", b.positions())

    def test_dry_run_changes_nothing(self):
        r, b, st = self.run_day(datetime.date(2026, 11, 4), dry_run=True)
        self.assertEqual(len(r["trades"]), 1)
        self.assertEqual(b.positions(), {})
        self.assertIsNone(st.get("last_market_date"))

    def test_manual_stop(self):
        open(os.path.join(self.root, "STOP"), "w").close()
        r, b, _ = self.run_day(datetime.date(2026, 11, 4))
        self.assertIn("STOP", r["skipped"])
        self.assertEqual(b.positions(), {})

    def test_cnb_parse(self):
        self.assertAlmostEqual(parse_cnb("03.11.2026 #211\nzemě|měna|množství|kód|kurz\nUSA|dolar|1|USD|21,762"), 21.762)
        self.assertAlmostEqual(parse_cnb("Japonsko|jen|100|JPY|14,500", "JPY"), 0.145)


class ReportFiles(unittest.TestCase):
    def test_skipped_rerun_keeps_day_report(self):
        d = tempfile.mkdtemp()
        base = {"date": "2026-11-04", "skipped": None, "trades": [], "holds": [], "rejected": [], "errors": [],
                "broker": "sim", "dry_run": False, "equity": 10000, "start_equity": 10000, "cash": 10000,
                "positions": {}, "prices": {}, "benchmark_value": None, "usd_czk": None}
        report.write(base, d)
        report.write(dict(base, skipped="nic nového"), d)
        with open(os.path.join(d, "2026-11-04.md"), encoding="utf-8") as f:
            self.assertIn("Hodnota účtu", f.read())
