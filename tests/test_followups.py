"""Follow-up questions ('how about tomorrow?') reuse the last task/meeting/reminder question."""
import sqlite3, sys, tempfile, shutil, time
from datetime import datetime, timedelta
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import SELF_TEST_V14 as st
st.install_pyside_stubs()
import kat_task_tracker as kt

def check(cond, msg):
    if not cond: raise AssertionError(msg)
    print("PASS -", msg)

td = Path(tempfile.mkdtemp()); shutil.copy(ROOT / "starter_db" / "kat_tracker.db", td / "t.db")
o = kt.KAT.__new__(kt.KAT)
o.db = sqlite3.connect(td / "t.db"); o.db.row_factory = sqlite3.Row; o.init_db(); o._reload_runtime_settings()
said = []; web = []
o.respond = lambda text, *a, **k: said.append(text)
o._launch_ai_job = lambda raw, force_web=False: (web.append(raw), setattr(o, "_last_query", None))
o.ensure_default_tasks = lambda *a, **k: None
o.log_intoy = lambda *a, **k: None; o._write_debug = lambda *a, **k: None
o._last_context_kind = None; o._last_task_results = []; o._pending_intoy = None; o._last_query = None; o._conversation = []
o._runtime_web_enabled = "on"; o._runtime_intoy_ai = "on"
today = datetime.now().date(); tomorrow = today + timedelta(days=1)
fri = today + timedelta(days=(4 - today.weekday()) % 7 or 7)
now = datetime.now().isoformat(timespec="seconds")
o.db.execute("INSERT INTO tasks(title,status,task_date,created_at) VALUES('Prepare payroll','Pending',?,?)", (tomorrow.isoformat(), now))
o.db.execute("INSERT INTO tasks(title,status,task_date,created_at) VALUES('Clean desk','Pending',?,?)", (fri.isoformat(), now))
o.db.execute("INSERT INTO meetings(title,priority,meeting_at,participants,status,created_at) VALUES('Sync','Normal',?,'Nicole','Scheduled',?)", (tomorrow.isoformat() + "T15:00", now))
o.db.commit()

def ask(text):
    said.clear(); web.clear(); o.process_intoy_command(text); return said[-1] if said else ("WEB: " + web[-1] if web else "")

r = ask("do I have task for today"); check("don't have any" in r, f"no tasks today ({r})")
r = ask("how about tomorrow?"); check("Prepare payroll" in r and not web, f"'how about tomorrow?' answers tomorrow's tasks, no web search ({r})")
r = ask("and meetings?"); check("Sync" in r and not web, f"'and meetings?' switches to meetings, keeping the date ({r})")
r = ask("what about friday"); check("matching meeting" in r and (("Sync" in r) == (fri == tomorrow)) and not web, f"'what about friday' keeps meetings and moves to Friday ({r})")
ask("do I have task for today"); r = ask("what about friday"); check("Clean desk" in r and not web, f"'what about friday' uses the weekday ({r})")
ask("do I have task for today"); r = ask("tomorrow?"); check("Prepare payroll" in r, f"bare 'tomorrow?' works as a follow-up ({r})")
ask("do I have task for today"); r = ask("how about next week"); check("matching task" in r and not web, f"'how about next week' stays a task question ({r})")
ask("do I have task for today"); r = ask("how about japan"); check(bool(web), "unrelated follow-ups ('how about japan') are not hijacked")
r = ask("how about tomorrow"); check(bool(web), "after a general question, follow-up memory is cleared")
ask("what do I have today"); r = ask("how about tomorrow"); check("Prepare payroll" in r and "Sync" in r, f"schedule follow-up covers tasks and meetings ({r})")
o._last_query["at"] = time.time() - 3600; r = ask("how about tomorrow"); check(bool(web), "follow-up memory expires after 10 minutes")
r = ask("do I have tasks on friday"); check(("Clean desk" in r) or fri == tomorrow, f"weekday questions work directly ({r})")
print("\nALL FOLLOW-UP TESTS PASSED")
