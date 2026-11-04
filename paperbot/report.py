"""Daily report in Czech: reports/YYYY-MM-DD.md and reports/latest.md."""
import os

RULES = {"judge_score": "Judge skóre", "judge_confidence": "Judge jistota", "priced_in": "Mind Reader",
         "buy_zone": "Sniper zóna", "risk": "Limity"}


def _usd(x):
    return "n/a" if x is None else "{:,.0f} USD".format(x).replace(",", " ")


def _czk(x, rate):
    return "" if x is None or not rate else " (≈ {:,.0f} Kč)".format(x * rate).replace(",", " ")


def _pct(x):
    return "n/a" if x is None else "%+.2f %%" % (x * 100)


def render(r):
    L = ["# Paper bot – %s" % r["date"], ""]
    if r.get("skipped"):
        L += ["**Bez obchodování:** %s" % r["skipped"], ""]
        return "\n".join(L)
    rate = r.get("usd_czk")
    eq, start = r["equity"], r["start_equity"]
    L += ["Broker: `%s`%s · data k %s · kurz USD/CZK %s (%s)" % (
        r["broker"], " · **DRY RUN, nic se neobchodovalo**" if r["dry_run"] else "", r.get("market_date"),
        "%.3f" % rate if rate else "n/a", r.get("usd_czk_source", "")), ""]
    if r.get("halted"):
        L += ["> ⛔ **Bot zastaven:** %s. Nové nákupy jsou blokované, stop-lossy platí. "
              "Obnovení: `python -m paperbot resume`." % r.get("halt_reason"), ""]
    L += ["| | |", "|---|---|",
          "| Hodnota účtu | %s%s |" % (_usd(eq), _czk(eq, rate)),
          "| Od startu | %s |" % _pct(eq / start - 1 if start else None),
          "| %s se stejným vkladem | %s (%s) |" % (
              (r.get("benchmark") or {}).get("ticker", "Benchmark"), _usd(r.get("benchmark_value")),
              _pct(r["benchmark_value"] / start - 1 if r.get("benchmark_value") and start else None)),
          "| Bot vs. benchmark | %s |" % (_usd(eq - r["benchmark_value"]) if r.get("benchmark_value") else "n/a"),
          "| Změna za den | %s |" % _pct(r.get("daily_change")),
          "| Pokles od vrcholu | %s |" % _pct(-(r.get("drawdown") or 0)),
          "| Hotovost | %s |" % _usd(r["cash"])]
    if r.get("fees") is not None:
        L.append("| Zaplaceno na poplatcích + skluzu | %s |" % _usd((r["fees"] or 0) + (r.get("slippage") or 0)))
    L.append("")

    L += ["## Obchody dnes", ""]
    if r["trades"]:
        L += ["| | Ticker | Ks | Cena | Důvod |", "|---|---|---|---|---|"]
        for t in r["trades"]:
            L.append("| %s | %s | %d | %.2f | %s |" % ("🟢 nákup" if t["side"] == "buy" else "🔴 prodej",
                                                     t["ticker"], t["qty"], t["ref_price"], t["reason"]))
    else:
        L.append("Žádné. Pravidla nic nepustila – to je u téhle strategie normální stav.")
    L.append("")

    if r["positions"]:
        holds = {h["ticker"]: h["reason"] for h in r["holds"]}
        L += ["## Pozice", "", "| Ticker | Ks | Nákup | Cena | Zisk/ztráta | Stav |", "|---|---|---|---|---|---|"]
        for t, p in sorted(r["positions"].items()):
            px = r["prices"].get(t)
            pl = (px / p["avg_cost"] - 1) if px else None
            L.append("| %s | %d | %.2f | %s | %s | %s |" % (t, p["qty"], p["avg_cost"],
                                                          "%.2f" % px if px else "n/a", _pct(pl), holds.get(t, "nová")))
        L.append("")

    if r["rejected"]:
        L += ["## Proč se nenakupovalo", "", "| Ticker | Skóre | Neprošlo |", "|---|---|---|"]
        for x in sorted(r["rejected"], key=lambda x: -x["score"])[:15]:
            L.append("| %s | %d | %s |" % (x["ticker"], x["score"], "; ".join(
                "%s: %s" % (RULES.get(c["rule"], c["rule"]), c["detail"]) for c in x["failed"])))
        L.append("")
    if r["errors"]:
        L += ["## Chyby", ""] + ["- %s" % e for e in r["errors"]] + [""]
    L += ["---", "_Papírové peníze. Vzdělávací nástroj, ne investiční doporučení. Analýzy: "
          "wallstreetgpt/investor-skills (SEC + Yahoo, data mohou být zpožděná nebo chybná)._"]
    return "\n".join(L)


def write(r, reports_dir):
    os.makedirs(reports_dir, exist_ok=True)
    dated = os.path.join(reports_dir, "%s.md" % r["date"])
    if r.get("skipped") and os.path.exists(dated):
        return dated  # keep the day's real report; a skipped re-run adds nothing
    text = render(r)
    for name in ("%s.md" % r["date"], "latest.md"):
        with open(os.path.join(reports_dir, name), "w", encoding="utf-8") as f:
            f.write(text + "\n")
    return os.path.join(reports_dir, "latest.md")
