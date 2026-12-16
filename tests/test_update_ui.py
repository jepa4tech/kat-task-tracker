"""Update screens in a real (offscreen) Kat window, against a pretend GitHub."""
import os, shutil, sys, tempfile, time
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
WORK = Path(tempfile.mkdtemp(prefix="kat_upd_ui_"))
for f in ROOT.glob("*.py"): shutil.copy(f, WORK / f.name)
shutil.copy(ROOT / "VERSION", WORK / "VERSION"); shutil.copytree(ROOT / "assets", WORK / "assets"); shutil.copytree(ROOT / "starter_db", WORK / "starter_db")
shutil.copy(ROOT / "starter_db" / "kat_tracker.db", WORK / "kat_tracker.db")
import sqlite3 as _sq; _c = _sq.connect(WORK / "kat_tracker.db"); _c.execute("INSERT OR REPLACE INTO settings(key,value) VALUES('welcome_done','1')"); _c.commit(); _c.close()
os.chdir(WORK); sys.path.insert(0, str(WORK)); sys.path.insert(0, str(ROOT / "tests"))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["KAT_OLLAMA_URL"] = "http://127.0.0.1:9"  # no AI needed here
import fake_github
current = (ROOT / "VERSION").read_text().strip()
major, minor, patch = (int(x) for x in current.split("."))
newer = f"{major}.{minor}.{patch + 1}"
pkgdir = Path(tempfile.mkdtemp())
pkgs = []
for name in (f"KAT-Setup-{newer}.exe", f"KAT-{newer}-mac.zip"):
    (pkgdir / name).write_bytes(b"x" * 1000); pkgs.append(pkgdir / name)
srv = fake_github.serve(0, newer, pkgs)
os.environ["KAT_UPDATE_API"] = f"http://127.0.0.1:{srv.server_address[1]}/repos/x/releases/latest"
sys.argv = ["kat_task_tracker.py"]
import kat_task_tracker as kt
import kat_updater
from PySide6.QtWidgets import QApplication, QMessageBox

app = QApplication.instance() or QApplication(sys.argv)
said, infos, warns, opened, offered = [], [], [], [], []
QMessageBox.information = staticmethod(lambda *a, **k: infos.append(a[2] if len(a) > 2 else ""))
QMessageBox.warning = staticmethod(lambda *a, **k: warns.append(a[2] if len(a) > 2 else ""))
CHOICE = ["Later"]
def fake_exec(box):
    offered.append(box.text())
    for b in box.buttons():
        if b.text() == CHOICE[0]: b.click(); break
    return 0
QMessageBox.exec = fake_exec
import webbrowser; webbrowser.open = lambda url, *a, **k: opened.append(url)
w = kt.KAT(); w.respond = lambda text, *a, **k: said.append(text)
for _ in range(20): app.processEvents(); time.sleep(0.02)


def check(cond, msg):
    if not cond: raise AssertionError(msg)
    print("PASS -", msg)


def wait_checked(user):
    w._check_for_updates(user=user)
    for _ in range(300):
        app.processEvents()
        if not w._update_busy: return
        time.sleep(0.02)
    raise AssertionError("update check did not finish")


sys_name = "Windows" if sys.platform == "win32" else "Darwin"
_orig_asset = kat_updater.asset_name_for
kat_updater.asset_name_for = lambda v, system=None: _orig_asset(v, system or sys_name)  # pretend to be Windows/Mac on Linux CI
offered.clear(); wait_checked(True)
check(offered and newer in offered[-1] and current in offered[-1], f"newer version is offered with both version numbers ({offered[-1] if offered else ''})")
check(w.update_status.text() == f"Version {newer} is available", "status line shows the new version")
CHOICE[0] = "Open download page"; offered.clear(); opened.clear(); wait_checked(True)
check(opened, "running from source offers the download page instead of self-installing")
CHOICE[0] = "Skip this version"; wait_checked(True)
check(w._setting("update_skipped_version") == newer, "'Skip this version' is remembered")
offered.clear(); wait_checked(False)
check(not offered, "the quiet start-up check does not ask again about a skipped version")
CHOICE[0] = "Later"; offered.clear(); wait_checked(True)
check(offered, "pressing Check for Updates still shows a skipped version")
srv.shutdown(); kat_updater.API = "http://127.0.0.1:9/nothing"; warns.clear(); wait_checked(True)
check(warns and "Couldn't check" in w.update_status.text(), "no internet: a clear message, nothing breaks")
up = fake_github.serve(0, current, pkgs); kat_updater.API = f"http://127.0.0.1:{up.server_address[1]}/repos/x/releases/latest"
infos.clear(); wait_checked(True)
check(any("latest version" in i for i in infos) and "Up to date" in w.update_status.text(), "already up to date is reported")
kt.UPDATED_TO = newer; said.clear(); w._announce_update_result()
check(said and newer in said[-1], "after an update Intoy says which version is now installed")
kt.UPDATED_TO = None; kt.UPDATE_FAILED = newer; warns.clear(); w._announce_update_result()
check(warns and "Nothing was lost" in warns[-1], "a failed update is explained and nothing is lost")
up.shutdown()
print("\nALL UPDATE SCREEN TESTS PASSED")
os._exit(0)
