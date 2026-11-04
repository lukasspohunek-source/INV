import datetime
import unittest

from paperbot import strategy
from tests.helpers import analysis, cfg


class Entry(unittest.TestCase):
    def test_all_rules_pass_in_zone(self):
        ok, checks = strategy.should_buy(analysis(), 97.0, cfg())
        self.assertTrue(ok, checks)

    def test_low_score_blocks(self):
        ok, checks = strategy.should_buy(analysis(score=60), 97.0, cfg())
        self.assertFalse(ok)
        self.assertFalse(next(c for c in checks if c["rule"] == "judge_score")["ok"])

    def test_low_confidence_blocks_unless_allowed(self):
        self.assertFalse(strategy.should_buy(analysis(conf="Low"), 97.0, cfg())[0])
        c = cfg()
        c["strategy"]["allow_low_confidence"] = True
        self.assertTrue(strategy.should_buy(analysis(conf="Low"), 97.0, c)[0])

    def test_expensive_price_blocks(self):
        # implied 12% vs hurdle max(6%,3%)+2% = 8%
        self.assertFalse(strategy.should_buy(analysis(ig=0.12), 97.0, cfg())[0])
        self.assertTrue(strategy.should_buy(analysis(ig=0.0799), 97.0, cfg())[0])

    def test_outside_zone_blocks_but_ma200_or_floor_admits(self):
        a = analysis()
        self.assertFalse(strategy.should_buy(a, 120.0, cfg())[0])
        self.assertTrue(strategy.should_buy(analysis(ma200d=118.0), 120.0, cfg())[0])   # within 3%
        self.assertFalse(strategy.should_buy(analysis(ma200d=110.0), 120.0, cfg())[0])
        self.assertTrue(strategy.should_buy(analysis(floor=125.0), 120.0, cfg())[0])

    def test_weak_zone_ignored(self):
        a = analysis(zones=[{"lo": 95, "hi": 100, "score": 30}])
        self.assertFalse(strategy.should_buy(a, 97.0, cfg())[0])

    def test_missing_data_never_buys(self):
        self.assertFalse(strategy.should_buy({}, 97.0, cfg())[0])
        a = analysis()
        a["priced_in"] = {}
        self.assertFalse(strategy.should_buy(a, 97.0, cfg())[0])
        self.assertFalse(strategy.should_buy(analysis(), None, cfg())[0])


class Exit(unittest.TestCase):
    today = datetime.date(2026, 11, 4)

    def pos(self, days=10, cost=100.0, peak=None):
        return {"avg_cost": cost, "opened": (self.today - datetime.timedelta(days=days)).isoformat(),
                "peak_price": peak or cost}

    def test_stop_loss_even_inside_min_hold(self):
        sell, why = strategy.exit_decision(analysis(), self.pos(days=1), 87.9, self.today, cfg())
        self.assertTrue(sell)
        self.assertIn("stop-loss", why)

    def test_trailing_stop(self):
        sell, why = strategy.exit_decision(analysis(), self.pos(peak=150), 119.0, self.today, cfg())
        self.assertTrue(sell)
        self.assertIn("trailing", why)

    def test_min_hold_protects_from_score_exit(self):
        self.assertFalse(strategy.exit_decision(analysis(score=40), self.pos(days=2), 100, self.today, cfg())[0])
        self.assertTrue(strategy.exit_decision(analysis(score=40), self.pos(days=6), 100, self.today, cfg())[0])

    def test_overvalued_exit(self):
        sell, why = strategy.exit_decision(analysis(ig=0.11), self.pos(), 100, self.today, cfg())
        self.assertTrue(sell)
        self.assertIn("top 10", why)

    def test_take_profit_optional(self):
        self.assertFalse(strategy.exit_decision(analysis(), self.pos(), 160, self.today, cfg())[0])
        c = cfg()
        c["strategy"]["take_profit_pct"] = 0.5
        self.assertTrue(strategy.exit_decision(analysis(), self.pos(), 160, self.today, c)[0])

    def test_hold(self):
        self.assertEqual(strategy.exit_decision(analysis(), self.pos(), 100, self.today, cfg()), (False, "držet"))
