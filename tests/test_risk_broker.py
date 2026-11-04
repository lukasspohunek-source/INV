import os
import tempfile
import unittest

from paperbot import risk
from paperbot.broker.alpaca import AlpacaPaperBroker, BrokerError, check_paper_url
from paperbot.broker.sim import BrokerError as SimError, SimBroker
from paperbot.config import ConfigError, validate
from tests.helpers import cfg


class Risk(unittest.TestCase):
    def test_budget_caps_at_position_pct(self):
        usd, _ = risk.buy_budget(cfg(), 10000, 10000, 0, 0, {}, 50)
        self.assertAlmostEqual(usd, 1200)

    def test_cash_reserve(self):
        usd, _ = risk.buy_budget(cfg(), 10000, 800, 0, 0, {}, 50)
        self.assertAlmostEqual(usd, 300)
        usd, why = risk.buy_budget(cfg(), 10000, 550, 0, 0, {}, 50)
        self.assertEqual(usd, 0)
        self.assertIn("hotovost", why)

    def test_limits(self):
        c = cfg()
        self.assertEqual(risk.buy_budget(c, 10000, 10000, 8, 0, {}, 50)[0], 0)
        self.assertEqual(risk.buy_budget(c, 10000, 10000, 0, 6, {}, 50)[0], 0)
        self.assertEqual(risk.buy_budget(c, 9600, 9600, 0, 0, {"last_equity": 10000}, 50)[0], 0)
        self.assertEqual(risk.buy_budget(c, 10000, 10000, 0, 0, {"halted": True, "halt_reason": "x"}, 50)[0], 0)
        self.assertEqual(risk.buy_budget(c, 10000, 10000, 0, 0, {}, 5000)[0], 0)  # one share > budget

    def test_drawdown_halts(self):
        st = {}
        risk.update_drawdown(st, 10000, cfg())
        risk.update_drawdown(st, 8500, cfg())
        self.assertFalse(st.get("halted"))
        risk.update_drawdown(st, 7999, cfg())
        self.assertTrue(st["halted"])

    def test_config_validation(self):
        c = cfg()
        c["strategy"]["exit_score"] = 70
        with self.assertRaises(ConfigError):
            validate(c)
        c = cfg(broker="live")
        with self.assertRaises(ConfigError):
            validate(c)


class Sim(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.b = SimBroker(self.dir, 1000, {"commission_usd": 1.0, "slippage_bps": 10})

    def test_round_trip_costs(self):
        q = self.b.qty_for(500, 100)
        self.assertEqual(q, 4)
        self.b.submit("KO", "buy", q, 100)
        self.assertAlmostEqual(self.b.cash(), 1000 - 4 * 100.1 - 1)
        self.b.submit("KO", "sell", 4, 100)
        self.assertAlmostEqual(self.b.cash(), 1000 - 4 * 100.1 - 1 + 4 * 99.9 - 1)
        self.assertEqual(self.b.positions(), {})
        self.assertAlmostEqual(self.b.acct["slippage_paid"], 0.8)

    def test_persists_and_guards(self):
        self.b.submit("KO", "buy", 2, 100)
        b2 = SimBroker(self.dir, 1000, self.b.costs)
        self.assertEqual(b2.positions()["KO"]["qty"], 2)
        with self.assertRaises(SimError):
            b2.submit("KO", "sell", 3, 100)
        with self.assertRaises(SimError):
            b2.submit("MSFT", "buy", 100, 100)

    def test_avg_cost(self):
        self.b.submit("KO", "buy", 2, 100)
        self.b.submit("KO", "buy", 2, 110)
        self.assertAlmostEqual(self.b.positions()["KO"]["avg_cost"], 105 * 1.001)


class Alpaca(unittest.TestCase):
    def test_refuses_live(self):
        for url in ("https://api.alpaca.markets", "https://paper-api.alpaca.markets.evil.com",
                    "https://evil.com/paper-api.alpaca.markets"):
            with self.assertRaises(BrokerError):
                check_paper_url(url)
        self.assertTrue(check_paper_url("https://paper-api.alpaca.markets"))

    def test_env_live_url_refused(self):
        os.environ["ALPACA_BASE_URL"] = "https://api.alpaca.markets"
        try:
            with self.assertRaises(BrokerError):
                AlpacaPaperBroker(key="k", secret="s")
        finally:
            del os.environ["ALPACA_BASE_URL"]

    def test_order_payload(self):
        import io
        import json
        sent = {}

        class Resp(io.BytesIO):
            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

        def opener(req, timeout):
            sent["url"], sent["body"] = req.full_url, json.loads(req.data)
            sent["key"] = req.headers.get("Apca-api-key-id")
            return Resp(b'{"id":"o1","status":"accepted"}')

        b = AlpacaPaperBroker(key="k", secret="s", opener=opener)
        r = b.submit("KO", "buy", 3, 70.0)
        self.assertEqual(sent["url"], "https://paper-api.alpaca.markets/v2/orders")
        self.assertEqual(sent["body"], {"symbol": "KO", "qty": "3", "side": "buy", "type": "market", "time_in_force": "day"})
        self.assertEqual(sent["key"], "k")
        self.assertEqual(r["order_id"], "o1")
