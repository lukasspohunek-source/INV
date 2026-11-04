"""Latest daily close from Yahoo (through investor-skills' own client, which handles Yahoo's
cookie, retries and cache) and the CNB USD/CZK rate."""
import importlib
import os
import sys
import urllib.request

CNB_URL = ("https://www.cnb.cz/cs/financni-trhy/devizovy-trh/kurzy-devizoveho-trhu/"
           "kurzy-devizoveho-trhu/denni_kurz.txt")


class PriceFeed:
    def __init__(self, skills_root, env):
        for k in ("INVESTOR_HOME", "INVESTOR_DIR"):
            os.environ[k] = env[k]
        path = os.path.join(skills_root, "the-sniper")
        if path not in sys.path:
            sys.path.insert(0, path)
        self.ik = importlib.import_module("investkit")

    def last_close(self, ticker):
        """(price, 'YYYY-MM-DD') or (None, None)."""
        try:
            c = self.ik.yahoo_chart(ticker, "5d", "1d", ttl_hours=1.0)
        except Exception:
            return None, None
        if not c["close"]:
            return None, None
        return float(c["close"][-1]), c["dates"][-1]


def parse_cnb(text, code="USD"):
    for line in text.splitlines():
        parts = line.split("|")
        if len(parts) == 5 and parts[3] == code:
            return float(parts[4].replace(",", ".")) / float(parts[2])
    return None


def usd_czk(fallback):
    try:
        with urllib.request.urlopen(CNB_URL, timeout=15) as r:
            rate = parse_cnb(r.read().decode("utf-8", "replace"))
        return (rate, "ČNB") if rate else (fallback, "záloha z configu")
    except Exception:
        return fallback, "záloha z configu"
