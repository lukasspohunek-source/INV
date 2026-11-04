"""Hard limits. Sells that cut risk are always allowed unless the manual STOP file exists."""
import os


def stop_file(root):
    return os.path.join(root, "STOP")


def manual_stop(root):
    return os.path.exists(stop_file(root))


def update_drawdown(state, equity, cfg):
    """Track peak equity; halt the bot when drawdown from peak exceeds the limit. Returns drawdown."""
    peak = max(state.get("peak_equity") or equity, equity)
    state["peak_equity"] = peak
    dd = 1 - equity / peak if peak else 0.0
    if dd >= cfg["risk"]["max_drawdown_pct"] and not state.get("halted"):
        state["halted"] = True
        state["halt_reason"] = "pokles %.1f %% od vrcholu (limit %.1f %%)" % (dd * 100, cfg["risk"]["max_drawdown_pct"] * 100)
    return dd


def daily_loss(state, equity):
    last = state.get("last_equity")
    return 0.0 if not last else equity / last - 1


def buy_budget(cfg, equity, cash, n_positions, orders_today, state, price):
    """How many USD may go into one new position now. Returns (usd, reason_if_zero)."""
    r = cfg["risk"]
    if state.get("halted"):
        return 0.0, "bot zastaven: %s" % state.get("halt_reason")
    if daily_loss(state, equity) <= -r["max_daily_loss_pct"]:
        return 0.0, "denní ztráta přes limit %.1f %%" % (r["max_daily_loss_pct"] * 100)
    if n_positions >= r["max_positions"]:
        return 0.0, "plný počet pozic (%d)" % r["max_positions"]
    if orders_today >= r["max_orders_per_day"]:
        return 0.0, "limit příkazů za den (%d)" % r["max_orders_per_day"]
    spendable = cash - equity * r["min_cash_reserve_pct"]
    usd = min(equity * r["max_position_pct"], spendable)
    if usd < max(r["min_order_usd"], price or 0):
        return 0.0, "málo volné hotovosti (%.0f USD)" % max(spendable, 0)
    return usd, ""
