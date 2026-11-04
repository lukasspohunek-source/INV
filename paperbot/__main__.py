"""CLI: python -m paperbot run|status|stop|resume  (see README)."""
import argparse
import datetime
import json
import os
import sys

from . import report, risk
from .config import ROOT, ConfigError, load_config


def main(argv=None):
    ap = argparse.ArgumentParser(prog="paperbot", description="Paper trading bot over investor-skills.")
    ap.add_argument("--config", help="path to config.json (default ./config.json)")
    ap.add_argument("--root", default=ROOT, help=argparse.SUPPRESS)
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run", help="one daily cycle")
    r.add_argument("--dry-run", action="store_true", help="decide and report, do not trade")
    r.add_argument("--force", action="store_true", help="run even if no new market session")
    sub.add_parser("status", help="show account and limits state")
    s = sub.add_parser("stop", help="manual kill switch: creates STOP file")
    s.add_argument("reason", nargs="*")
    sub.add_parser("resume", help="remove STOP and clear drawdown halt")
    a = ap.parse_args(argv)

    root = a.root
    state_dir = os.path.join(root, "state")
    from .state import State
    st = State(state_dir)

    if a.cmd == "stop":
        with open(risk.stop_file(root), "w", encoding="utf-8") as f:
            f.write("%s %s\n" % (datetime.datetime.now().isoformat(timespec="minutes"), " ".join(a.reason)))
        print("STOP vytvořen. Bot nic neprovede, dokud nespustíš `python -m paperbot resume`.")
        return 0
    if a.cmd == "resume":
        if os.path.exists(risk.stop_file(root)):
            os.remove(risk.stop_file(root))
        st["halted"], st["halt_reason"] = False, None
        if st.get("last_equity"):
            st["peak_equity"] = st["last_equity"]  # new peak, otherwise it halts again immediately
        st.save()
        print("Obnoveno. Vrchol účtu resetován na poslední hodnotu.")
        return 0

    try:
        cfg = load_config(a.config, root)
    except (ConfigError, OSError, json.JSONDecodeError) as e:
        print("Chyba konfigurace: %s" % e, file=sys.stderr)
        return 2
    from .broker import make_broker
    broker = make_broker(cfg, state_dir)

    if a.cmd == "status":
        pos = broker.positions()
        print(json.dumps({"broker": broker.name, "cash_usd": round(broker.cash(), 2), "positions": pos,
                          "stop_file": risk.manual_stop(root), "halted": st.get("halted"),
                          "halt_reason": st.get("halt_reason"), "peak_equity": st.get("peak_equity"),
                          "last_equity": st.get("last_equity"), "last_run": st.get("last_run")},
                         indent=2, ensure_ascii=False))
        return 0

    from .engine import run_cycle
    from .market import PriceFeed, usd_czk
    from .skills import SkillError, SkillRunner
    try:
        runner = SkillRunner(root, root, cfg["refresh_hours"])
    except SkillError as e:
        print(str(e), file=sys.stderr)
        return 2
    feed = PriceFeed(runner.skills, runner.env)
    res = run_cycle(cfg, root, runner, feed, broker, st, usd_czk=usd_czk(cfg["fx_fallback_usd_czk"]),
                    dry_run=a.dry_run, force=a.force)
    path = report.write(res, os.path.join(root, "reports"))
    print("Report: %s" % path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
