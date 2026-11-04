"""One daily cycle: prices -> exits -> entries -> bookkeeping. Deterministic; no AI in the loop."""
import datetime

from . import risk, strategy


def _equity(cash, positions, prices):
    value, stale = cash, []
    for t, p in positions.items():
        px = prices.get(t)
        if px is None:
            stale.append(t)
            px = p["avg_cost"]
        value += p["qty"] * px
    return value, stale


def run_cycle(cfg, root, runner, feed, broker, state, today=None, usd_czk=(None, ""), dry_run=False,
              force=False, log=print):
    today = today or datetime.date.today()
    day = today.isoformat()
    out = {"date": day, "trades": [], "holds": [], "rejected": [], "errors": [], "skipped": None,
           "broker": broker.name, "dry_run": dry_run}

    if risk.manual_stop(root):
        out["skipped"] = "ruční STOP (soubor STOP v kořeni projektu)"
        log(out["skipped"])
        return out

    positions = broker.positions()
    universe = list(dict.fromkeys(cfg["watchlist"] + list(positions) + list(state.get("scout_tickers") or [])))
    sc = cfg["scout"]
    if sc["enabled"]:
        last = state.get("scout_date")
        if not last or (today - datetime.date.fromisoformat(last)).days >= sc["every_days"]:
            try:
                found = runner.scout(sc["lens"], sc["max_candidates"])
                state["scout_tickers"], state["scout_date"] = found, day
                universe = list(dict.fromkeys(universe + found))
                log("Scout: %s" % ", ".join(found))
            except Exception as e:
                out["errors"].append("scout: %s" % e)

    prices, dates = {}, set()
    for t in universe + [cfg["benchmark"]]:
        px, d = feed.last_close(t)
        if px is not None:
            prices[t] = px
            dates.add(d)
    if not dates:
        out["skipped"] = "žádné ceny (Yahoo nedostupné)"
        return out
    market_date = max(dates)
    out["market_date"] = market_date
    if market_date == state.get("last_market_date") and not force:
        out["skipped"] = "žádné nové obchodní seance od %s (víkend/svátek)" % market_date
        log(out["skipped"])
        return out

    cash = broker.cash()
    equity, stale = _equity(cash, positions, prices)
    if stale:
        out["errors"].append("chybí cena pro %s, počítám nákupní cenou" % ", ".join(stale))
    dloss = risk.daily_loss(state, equity)
    dd = risk.update_drawdown(state, equity, cfg)

    meta = state["meta"]
    for t, p in positions.items():
        m = meta.setdefault(t, {"opened": day, "peak_price": p["avg_cost"]})
        if t in prices:
            m["peak_price"] = max(m.get("peak_price") or 0, prices[t])

    orders_today = state["orders"].get(day, 0)

    def execute(t, side, qty, px, reason, checks=None):
        nonlocal orders_today
        rec = {"date": day, "ticker": t, "side": side, "qty": qty, "ref_price": round(px, 4), "reason": reason}
        if checks:
            rec["checks"] = checks
        if not dry_run:
            rec["fill"] = broker.submit(t, side, qty, px)
            orders_today += 1
            state["orders"][day] = orders_today
        out["trades"].append(rec)
        state.journal(dict(rec, kind="trade", dry_run=dry_run))
        log("%s %s %d @ %.2f: %s" % (side.upper(), t, qty, px, reason))

    analyses = {}
    for t in list(positions):
        a, errs = runner.analyze(t)
        analyses[t] = a
        out["errors"] += errs
        sell, why = strategy.exit_decision(a, dict(positions[t], **meta[t]), prices.get(t), today, cfg)
        if sell:
            execute(t, "sell", positions[t]["qty"], prices[t], why)
            meta.pop(t, None)
        else:
            out["holds"].append({"ticker": t, "reason": why})

    held = set(positions) - {x["ticker"] for x in out["trades"] if x["side"] == "sell"}
    candidates = []
    for t in universe:
        if t in positions or t not in prices:
            continue
        a, errs = runner.analyze(t)
        out["errors"] += errs
        ok, checks = strategy.should_buy(a, prices[t], cfg)
        score = ((a or {}).get("scorecard") or {}).get("score") or 0
        if ok:
            candidates.append((score, t, checks))
        else:
            out["rejected"].append({"ticker": t, "score": round(score), "failed": [c for c in checks if not c["ok"]]})
            state.journal({"date": day, "kind": "reject", "ticker": t, "checks": checks})
    candidates.sort(reverse=True)

    for score, t, checks in candidates:
        cash = broker.cash() if not dry_run else cash
        usd, why = risk.buy_budget(cfg, equity, cash, len(held), orders_today, state.data, prices[t])
        if usd <= 0:
            out["rejected"].append({"ticker": t, "score": round(score), "failed": [{"rule": "risk", "detail": why}]})
            continue
        qty = broker.qty_for(usd, prices[t])
        if qty < 1:
            out["rejected"].append({"ticker": t, "score": round(score), "failed": [{"rule": "risk", "detail": "méně než 1 akcie"}]})
            continue
        execute(t, "buy", qty, prices[t], "skóre %d, všechna pravidla splněna" % score, checks)
        held.add(t)
        if dry_run:
            cash -= qty * prices[t]
        else:
            meta[t] = {"opened": day, "peak_price": prices[t]}

    # bookkeeping
    positions = broker.positions()
    cash = broker.cash()
    equity, _ = _equity(cash, positions, prices)
    bench = state.get("benchmark") or {}
    bp = prices.get(cfg["benchmark"])
    if not bench and bp:
        bench = {"ticker": cfg["benchmark"], "start_price": bp, "start_equity": equity, "start_date": day}
        state["benchmark"] = bench
    bench_val = bench["start_equity"] * bp / bench["start_price"] if bench and bp else None
    rate, rate_src = usd_czk
    out.update({"equity": equity, "cash": cash, "positions": positions, "prices": prices, "daily_change": dloss,
                "drawdown": dd, "benchmark_value": bench_val, "benchmark": bench, "usd_czk": rate,
                "usd_czk_source": rate_src, "halted": state.get("halted"), "halt_reason": state.get("halt_reason"),
                "start_equity": (bench or {}).get("start_equity") or cfg["starting_cash_usd"],
                "fees": getattr(broker, "acct", {}).get("fees_paid"),
                "slippage": getattr(broker, "acct", {}).get("slippage_paid")})
    if not dry_run:
        state["last_equity"] = equity
        state["last_market_date"] = market_date
        state["last_run"] = day
        state.record_equity({"date": market_date, "equity_usd": round(equity, 2), "cash_usd": round(cash, 2),
                             "positions": len(positions), "benchmark_usd": round(bench_val, 2) if bench_val else "",
                             "usd_czk": rate or "", "equity_czk": round(equity * rate) if rate else "",
                             "drawdown": round(dd, 4)})
        state.save()
        broker.save()
    return out
