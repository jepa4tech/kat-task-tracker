"""Runs the welcome / existing-user / skip / reset scenarios in real offscreen Kat windows."""
import json, os, subprocess, sys
from pathlib import Path
HERE = Path(__file__).resolve().parent
env = dict(os.environ, QT_QPA_PLATFORM="offscreen")


def run(mode):
    p = subprocess.run([sys.executable, str(HERE / "ui_welcome_scenario.py"), mode], capture_output=True, text=True, env=env, timeout=120)
    line = [l for l in p.stdout.splitlines() if l.startswith("{")]
    if not line:
        raise AssertionError(f"{mode} scenario produced no result:\n{p.stdout}\n{p.stderr}")
    return {o[0]: o[1:] for o in json.loads(line[-1])["out"]}


def check(cond, msg):
    if not cond: raise AssertionError(msg)
    print("PASS -", msg)


fresh = run("fresh")
check(fresh["welcome seen"] == ["True"], "fresh install shows the welcome")
check(fresh["next disabled without name"] == ["True"], "welcome requires a name before continuing")
check("Maria Santos" in fresh["memory"][0] and "March 7 1992" in fresh["memory"][0], "name and birthday are saved to Intoy memory")
check(fresh["welcome_done"] == ["1"], "welcome is marked done")
existing = run("existing")
check(existing["welcome seen"] == ["False"] and existing["tasks"] == ["1"], "existing users are not interrupted and keep their data")
skip = run("skip")
check(skip["welcome seen"] == ["True"] and skip["welcome_done"] == ["1"] and skip["memory"] == ["{}"], "skipping the welcome saves nothing and does not ask again")
reset = run("reset")
r = reset["reset ok"]
check(r[0] == "True" and r[2] == "0" and r[4] == "Dark", "reset erases records but keeps settings")
check("kat_tracker_before_reset" in reset["backup"][0], "reset saves a backup first")
check(reset["welcome after reset"][0] == "True", "welcome runs again after a reset")
print("\nALL WELCOME/RESET UI TESTS PASSED")
