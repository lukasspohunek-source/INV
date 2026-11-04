"""Bot state (state/bot_state.json), decision journal (state/journal.jsonl), equity curve (state/equity.csv)."""
import csv
import json
import os

EQUITY_FIELDS = ["date", "equity_usd", "cash_usd", "positions", "benchmark_usd", "usd_czk", "equity_czk", "drawdown"]


class State:
    def __init__(self, state_dir):
        self.dir = state_dir
        os.makedirs(state_dir, exist_ok=True)
        self.path = os.path.join(state_dir, "bot_state.json")
        self.data = {}
        if os.path.exists(self.path):
            with open(self.path, encoding="utf-8") as f:
                self.data = json.load(f)
        self.data.setdefault("meta", {})       # TICKER -> {opened, peak_price}
        self.data.setdefault("orders", {})     # date -> count

    def __getitem__(self, k):
        return self.data.get(k)

    def get(self, k, default=None):
        return self.data.get(k, default)

    def __setitem__(self, k, v):
        self.data[k] = v

    def save(self):
        tmp = self.path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(self.data, f, indent=2, sort_keys=True)
        os.replace(tmp, self.path)

    def journal(self, entry):
        with open(os.path.join(self.dir, "journal.jsonl"), "a", encoding="utf-8") as f:
            f.write(json.dumps(entry, ensure_ascii=False, sort_keys=True) + "\n")

    def record_equity(self, row):
        path = os.path.join(self.dir, "equity.csv")
        rows = []
        if os.path.exists(path):
            with open(path, encoding="utf-8") as f:
                rows = [r for r in csv.DictReader(f) if r["date"] != row["date"]]
        rows.append({k: row.get(k) for k in EQUITY_FIELDS})
        with open(path, "w", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, fieldnames=EQUITY_FIELDS)
            w.writeheader()
            w.writerows(rows)

    def equity_rows(self):
        path = os.path.join(self.dir, "equity.csv")
        if not os.path.exists(path):
            return []
        with open(path, encoding="utf-8") as f:
            return list(csv.DictReader(f))
