"""Load and validate config.json. Defaults live in config.example.json; config.json overrides them."""
import copy
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

ALLOWED_BROKERS = ("sim", "alpaca")


class ConfigError(ValueError):
    pass


def _merge(base, over):
    out = copy.deepcopy(base)
    for k, v in (over or {}).items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _merge(out[k], v)
        else:
            out[k] = v
    return out


def load_config(path=None, root=ROOT):
    with open(os.path.join(root, "config.example.json"), encoding="utf-8") as f:
        cfg = json.load(f)
    path = path or os.path.join(root, "config.json")
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            cfg = _merge(cfg, json.load(f))
    validate(cfg)
    return cfg


def _frac(name, v, lo=0.0, hi=1.0, allow_none=False):
    if v is None and allow_none:
        return
    if not isinstance(v, (int, float)) or not (lo <= v <= hi):
        raise ConfigError("%s must be a number between %s and %s, got %r" % (name, lo, hi, v))


def validate(cfg):
    if cfg.get("broker") not in ALLOWED_BROKERS:
        raise ConfigError("broker must be one of %s" % (ALLOWED_BROKERS,))
    if not isinstance(cfg.get("starting_cash_usd"), (int, float)) or cfg["starting_cash_usd"] <= 0:
        raise ConfigError("starting_cash_usd must be > 0")
    wl = cfg.get("watchlist")
    if not isinstance(wl, list) or not all(isinstance(t, str) and t.strip() for t in wl):
        raise ConfigError("watchlist must be a list of tickers")
    cfg["watchlist"] = [t.strip().upper() for t in wl]
    s, r = cfg["strategy"], cfg["risk"]
    _frac("strategy.min_score", s["min_score"], 0, 100)
    _frac("strategy.exit_score", s["exit_score"], 0, 100)
    if s["exit_score"] >= s["min_score"]:
        raise ConfigError("strategy.exit_score must be below strategy.min_score")
    _frac("strategy.growth_margin", s["growth_margin"], -0.5, 0.5)
    _frac("strategy.min_zone_score", s["min_zone_score"], 0, 100)
    _frac("strategy.ma200_band", s["ma200_band"], 0, 0.5)
    _frac("strategy.stop_loss_pct", s["stop_loss_pct"], 0.01, 0.9)
    _frac("strategy.trailing_stop_pct", s["trailing_stop_pct"], 0.01, 0.9, allow_none=True)
    _frac("strategy.take_profit_pct", s["take_profit_pct"], 0.01, 10, allow_none=True)
    if not isinstance(s["min_hold_days"], int) or s["min_hold_days"] < 0:
        raise ConfigError("strategy.min_hold_days must be an integer >= 0")
    if not isinstance(r["max_positions"], int) or r["max_positions"] < 1:
        raise ConfigError("risk.max_positions must be an integer >= 1")
    _frac("risk.max_position_pct", r["max_position_pct"], 0.01, 1)
    _frac("risk.min_cash_reserve_pct", r["min_cash_reserve_pct"], 0, 0.9)
    _frac("risk.max_daily_loss_pct", r["max_daily_loss_pct"], 0.001, 0.5)
    _frac("risk.max_drawdown_pct", r["max_drawdown_pct"], 0.01, 0.9)
    if not isinstance(r["max_orders_per_day"], int) or r["max_orders_per_day"] < 1:
        raise ConfigError("risk.max_orders_per_day must be an integer >= 1")
    _frac("costs.slippage_bps", cfg["costs"]["slippage_bps"], 0, 500)
    return cfg
