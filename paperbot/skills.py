"""Runs wallstreetgpt/investor-skills scripts as subprocesses and reads investor/<TICKER>.json.

The skills are NOT bundled (their terms forbid redistribution). scripts/install_investor_skills.sh
clones them into .investor-skills/ for your own use; or set INVESTOR_SKILLS_PATH."""
import datetime
import glob
import json
import os
import subprocess
import sys

SCRIPTS = {
    "judge": ("the-judge/scorecard.py", "scorecard"),
    "mind_reader": ("the-mind-reader/pricedin.py", "priced_in"),
    "sniper": ("the-sniper/buyzones.py", "buy_zones"),
}


class SkillError(RuntimeError):
    pass


def find_skills_root(root):
    cand = os.environ.get("INVESTOR_SKILLS_PATH") or os.path.join(root, ".investor-skills")
    skills = os.path.join(cand, "skills") if os.path.isdir(os.path.join(cand, "skills")) else cand
    if not os.path.isfile(os.path.join(skills, "the-judge", "scorecard.py")):
        raise SkillError("investor-skills not found at %s. Run scripts/install_investor_skills.sh "
                         "or set INVESTOR_SKILLS_PATH." % cand)
    return skills


def skill_env(workdir, sec_user_agent):
    home = os.path.join(workdir, ".investor-home")
    os.makedirs(home, exist_ok=True)
    cfg_path = os.path.join(home, "config.json")
    cfg = {}
    if os.path.exists(cfg_path):
        with open(cfg_path, encoding="utf-8") as f:
            cfg = json.load(f)
    if sec_user_agent and cfg.get("sec_user_agent") != sec_user_agent:
        cfg["sec_user_agent"] = sec_user_agent
        with open(cfg_path, "w", encoding="utf-8") as f:
            json.dump(cfg, f, indent=2)
    if not cfg.get("sec_user_agent"):
        raise SkillError("SEC requires a contact: set SEC_USER_AGENT='Your Name you@mail.com'.")
    env = dict(os.environ)
    env["INVESTOR_HOME"] = home
    env["INVESTOR_DIR"] = os.path.join(workdir, "investor")
    return env


def _age_hours(updated, now):
    try:
        t = datetime.datetime.strptime(updated, "%Y-%m-%d %H:%M")
    except (TypeError, ValueError):
        return float("inf")
    return (now - t).total_seconds() / 3600


class SkillRunner:
    def __init__(self, root, workdir, refresh_hours, sec_user_agent=None, timeout=420, log=print):
        self.skills = find_skills_root(root)
        self.workdir = workdir
        self.refresh = refresh_hours
        self.env = skill_env(workdir, sec_user_agent or os.environ.get("SEC_USER_AGENT"))
        self.timeout = timeout
        self.log = log

    def load(self, ticker):
        path = os.path.join(self.env["INVESTOR_DIR"], "%s.json" % ticker)
        if not os.path.exists(path):
            return {}
        with open(path, encoding="utf-8") as f:
            return json.load(f)

    def _run(self, script, args):
        cmd = [sys.executable, "-I", os.path.join(self.skills, script)] + args
        try:
            res = subprocess.run(cmd, cwd=self.workdir, env=self.env, capture_output=True,
                                 text=True, timeout=self.timeout)
        except subprocess.TimeoutExpired:
            raise SkillError("%s timed out after %ds" % (script, self.timeout))
        if res.returncode != 0:
            tail = (res.stderr or res.stdout).strip().splitlines()[-1:] or ["no output"]
            raise SkillError("%s %s failed: %s" % (script, " ".join(args), tail[0][:300]))
        return res.stdout

    def analyze(self, ticker, now=None):
        """Refresh stale sections, return (analysis dict, list of error strings)."""
        now = now or datetime.datetime.now()
        errors = []
        for key, (script, section) in SCRIPTS.items():
            cur = self.load(ticker).get(section) or {}
            if _age_hours(cur.get("updated"), now) < self.refresh[key]:
                continue
            self.log("  %s: %s" % (ticker, script.split("/")[0]))
            try:
                self._run(script, [ticker])
            except SkillError as e:
                errors.append(str(e))
        return self.load(ticker), errors

    def scout(self, lens, limit):
        self._run("the-scout/scanner.py", ["--lens", lens, "--no-headlines"])
        scans = sorted(glob.glob(os.path.join(self.env["INVESTOR_DIR"], "scans", "*-%s*.json" % lens)))
        if not scans:
            return []
        with open(scans[-1], encoding="utf-8") as f:
            data = json.load(f)
        names = (data.get("shortlists") or {}).get(lens) or []
        return [t.upper() for t in names[:limit]]
