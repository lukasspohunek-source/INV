"""Buy/sell rules. Pure functions over the investor-skills JSON (investor/<TICKER>.json).

Entry needs ALL of:
  1. The Judge: score >= min_score, confidence not Low.
  2. The Mind Reader: growth the price implies <= max(own 5-year growth, base-rate median) + margin.
  3. The Sniper: price inside a buy zone (score >= min_zone_score), or at most ma200_band above
     the 200-day average, or below the valuation floor price.
Exit on the first of: stop-loss, trailing stop, take-profit, Judge score < exit_score,
price implying top-decile (p90) growth. Score/valuation exits wait min_hold_days.
Missing data never triggers a buy.
"""
import datetime


def _check(name, passed, detail):
    return {"rule": name, "ok": bool(passed), "detail": detail}


def _pct(x):
    return "n/a" if x is None else "%.1f%%" % (x * 100)


def entry_checks(analysis, price, cfg):
    s = cfg["strategy"]
    checks = []
    sc = (analysis or {}).get("scorecard") or {}
    pi = (analysis or {}).get("priced_in") or {}
    bz = (analysis or {}).get("buy_zones") or {}

    score = sc.get("score")
    checks.append(_check("judge_score", score is not None and score >= s["min_score"],
                         "skóre %s (min %s)" % ("n/a" if score is None else round(score), s["min_score"])))
    conf = sc.get("confidence")
    checks.append(_check("judge_confidence", conf is not None and (s["allow_low_confidence"] or conf != "Low"),
                         "jistota %s" % conf))

    ig = pi.get("implied_growth")
    tr5 = (pi.get("track_record") or {}).get("5")
    p50 = (pi.get("base_rates") or {}).get("p50")
    refs = [x for x in (tr5, p50) if isinstance(x, (int, float))]
    hurdle = (max(refs) + s["growth_margin"]) if refs else None
    checks.append(_check("priced_in", ig is not None and hurdle is not None and ig <= hurdle,
                         "cena předpokládá růst %s, strop %s (5 let %s, medián firem %s)"
                         % (_pct(ig), _pct(hurdle), _pct(tr5), _pct(p50))))

    zone_ok, why = False, "mimo nákupní zóny"
    if price is not None:
        tol = bz.get("tolerance") or 0.0
        for z in bz.get("zones") or []:
            if (z.get("score") or 0) >= s["min_zone_score"] and z["lo"] * (1 - tol) <= price <= z["hi"] * (1 + tol):
                zone_ok, why = True, "v zóně %.2f–%.2f (skóre %s)" % (z["lo"], z["hi"], z.get("score"))
                break
        ma = bz.get("ma200d")
        if not zone_ok and ma and price <= ma * (1 + s["ma200_band"]):
            zone_ok, why = True, "cena %.2f do %s nad 200denním průměrem %.2f" % (price, _pct(s["ma200_band"]), ma)
        floor = (bz.get("valuation") or {}).get("floor_price")
        if not zone_ok and floor and price <= floor:
            zone_ok, why = True, "pod cenovou podlahou %.2f" % floor
    checks.append(_check("buy_zone", zone_ok, why))
    return checks


def should_buy(analysis, price, cfg):
    checks = entry_checks(analysis, price, cfg)
    return all(c["ok"] for c in checks), checks


def exit_decision(analysis, position, price, today, cfg):
    """Return (sell: bool, reason: str). position: {avg_cost, opened (YYYY-MM-DD), peak_price}."""
    s = cfg["strategy"]
    if price is None:
        return False, "chybí cena"
    cost = position["avg_cost"]
    if price <= cost * (1 - s["stop_loss_pct"]):
        return True, "stop-loss: %.2f ≤ %.2f (−%s)" % (price, cost * (1 - s["stop_loss_pct"]), _pct(s["stop_loss_pct"]))
    peak = max(position.get("peak_price") or cost, price)
    if s.get("trailing_stop_pct") and price <= peak * (1 - s["trailing_stop_pct"]):
        return True, "trailing stop: %.2f ≤ %.2f (vrchol %.2f)" % (price, peak * (1 - s["trailing_stop_pct"]), peak)
    if s.get("take_profit_pct") and price >= cost * (1 + s["take_profit_pct"]):
        return True, "take-profit: +%s" % _pct(price / cost - 1)
    opened = datetime.date.fromisoformat(position["opened"])
    if (today - opened).days < s["min_hold_days"]:
        return False, "drží se %d dní (min %d)" % ((today - opened).days, s["min_hold_days"])
    sc = (analysis or {}).get("scorecard") or {}
    if sc.get("score") is not None and sc["score"] < s["exit_score"]:
        return True, "skóre kleslo na %d (< %d)" % (round(sc["score"]), s["exit_score"])
    pi = (analysis or {}).get("priced_in") or {}
    ig, p90 = pi.get("implied_growth"), (pi.get("base_rates") or {}).get("p90")
    if ig is not None and p90 is not None and ig >= p90:
        return True, "cena předpokládá růst %s ≥ top 10 %% firem (%s)" % (_pct(ig), _pct(p90))
    return False, "držet"
