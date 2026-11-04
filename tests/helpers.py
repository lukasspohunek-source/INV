import copy
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def cfg(**over):
    with open(os.path.join(ROOT, "config.example.json"), encoding="utf-8") as f:
        c = json.load(f)
    for k, v in over.items():
        c[k] = v
    return c


def analysis(score=72, conf="High", ig=0.05, tr5=0.06, p50=0.03, p90=0.10, zones=None, ma200d=None, floor=None):
    return {
        "scorecard": {"score": score, "confidence": conf},
        "priced_in": {"implied_growth": ig, "track_record": {"5": tr5}, "base_rates": {"p50": p50, "p90": p90}},
        "buy_zones": {"tolerance": 0.02, "zones": zones if zones is not None else [{"lo": 95, "hi": 100, "score": 60}],
                      "ma200d": ma200d, "valuation": {"floor_price": floor}},
    }


class FakeRunner:
    def __init__(self, data):
        self.data = data
        self.calls = []

    def analyze(self, t):
        self.calls.append(t)
        return copy.deepcopy(self.data.get(t, {})), []

    def scout(self, lens, limit):
        return []


class FakeFeed:
    def __init__(self, prices, date="2026-11-03"):
        self.prices, self.date = prices, date

    def last_close(self, t):
        p = self.prices.get(t)
        return (p, self.date) if p is not None else (None, None)
