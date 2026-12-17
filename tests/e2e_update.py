"""End-to-end update test on a real Windows PC or Mac (used by the 'Update test' workflow).
Installs version OLD, adds a task, then updates to NEW through a pretend GitHub:
  1) a forced failure must roll back to OLD and keep the data,
  2) a real update must install NEW and keep the data.
Usage: python tests/e2e_update.py OLD NEW OLD_INSTALLER_OR_APP NEW_PACKAGE"""
import os, shutil, sqlite3, subprocess, sys, tempfile, time
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests"))
import fake_github

OLD, NEW, OLD_PKG, NEW_PKG = sys.argv[1:5]
WIN = sys.platform == "win32"
TMP = Path(tempfile.mkdtemp(prefix="kat_e2e_"))


def check(cond, msg):
    if not cond: raise AssertionError(msg)
    print("PASS -", msg, flush=True)


if WIN:
    INSTALL = Path(os.environ["LOCALAPPDATA"]) / "Programs" / "KAT Task Tracker"
    EXE = INSTALL / "KAT Task Tracker.exe"
    DATA = Path(os.environ["LOCALAPPDATA"]) / "KAT Task Tracker"
    r = subprocess.run([OLD_PKG, "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART"]); check(r.returncode == 0 and EXE.exists(), f"installed {OLD}")
else:
    INSTALL = Path("/Applications/KAT Task Tracker.app")
    EXE = INSTALL / "Contents" / "MacOS" / "KAT Task Tracker"
    DATA = Path.home() / "Library" / "Application Support" / "KAT Task Tracker"
    shutil.rmtree(INSTALL, ignore_errors=True)
    subprocess.run(["ditto", OLD_PKG, str(INSTALL)], check=True); check(EXE.exists(), f"installed {OLD} into Applications")


def installed_version():
    for p in INSTALL.rglob("VERSION"):
        if p.is_file(): return p.read_text().strip()
    return "?"


def task_titles():
    c = sqlite3.connect(DATA / "kat_tracker.db"); rows = [r[0] for r in c.execute("SELECT title FROM tasks")]; c.close(); return rows


# Seed the user's data the way a real user would have it.
DATA.mkdir(parents=True, exist_ok=True)
shutil.copy(ROOT / "starter_db" / "kat_tracker.db", DATA / "kat_tracker.db")
c = sqlite3.connect(DATA / "kat_tracker.db")
c.execute("INSERT OR REPLACE INTO settings(key,value) VALUES('welcome_done','1')")
c.execute("INSERT INTO tasks(title,status,task_date,created_at) VALUES('Keep me through updates','Pending','2026-12-17','2026-12-17T08:00:00')")
c.commit(); c.close()
check(installed_version() == OLD, f"installed version reads {OLD}")

srv = fake_github.serve(0, NEW, [NEW_PKG])
api = f"http://127.0.0.1:{srv.server_address[1]}/repos/x/releases/latest"
log = DATA / "update.log"


def run_update(simulate_failure, result_file):
    env = dict(os.environ, KAT_UPDATE_API=api, KAT_UPDATE_RELAUNCH=f"--self-check={result_file}")
    env.pop("KAT_DATA_DIR", None)
    if simulate_failure: env["KAT_UPDATE_SIMULATE_FAILURE"] = "1"
    else: env.pop("KAT_UPDATE_SIMULATE_FAILURE", None)
    r = subprocess.run([str(EXE), "--update-now"], env=env, timeout=120)
    check(r.returncode == 0, f"Kat {OLD} found {NEW} and started the update (failure={simulate_failure})")
    for _ in range(360):  # helper waits for Kat to close, installs, then reopens Kat with --self-check
        if result_file.exists() and result_file.read_text().strip(): break
        time.sleep(1)
    print("--- update.log ---\n" + (log.read_text() if log.exists() else "(none)"), flush=True)
    helper_out = log.with_name("update_helper_output.txt")
    if helper_out.exists() and helper_out.read_bytes().strip(): print("--- helper output ---\n" + helper_out.read_text(errors="replace"), flush=True)
    return result_file.read_text().strip() if result_file.exists() else "(Kat did not reopen)"


rb = run_update(True, TMP / "rollback.txt")
check(rb == f"KAT {OLD} self-check: OK", f"forced failure rolls back and Kat reopens on {OLD} ({rb})")
check(installed_version() == OLD, "old version files are back in place")
check("Keep me through updates" in task_titles(), "data is untouched after the failed update")
check("restored" in log.read_text(), "the rollback is recorded in update.log")

up = run_update(False, TMP / "updated.txt")
check(up == f"KAT {NEW} self-check: OK", f"real update installs {NEW} and Kat reopens ({up})")
check(installed_version() == NEW, f"installed version now reads {NEW}")
check("Keep me through updates" in task_titles(), "tasks are kept through the update")
check(f"Installed {NEW}" in log.read_text(), "the update is recorded in update.log")
check(not Path(str(INSTALL) + ".update-backup").exists(), "the temporary backup is cleaned up")
if WIN:
    import winreg
    k = winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Uninstall\{6D1F3E7A-4B2C-4E8A-9C51-3A7B2D9E0F44}_is1")
    check(winreg.QueryValueEx(k, "DisplayVersion")[0] == NEW, f"Windows 'Installed apps' shows {NEW}")
srv.shutdown()
print(f"\nEND-TO-END UPDATE TEST PASSED ({'Windows' if WIN else 'Mac'}: {OLD} -> {NEW})")
