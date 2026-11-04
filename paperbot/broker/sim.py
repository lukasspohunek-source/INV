"""Local paper ledger. Fills immediately at the given price plus slippage, minus commission.
Whole shares only. State in state/sim_account.json."""
import json
import math
import os


class BrokerError(RuntimeError):
    pass


class SimBroker:
    name = "sim"

    def __init__(self, state_dir, starting_cash, costs):
        self.path = os.path.join(state_dir, "sim_account.json")
        self.costs = costs
        if os.path.exists(self.path):
            with open(self.path, encoding="utf-8") as f:
                self.acct = json.load(f)
        else:
            self.acct = {"cash": float(starting_cash), "positions": {}, "fees_paid": 0.0, "slippage_paid": 0.0}

    def save(self):
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        tmp = self.path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(self.acct, f, indent=2, sort_keys=True)
        os.replace(tmp, self.path)

    def cash(self):
        return self.acct["cash"]

    def positions(self):
        """{TICKER: {qty, avg_cost}}"""
        return {t: dict(p) for t, p in self.acct["positions"].items()}

    def qty_for(self, usd, price):
        """Whole shares affordable for usd including slippage and commission."""
        fill = price * (1 + self.costs["slippage_bps"] / 1e4)
        return max(int(math.floor((usd - self.costs["commission_usd"]) / fill)), 0)

    def submit(self, ticker, side, qty, price):
        if qty <= 0:
            raise BrokerError("qty must be > 0")
        slip = self.costs["slippage_bps"] / 1e4
        fee = self.costs["commission_usd"]
        pos = self.acct["positions"].get(ticker)
        if side == "buy":
            fill = price * (1 + slip)
            cost = fill * qty + fee
            if cost > self.acct["cash"] + 1e-9:
                raise BrokerError("not enough cash for %s %d @ %.2f" % (ticker, qty, fill))
            self.acct["cash"] -= cost
            if pos:
                total = pos["qty"] + qty
                pos["avg_cost"] = (pos["avg_cost"] * pos["qty"] + fill * qty) / total
                pos["qty"] = total
            else:
                self.acct["positions"][ticker] = {"qty": qty, "avg_cost": fill}
        elif side == "sell":
            if not pos or pos["qty"] < qty:
                raise BrokerError("cannot sell %d %s, holding %d" % (qty, ticker, pos["qty"] if pos else 0))
            fill = price * (1 - slip)
            self.acct["cash"] += fill * qty - fee
            pos["qty"] -= qty
            if pos["qty"] == 0:
                del self.acct["positions"][ticker]
        else:
            raise BrokerError("side must be buy or sell")
        self.acct["fees_paid"] += fee
        self.acct["slippage_paid"] += abs(fill - price) * qty
        self.save()
        return {"ticker": ticker, "side": side, "qty": qty, "price": round(fill, 4), "fee": fee, "status": "filled"}
