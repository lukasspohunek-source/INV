"""Alpaca PAPER trading. Refuses to run against the live endpoint, by design.

Env: ALPACA_API_KEY_ID, ALPACA_API_SECRET_KEY. Market orders, time_in_force=day, whole shares.
Orders placed after the close queue for the next session open, so fills are not immediate."""
import json
import math
import os
import urllib.error
import urllib.request

PAPER_URL = "https://paper-api.alpaca.markets"


class BrokerError(RuntimeError):
    pass


def check_paper_url(url):
    host = urllib.request.urlparse(url).hostname or ""
    if host != "paper-api.alpaca.markets":
        raise BrokerError("Refusing non-paper Alpaca endpoint %r. This bot trades paper money only." % url)
    return url


class AlpacaPaperBroker:
    name = "alpaca-paper"

    def __init__(self, base_url=None, key=None, secret=None, opener=None):
        self.base = check_paper_url(base_url or os.environ.get("ALPACA_BASE_URL") or PAPER_URL).rstrip("/")
        self.key = key or os.environ.get("ALPACA_API_KEY_ID")
        self.secret = secret or os.environ.get("ALPACA_API_SECRET_KEY")
        if not self.key or not self.secret:
            raise BrokerError("Set ALPACA_API_KEY_ID and ALPACA_API_SECRET_KEY (paper account keys).")
        self.opener = opener or urllib.request.urlopen
        self._acct = None

    def _req(self, method, path, body=None):
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(self.base + path, data=data, method=method, headers={
            "APCA-API-KEY-ID": self.key, "APCA-API-SECRET-KEY": self.secret,
            "Content-Type": "application/json", "Accept": "application/json"})
        try:
            with self.opener(req, timeout=30) as resp:
                raw = resp.read()
        except urllib.error.HTTPError as e:
            raise BrokerError("Alpaca %s %s -> HTTP %s: %s" % (method, path, e.code, e.read()[:300]))
        return json.loads(raw) if raw else {}

    def save(self):
        pass

    def cash(self):
        self._acct = self._req("GET", "/v2/account")
        return float(self._acct["cash"])

    def positions(self):
        out = {}
        for p in self._req("GET", "/v2/positions"):
            out[p["symbol"]] = {"qty": int(float(p["qty"])), "avg_cost": float(p["avg_entry_price"])}
        return out

    def qty_for(self, usd, price):
        return max(int(math.floor(usd / price)), 0)

    def submit(self, ticker, side, qty, price):
        if side not in ("buy", "sell") or qty <= 0:
            raise BrokerError("bad order %s %s %s" % (side, qty, ticker))
        o = self._req("POST", "/v2/orders", {"symbol": ticker, "qty": str(qty), "side": side,
                                             "type": "market", "time_in_force": "day"})
        return {"ticker": ticker, "side": side, "qty": qty, "price": price, "fee": 0.0,
                "status": o.get("status", "submitted"), "order_id": o.get("id")}
