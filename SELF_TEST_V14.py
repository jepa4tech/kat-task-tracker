#!/usr/bin/env python3
"""Headless regression and V1.4 feature checks for KAT Task Tracker.

The GUI dependency is stubbed when PySide6 is unavailable. This suite validates
syntax, database migration, routing, adaptive learning, online fallback logic,
10M+ deterministic language coverage, and local-engine performance.
"""
from __future__ import annotations

import ast
import collections
import importlib
from pathlib import Path
import shutil
import sqlite3
import sys
import tempfile
import time
import types
import wave
import re
from datetime import date, datetime

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))


def install_pyside_stubs():
    try:
        import PySide6  # noqa: F401
        return
    except Exception:
        pass

    class Dummy:
        def __init__(self, *a, **k): pass
        def __call__(self, *a, **k): return Dummy()
        def __getattr__(self, name):
            if name in {"connect", "emit"}: return lambda *a, **k: None
            return Dummy()
        def __or__(self, other): return 0
        def __and__(self, other): return 0
        def __bool__(self): return False

    class DummySignal:
        def __init__(self, *a, **k): pass
        def connect(self, *a, **k): pass
        def emit(self, *a, **k): pass

    class DummyQt:
        def __getattr__(self, name): return 0

    pkg = types.ModuleType("PySide6")
    core = types.ModuleType("PySide6.QtCore")
    gui = types.ModuleType("PySide6.QtGui")
    widgets = types.ModuleType("PySide6.QtWidgets")
    core.Qt = DummyQt()
    for name in ["QDateTime", "QDate", "QTimer", "QRectF", "QPointF", "QSize"]: setattr(core, name, Dummy)
    core.Signal = DummySignal
    for name in ["QIcon", "QPixmap", "QPainter", "QColor", "QPen", "QPolygonF", "QFontDatabase"]: setattr(gui, name, Dummy)
    for name in [
        "QApplication", "QMainWindow", "QWidget", "QVBoxLayout", "QHBoxLayout", "QLabel", "QPushButton", "QFrame",
        "QLineEdit", "QComboBox", "QDateTimeEdit", "QDateEdit", "QTableWidget", "QTableWidgetItem", "QHeaderView",
        "QStackedWidget", "QDialog", "QDialogButtonBox", "QFormLayout", "QTextEdit", "QCheckBox", "QSystemTrayIcon",
        "QStyle", "QAbstractItemView", "QMessageBox", "QSpinBox", "QDoubleSpinBox", "QFileDialog", "QProgressBar",
        "QScrollArea", "QSizeGrip"
    ]: setattr(widgets, name, Dummy)
    sys.modules.update({"PySide6": pkg, "PySide6.QtCore": core, "PySide6.QtGui": gui, "PySide6.QtWidgets": widgets})


def check(cond, msg):
    if not cond:
        raise AssertionError(msg)
    print("PASS -", msg)


def main():
    install_pyside_stubs()
    kt = importlib.import_module("kat_task_tracker")
    from intoy_local_intelligence import IntoyLocalEngine

    src = (ROOT / "kat_task_tracker.py").read_text(encoding="utf-8")
    intel_src = (ROOT / "intoy_local_intelligence.py").read_text(encoding="utf-8")
    tree = ast.parse(src)
    ast.parse(intel_src)
    check(True, "AST parse / syntax")

    # Clean-code checks.
    for cls in [n for n in tree.body if isinstance(n, ast.ClassDef)]:
        methods = [n.name for n in cls.body if isinstance(n, ast.FunctionDef)]
        duplicates = [k for k, v in collections.Counter(methods).items() if v > 1]
        check(not duplicates, f"no duplicate methods in {cls.name}")
    version=(ROOT/"VERSION").read_text().strip()
    check(re.fullmatch(r"\d+\.\d+\.\d+",version) is not None and "APP_VERSION=_read_version()" in src and 'APP_EDITION="Adaptive Intelligence"' in src, f"version {version} comes from the VERSION file")
    check("ModernTitleBar" in src and "Qt.FramelessWindowHint" in src, "modern frameless title bar is implemented")
    check("self.mic.setFixedWidth(112)" in src and "self.wake_btn.setFixedWidth(128)" in src and "self.stop_btn.setFixedWidth(104)" in src,
          "maximized Intoy controls use fixed button widths")
    check("self.intoy_msg.setMaximumWidth" not in src and "self.cmd.setMaximumWidth(340)" in src,
          "maximized Intoy bar gives extra width to Intoy response text rather than button gaps")
    check("QWidget { color:%(text)s; font-size:%(font_size)spx;" in src,
          "child-widget backgrounds and global typography are theme-driven")
    check("interface_font_family" in src and "interface_text_contrast" in src and "Reset Typography" in src,
          "general appearance includes font family/size/weight/contrast controls")
    check('QFrame#dashTaskCard QLabel' in src and 'font-family:"Segoe UI"' in src,
          "Overview widgets keep their designed typography independent of global font settings")
    check('preview_theme=self.owner.set_theme.currentText()' in src,
          "Task Progress ring follows live theme preview for readable dark-mode percentage")
    check('QPushButton("Ask Intoy")' not in src, "redundant Ask Intoy button remains removed")
    check("ClickableDashboardCard" in src and "TaskProgressRing" in src and "dashTaskCard" in src,
          "modern clickable Overview cards and task-progress chart are implemented")
    check("make_nav_icon" in src and "settings_nav_kinds" in src, "modern vector-style navigation icons are implemented")
    check("max_results=3" in src and "_web_cache" in src and "_web_requires_synthesis" in src,
          "fast web path uses compact results, repeat-query cache and conditional Ollama synthesis")
    check('source_text=("\\nSources: "+" | ".join(source_names))' in src and "r['title']} — {r['url']}" not in src,
          "visible web-source footer uses site names only and hides raw URLs")
    bell_paths=[ROOT / "assets" / f"intoy_meeting_bell_{n}_10s.wav" for n in range(1,5)]
    check(all(x.exists() for x in bell_paths), "four selectable meeting bell assets are packaged")
    bell_durations=[]
    for bell_path in bell_paths:
        with wave.open(str(bell_path),"rb") as wf: bell_durations.append(wf.getnframes()/float(wf.getframerate()))
    check(all(9.8 <= x <= 10.2 for x in bell_durations), f"all meeting bells are approximately 10 seconds ({bell_durations})")
    check("meeting_notification_minutes" in src and "meeting_notification_sound" in src and "Final alert sound" in src,
          "meeting notification times and bell selection are editable")
    # The build packages starter_db/kat_tracker.db (made by MAKE_STARTER_DB.py), not your live database.
    starter_path=ROOT / "starter_db" / "kat_tracker.db"
    if not starter_path.exists(): starter_path=ROOT / "kat_tracker.db"
    starter=sqlite3.connect(starter_path)
    starter_counts={t:starter.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in ["tasks","meetings","reminders","activity_log","edit_history","intoy_memory","intoy_learned_expressions","default_task_templates","meeting_notification_log"]}
    starter.close()
    check(all(v==0 for v in starter_counts.values()), f"starter database is clean of previous-app/user operational data ({starter_counts})")

    # Theme engine.
    light = kt.build_qss("light", "Purple", "Arial", 14, "Medium", False)
    dark = kt.build_qss("dark", "Blue", "Tahoma", 15, "Semi-bold", True)
    check(light != dark and "#168eea" in dark, "theme/accent engine remains functional")
    check('font-family:"Arial"' in light and "font-size:14px" in light and 'font-family:"Tahoma"' in dark and "font-size:15px" in dark,
          "global typography settings are reflected in the generated QSS")
    check("windowTitleBar" in dark and "windowClose" in dark, "custom title bar is themed")

    # V1.4 local intelligence and 10M+ auditable grammar coverage.
    eng = IntoyLocalEngine()
    coverage = eng.verified_phrase_coverage()
    report = eng.coverage_self_check()
    check(coverage >= 10_000_000, f"verified grammar coverage reaches 10M+ ({coverage:,})")
    check(report["ok"], "coverage model integrity/probe self-check passes")
    check(eng.match("what is a task").kind == "response", "definition questions do not get misrouted as task queries")
    check(eng.match("show my tasks today").value == "query_task", "natural task query routes locally")
    check(eng.match("could you list my upcoming meetings this week for me").value == "query_meeting", "meeting query routes locally")
    check(eng.match("please remind me tomorrow").value == "create_reminder", "reminder creation routes locally")
    check(eng.match("open settings").value == "open_settings", "navigation routes locally")
    check(eng.match("take me to the dashboard").value == "open_overview", "Overview/dashboard navigation routes locally")
    check(eng.match("go to notification settings").value == "open_notification_settings", "notification-settings navigation routes locally")
    check(eng.match("open microphone settings").value == "open_audio_settings", "microphone-settings navigation routes locally")
    check(eng.match("navigate to system health").value == "open_system_health", "system-health navigation routes locally")
    check(eng.match("cancel my meeting with Jep").value == "delete_meeting", "meeting delete/cancel routes locally")
    check(eng.match("delete my reminder call supplier").value == "delete_reminder", "reminder delete routes locally")
    check(eng.match("remove my task payroll").value == "delete_task", "task delete routes locally")
    check(eng.match("done with my task payroll").value == "complete_task", "done/complete task wording routes locally")
    check(eng.match("calculate 2 + 5 * 3").value.endswith("17."), "safe local calculator remains correct")
    check(eng.extract_stable_fact("My name is Juan")[:2] == ("name", "Juan"), "stable name memory stores a clean key/value")
    check(eng.extract_stable_fact("My address is Quezon City Philippines")[:2] == ("address", "Quezon City Philippines"), "stable address memory stores the value without sentence filler")
    check(eng.extract_stable_fact("My birthday is January 15 1990")[:2] == ("birthday", "January 15 1990"), "stable birthday memory stores the value without sentence filler")
    check(eng.match("explain quantum field theory in detail") is None, "complex unknown requests still reach AI fallback")

    # Performance: millions of represented variations must not mean scanning a giant phrase list.
    probes = ["show my tasks today", "list my upcoming meetings", "tell me my pending reminders", "what is ram", "calculate 2 + 5 * 3", "open settings"]
    loops = 30_000
    t0 = time.perf_counter()
    for i in range(loops): eng.match(probes[i % len(probes)])
    elapsed = time.perf_counter() - t0
    check(elapsed < 2.5, f"local router performance remains fast ({loops:,} matches in {elapsed:.3f}s)")

    # Use an isolated copy of the carried-forward database for migration safety.
    with tempfile.TemporaryDirectory() as td:
        dbpath = Path(td) / "kat_test.db"
        shutil.copy2(ROOT / "kat_tracker.db" if (ROOT / "kat_tracker.db").exists() else ROOT / "starter_db" / "kat_tracker.db", dbpath)
        obj = kt.KAT.__new__(kt.KAT)
        obj.db = sqlite3.connect(dbpath)
        obj.db.row_factory = sqlite3.Row
        obj.init_db()
        check(obj.db.execute("PRAGMA integrity_check").fetchone()[0].lower() == "ok", "SQLite migration keeps database integrity")
        tables = {r[0] for r in obj.db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        check("intoy_learned_expressions" in tables, "adaptive-learning table migrates additively")
        check("meeting_notification_log" in tables, "persistent meeting-notification log migrates additively")
        settings = {r[0]: r[1] for r in obj.db.execute("SELECT key,value FROM settings")}
        check(settings.get("adaptive_learning") == "on", "adaptive learning defaults to enabled")
        check(settings.get("interface_font_family")=="Segoe UI" and settings.get("interface_font_size")=="13" and settings.get("interface_text_contrast")=="Standard",
              "typography defaults migrate safely")
        check(settings.get("data_baseline_epoch")==kt.DATA_BASELINE_EPOCH, "clean-data baseline epoch is recorded")
        check(settings.get("meeting_voice_notifications") == "on" and settings.get("meeting_bell_5min") == "on",
              "meeting voice countdown and final-warning bell default to enabled")
        check(settings.get("meeting_notification_minutes")=="30,20,10,5" and settings.get("meeting_notification_sound")=="Bell 1",
              "editable meeting countdown and sound defaults migrate safely")
        check(kt.parse_notification_minutes("60, 30, 15, 5") == [60,30,15,5] and kt.parse_notification_minutes("5,5,0,2000,10")==[10,5],
              "editable notification-minute parser normalizes, de-duplicates and bounds values")
        check(obj._meeting_threshold_for_minutes(29.5,[60,30,15,5])==30 and obj._meeting_threshold_for_minutes(14.5,[60,30,15,5])==15 and obj._meeting_threshold_for_minutes(4.5,[60,30,15,5])==5,
              "meeting countdown maps correctly to custom warning bands")
        check(obj._meeting_threshold_for_minutes(61,[60,30,15,5]) is None and obj._meeting_threshold_for_minutes(0,[60,30,15,5]) is None,
              "meeting countdown does not fire outside the configured pre-meeting window")
        obj._mark_meeting_notification(77,10)
        check(obj._meeting_notification_fired(77,10), "meeting countdown persistence prevents duplicate interval alerts")
        meeting_cols={r[1] for r in obj.db.execute("PRAGMA table_info(meetings)").fetchall()}
        check({"notification_minutes","notification_sound"}.issubset(meeting_cols), "meetings support per-record notification time/sound overrides")
        test_meeting=obj.db.execute("INSERT INTO meetings(title,priority,meeting_at,participants,notes,status,created_at,completed_at,modified_at,notification_minutes,notification_sound) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
            ("Notify Test","Normal","2026-10-06T15:00","","","Scheduled",datetime.now().isoformat(timespec="seconds"),None,None,"45,12,3","Bell 3")).lastrowid
        row=obj.db.execute("SELECT * FROM meetings WHERE id=?",(test_meeting,)).fetchone()
        check(obj._meeting_notification_minutes(row)==[45,12,3] and obj._meeting_notification_sound(row)=="Bell 3",
              "per-meeting notification overrides supersede global defaults")
        obj.db.execute("DELETE FROM meetings WHERE id=?",(test_meeting,)); obj.db.commit()
        obj._last_navigation_context="settings"
        check(obj._navigation_intent("microphone")=="open_audio_settings" and obj._navigation_intent("go to notifications")=="open_notification_settings",
              "Intoy understands direct and contextual KAT UI navigation")
        check(obj._navigation_intent("take me to tasks")=="open_tasks", "explicit page-navigation wording opens the requested KAT module")
        check(obj._navigation_intent("show me my tasks") is None and obj._quick_intent("show me my tasks")=="query_task",
              "task-list questions remain queries instead of being stolen by navigation routing")

        # Memory normalization: legacy sentence-shaped facts are migrated to clean fields/values.
        now_norm=datetime.now().isoformat(timespec="seconds")
        obj.db.execute("DELETE FROM intoy_memory")
        obj.db.execute("INSERT INTO intoy_memory(memory_key,memory_value,category,source,created_at,updated_at) VALUES(?,?,?,?,?,?)",("my name","My name is Juan Dela Cruz","Person","Legacy",now_norm,now_norm))
        obj.db.execute("INSERT INTO intoy_memory(memory_key,memory_value,category,source,created_at,updated_at) VALUES(?,?,?,?,?,?)",("my address","My address is Quezon City Philippines","Person","Legacy",now_norm,now_norm))
        obj.db.execute("INSERT INTO intoy_memory(memory_key,memory_value,category,source,created_at,updated_at) VALUES(?,?,?,?,?,?)",("my birthday","My birthday is January 15 1990","Person","Legacy",now_norm,now_norm)); obj.db.commit()
        obj._normalize_existing_memory_rows(); obj.db.commit()
        normalized={r["memory_key"]:(r["memory_value"],r["category"]) for r in obj.db.execute("SELECT * FROM intoy_memory").fetchall()}
        check(normalized.get("name")==("Juan Dela Cruz","Personal") and normalized.get("address")==("Quezon City Philippines","Personal") and normalized.get("birthday")==("January 15 1990","Personal"),
              "legacy 'my ... is ...' memories migrate to clean key/value records")
        obj._runtime_memory_enabled="on"
        obj._save_memory_statement("My name is Juan","Self test update")
        name_rows=obj.db.execute("SELECT * FROM intoy_memory WHERE memory_key='name'").fetchall()
        check(len(name_rows)==1 and name_rows[0]["memory_value"]=="Juan", "memory updates replace the existing canonical key instead of creating duplicates")

        # Strict active-database truth: old memory/history must never become current KAT records.
        obj.respond=lambda text,*a,**k: setattr(obj,"_test_response",text)
        obj.log_intoy=lambda *a,**k: None
        obj.refresh_all=lambda: None
        for table in ["tasks","meetings","reminders","intoy_memory"]: obj.db.execute(f"DELETE FROM {table}")
        test_now=datetime.now().isoformat(timespec="seconds")
        yesterday=(datetime.now().date()-__import__('datetime').timedelta(days=1)).isoformat()
        obj.db.execute("INSERT INTO intoy_memory(memory_key,memory_value,category,source,created_at,updated_at) VALUES(?,?,?,?,?,?)",
                       ("old meeting","Meeting with John was rescheduled to October 11th","General","Old app",test_now,test_now))
        obj.db.commit()
        check(obj._is_kat_schedule_query("what did I have yesterday?"), "generic personal schedule question is recognized as a current-database query")
        obj._query_kat_schedule("what did I have yesterday?")
        check("John" not in obj._test_response and "no tasks, meetings, or reminders" in obj._test_response,
              "old Intoy memory cannot leak into an empty current KAT schedule")
        current_mid=obj.db.execute("INSERT INTO meetings(title,priority,meeting_at,participants,notes,status,created_at,completed_at,modified_at) VALUES(?,?,?,?,?,?,?,?,?)",
            ("Current DB Review","Normal",yesterday+"T15:00","Jeff","","Held",test_now,test_now,test_now)).lastrowid
        obj.db.commit(); obj._query_kat_schedule("what did I have yesterday?")
        check("Current DB Review" in obj._test_response and "John" not in obj._test_response,
              "schedule answer reports only records that exist in the active database")
        check("KAT operational truth rule" in obj._system_context("- old meeting: John"),
              "Ollama system context carries the active-database truth rule as defense in depth")

        # Existing installed RC databases are wiped exactly once for Jep's requested clean V1.4 baseline.
        obj.db.execute("DELETE FROM settings WHERE key='data_baseline_epoch'")
        obj.db.execute("INSERT INTO tasks(title,task_type,due_at,notes,status,created_at,completed_at,participants,recurrence,task_date,task_source,template_id,accomplishment,entered_at,modified_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            ("Old App Task","Normal",yesterday+"T09:00","","Pending",test_now,None,"","Once",yesterday,"Assigned",None,"",test_now,None))
        obj.db.execute("INSERT INTO meetings(title,priority,meeting_at,participants,notes,status,created_at,completed_at,modified_at) VALUES(?,?,?,?,?,?,?,?,?)",
            ("Old App Meeting","Normal",yesterday+"T10:00","John","","Scheduled",test_now,None,None))
        obj.db.commit(); obj.init_db()
        check(obj.db.execute("SELECT COUNT(*) FROM tasks").fetchone()[0]==0 and obj.db.execute("SELECT COUNT(*) FROM meetings").fetchone()[0]==0 and obj.db.execute("SELECT COUNT(*) FROM intoy_memory").fetchone()[0]==0,
              "missing baseline epoch triggers one-time cleanup of previous-app operational/memory data")
        check(obj._setting("data_baseline_epoch","")==kt.DATA_BASELINE_EPOCH, "one-time cleanup records the new baseline epoch")
        keep_id=obj.db.execute("INSERT INTO tasks(title,task_type,due_at,notes,status,created_at,completed_at,participants,recurrence,task_date,task_source,template_id,accomplishment,entered_at,modified_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            ("Keep After Restart","Normal",datetime.now().date().isoformat()+"T09:00","","Pending",test_now,None,"","Once",datetime.now().date().isoformat(),"Assigned",None,"",test_now,None)).lastrowid
        obj.db.commit(); obj.init_db()
        check(obj.db.execute("SELECT 1 FROM tasks WHERE id=?",(keep_id,)).fetchone() is not None,
              "clean-data migration is one-time and preserves records created in the new build")
        # RC8 normalization is non-destructive on an already-clean RC6/RC7 database.
        legacy_mem_now=datetime.now().isoformat(timespec="seconds")
        obj.db.execute("INSERT INTO intoy_memory(memory_key,memory_value,category,source,created_at,updated_at) VALUES(?,?,?,?,?,?)",
            ("my address","My address is Test City","Person","RC7",legacy_mem_now,legacy_mem_now)); obj.db.commit(); obj.init_db()
        preserved_task=obj.db.execute("SELECT 1 FROM tasks WHERE id=?",(keep_id,)).fetchone()
        migrated_mem=obj._memory_by_key("my address")
        check(preserved_task is not None and migrated_mem and migrated_mem["memory_key"]=="address" and migrated_mem["memory_value"]=="Test City",
              "RC8 upgrades existing RC7 data in place: operational rows survive while legacy memory formatting is normalized")
        obj.db.execute("DELETE FROM intoy_memory WHERE memory_key='address'"); obj.db.commit()

        # Default Task regression.
        obj.db.execute("DELETE FROM tasks")
        obj.db.execute("DELETE FROM default_task_templates")
        obj.db.commit()
        now = datetime.now().isoformat(timespec="seconds")
        obj.db.execute("INSERT INTO default_task_templates(title,details,days,active,created_at) VALUES(?,?,?,?,?)", ("Check payroll", "", "0,1,2,3,4", 1, now))
        daily = obj.db.execute("INSERT INTO default_task_templates(title,details,days,active,created_at) VALUES(?,?,?,?,?)", ("Open office", "", "0,1,2,3,4,5,6", 1, now)).lastrowid
        obj.db.commit()
        obj.ensure_default_tasks(date(2026, 10, 4))
        sunday = obj.db.execute("SELECT * FROM tasks WHERE task_date='2026-10-04'").fetchall()
        check(len(sunday) == 1 and sunday[0]["template_id"] == daily, "weekday Default Task rules remain correct")
        obj.ensure_default_tasks(date(2026, 10, 5)); obj.ensure_default_tasks(date(2026, 10, 5))
        monday = obj.db.execute("SELECT * FROM tasks WHERE task_date='2026-10-05'").fetchall()
        check(len(monday) == 2, "Default Task materialization remains idempotent")

        # Deterministic route protections.
        obj._last_context_kind = None
        check(obj._quick_intent("create a meeting with Jeff tomorrow at 3 pm") == "create_meeting", "meeting creation safety routing preserved")
        check(obj._quick_intent("add a task check payroll") == "create_task", "task creation routing preserved")
        check(obj._quick_intent("remind me to call Jeff tomorrow") == "create_reminder", "reminder creation routing preserved")
        check(obj._quick_intent("cancel my meeting with Jep") == "delete_meeting", "meeting cancel command routes to confirmed deletion workflow")
        check(obj._quick_intent("delete my task payroll") == "delete_task", "task delete command routes locally")
        check(obj._quick_intent("done with my task payroll") == "complete_task", "done command routes to task completion workflow")
        obj._last_context_kind = "task"
        check(obj._quick_intent("done") == "complete_task", "bare done after task context is an action, not completed-task query")
        check(obj._quick_intent("task done") == "complete_task", "task done after task context is an action")
        check(obj._quick_intent("complete the task") == "complete_task", "complete the task after task context is an action")
        check(obj._quick_intent("show my completed tasks") == "query_task", "explicit completed-task request remains a query")
        obj._last_context_kind = None
        check(obj._is_stop_command("Stop Intoy") and obj._is_stop_command("stop now"), "Stop Intoy remains high-priority")

        # Adaptive-learning safety and persistence.
        obj.local_intelligence = eng
        obj._runtime_adaptive_learning = "on"
        obj._write_debug = lambda *a, **k: None
        obj._learned_intents = {}
        obj._reload_learned_cache()
        check(obj._learn_expression("Anything on my work list for today?", "query_task", confidence=.96), "safe high-confidence query can be learned")
        check(obj._learned_intent("Anything on my work list for today?") == "query_task", "learned expression is recalled locally")
        check(not obj._learn_expression("create task transfer money", "create_task", confidence=.99), "destructive/creation wording is not auto-learned")
        learned = obj.db.execute("SELECT COUNT(*) FROM intoy_learned_expressions WHERE enabled=1").fetchone()[0]
        check(learned == 1, "adaptive-learning table contains only the safe learned expression")

        # Online Intelligence behavior independent of Ollama availability.
        obj._runtime_web_enabled = "on"
        check(obj._should_web_search("what is the latest Python version?", None), "fresh/latest questions trigger Online Intelligence")
        check(obj._should_web_search("search online for iPhone 18 Pro Max", None), "explicit search-online request always triggers Online Intelligence")
        check(obj._is_bare_web_command("search online") and obj._is_bare_web_command("look it up online"), "bare search-online follow-up commands are recognized")
        check(obj._should_web_search("is iPhone 18 Pro Max real?", None), "newer iPhone generations are web-grounded automatically")
        check(obj._clean_web_query("Search online for iPhone 18 Pro Max") == "iPhone 18 Pro Max", "browse instructions are removed from the search query")
        phone_web=[{"title":"iPhone 18 Pro and iPhone 18 Pro Max - Apple","url":"https://www.apple.com/iphone-18-pro/","snippet":"iPhone 18 Pro Max is available now."}]
        check(obj._web_answer_conflicts("iPhone 18 Pro Max", "That phone does not exist.", phone_web), "stale nonexistence answer is blocked when web evidence confirms the product")
        check(obj._web_site_name("https://www.apple.com/iphone-18-pro/","Apple") == "Apple", "web result URL is converted to a clean site name")
        web = [{"title": "Python release", "url": "https://www.python.org/downloads/", "snippet": "A current release result."}]
        fallback = obj._web_fallback_answer("latest Python", web)
        check(fallback and "found online" in fallback and "Python.org:" in fallback and "http" not in fallback, "web answer keeps content/site name while hiding raw URLs")
        check("https://" not in obj._strip_web_urls("Apple: current info https://www.apple.com/test"), "URL sanitizer removes raw web links from answer text")
        check(not obj._web_requires_synthesis("what is the latest Python version?") and obj._web_requires_synthesis("compare the latest Python versions and explain the differences"),
              "simple web lookups bypass Ollama while comparisons/explanations keep synthesis")

        # Repeat-query cache avoids another network lookup for the same question.
        fake_calls={"n":0}
        fake_ddgs=types.ModuleType("ddgs")
        class FakeDDGS:
            def text(self,query,max_results=3):
                fake_calls["n"]+=1
                return [{"title":"Python downloads","href":"https://www.python.org/downloads/","body":"Current Python release."}]
        fake_ddgs.DDGS=FakeDDGS
        old_ddgs=sys.modules.get("ddgs")
        sys.modules["ddgs"]=fake_ddgs
        obj._web_cache={}
        first=obj._web_search("latest Python version")
        second=obj._web_search("latest Python version")
        check(fake_calls["n"]==1 and first==second and first[0].get("site")=="Python.org", "repeat web query uses the short cache instead of a second network search")
        if old_ddgs is None: sys.modules.pop("ddgs",None)
        else: sys.modules["ddgs"]=old_ddgs

        # Simple online lookups use the fast snippet path and must not wait for Ollama.
        class CaptureSignal:
            def __init__(self): self.items=[]
            def emit(self,item): self.items.append(item)
        captured=CaptureSignal(); obj.ai_done=captured
        obj._runtime_intoy_ai="on"; obj._runtime_intoy_model="llama3.2:3b"; obj._runtime_ollama_keep_alive="30m"
        obj._web_search=lambda query: [{"title":"Python downloads","url":"https://www.python.org/downloads/","snippet":"Python has a current release available.","site":"Python.org"}]
        obj._ollama_chat=lambda *a, **k: (_ for _ in ()).throw(AssertionError("simple current lookup should not call Ollama"))
        obj._ai_worker(98,"what is the latest Python version?",[],"",True)
        fast_web=captured.items[-1]
        check(fast_web.get("web_required") and "Python.org:" in (fast_web.get("answer") or "") and "http" not in (fast_web.get("answer") or ""),
              "simple forced/current web lookup returns directly from live results without Ollama or URLs")

        # A required/explicit web request must never silently fall back to stale
        # Ollama knowledge when the live lookup fails.
        captured=CaptureSignal(); obj.ai_done=captured
        obj._web_search=lambda query: []
        obj._ollama_chat=lambda *a, **k: (_ for _ in ()).throw(AssertionError("Ollama must not answer when required web lookup fails"))
        obj._ai_worker(99,"search online for iPhone 18 Pro Max",[],"",True)
        failed_web=captured.items[-1]
        check(failed_web.get("web_required") and "won't guess" in (failed_web.get("answer") or ""), "failed forced-web lookup blocks stale Ollama fallback")

        # End-to-end router priority: explicit/current public questions reach web
        # before broad local lexical matching, while personal questions do not.
        launches=[]
        obj._launch_ai_job=lambda request,force_web=False: launches.append((request,force_web))
        obj._pending_intoy=None; obj._last_user_request="iPhone 18 Pro Max"
        obj.process_intoy_command("search online")
        check(launches[-1]==("iPhone 18 Pro Max",True), "bare 'search online' reuses the previous question and forces live web")
        obj.process_intoy_command("what is the latest task management software?")
        check(launches[-1]==("what is the latest task management software?",True), "current non-KAT question reaches web before broad task-word matching")
        before_launches=len(launches); obj.process_intoy_command("what did I have yesterday?")
        check(len(launches)==before_launches and "Based only on the current KAT database" in obj._test_response,
              "generic schedule questions are answered from SQLite before web/Ollama routing")

        # Personal questions are memory-first and ask the user when unknown.
        obj.respond=lambda text,*a,**k: setattr(obj,"_test_response",text)
        obj.refresh_all=lambda: None
        obj.log_intoy=lambda *a,**k: None
        obj._runtime_memory_enabled="on"
        obj._pending_intoy=None; obj._last_task_results=[]; obj._last_context_kind=None
        obj.db.execute("DELETE FROM intoy_memory WHERE lower(memory_key)='my address'"); obj.db.commit()
        check(obj._personal_question_key("where do I live?")=="my address", "personal address question is detected before web/Ollama")
        check(obj._personal_question_key("where was I born?")=="my birthplace" and obj._personal_question_key("what school did I attend?")=="my school",
              "additional biographical questions remain memory-first instead of web/Ollama")
        check(obj._personal_question_key("how many children do I have?")=="children",
              "personal family-count questions are handled as memory/profile questions")
        launches.clear(); obj._last_user_request=""
        obj.process_intoy_command("where do I live?")
        check(not launches and obj._pending_intoy and obj._pending_intoy.get("type")=="personal_fact_answer", "personal question is intercepted before any online/AI launch")
        obj._pending_intoy=None
        launches.clear(); obj.process_intoy_command("search online for my address")
        check(not launches and obj._pending_intoy and obj._pending_intoy.get("type")=="personal_fact_answer", "explicit web wording cannot bypass the private personal-information guard")
        obj._pending_intoy=None; obj._last_user_request="where do I live?"; launches.clear()
        obj.process_intoy_command("search online")
        check(not launches and obj._pending_intoy and obj._pending_intoy.get("type")=="personal_fact_answer", "bare web follow-up does not reuse a private personal question for public search")
        obj._pending_intoy=None
        obj._handle_personal_question("where do I live?","my address")
        check(obj._pending_intoy and obj._pending_intoy.get("type")=="personal_fact_answer" and "saved yet" in obj._test_response,
              "unknown personal fact asks the user directly instead of searching online")
        obj._handle_intoy_context("Sample City")
        addr=obj._memory_by_key("my address")
        check(addr is not None and "Sample City" in addr["memory_value"], "personal follow-up can be saved locally after the user answers")

        # Find -> confirm -> execute protection for delete/cancel commands.
        obj.db.execute("DELETE FROM meetings"); obj.db.commit()
        mid=obj.db.execute("INSERT INTO meetings(title,priority,meeting_at,participants,notes,status,created_at,completed_at,modified_at) VALUES(?,?,?,?,?,?,?,?,?)",
            ("Project Review","Normal","2026-10-06T15:00","Jep","","Scheduled",now,None,None)).lastrowid
        obj.db.commit(); obj._pending_intoy=None
        obj._begin_record_action("delete","meeting","cancel my meeting with Jep")
        check(obj._pending_intoy and obj._pending_intoy.get("type")=="confirm_record_action" and obj.db.execute("SELECT 1 FROM meetings WHERE id=?",(mid,)).fetchone(),
              "meeting cancel finds the exact record and waits for confirmation")
        obj._handle_intoy_context("yes")
        check(obj.db.execute("SELECT 1 FROM meetings WHERE id=?",(mid,)).fetchone() is None, "confirmed meeting delete executes only after yes")

        # Generated Default Tasks are protected from delete-by-voice because the
        # active template would otherwise recreate the row.
        obj.db.execute("DELETE FROM tasks"); obj.db.execute("DELETE FROM default_task_templates"); obj.db.commit()
        default_tid=obj.db.execute("INSERT INTO tasks(title,task_type,due_at,notes,status,created_at,completed_at,participants,recurrence,task_date,task_source,template_id,accomplishment,entered_at,modified_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            ("Open office","Normal","2026-10-04T09:00","","Pending",now,None,"","Once","2026-10-04","Default",123,"",now,None)).lastrowid
        obj.db.commit(); obj._pending_intoy=None
        obj._begin_record_action("delete","task","delete my task open office")
        check(obj._pending_intoy is None and obj.db.execute("SELECT 1 FROM tasks WHERE id=?",(default_tid,)).fetchone() is not None and "Default Task Settings" in obj._test_response,
              "Default Task-generated daily duty is protected from voice deletion")

        # Task completion also requires confirmation before accomplishment/status update.
        obj.db.execute("DELETE FROM tasks"); obj.db.commit()
        tid=obj.db.execute("INSERT INTO tasks(title,task_type,due_at,notes,status,created_at,completed_at,participants,recurrence,task_date,task_source,template_id,accomplishment,entered_at,modified_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            ("Prepare audit report","Normal","2026-10-04T09:00","","Pending",now,None,"","Once","2026-10-04","Assigned",None,"",now,None)).lastrowid
        obj.db.commit(); obj._pending_intoy=None
        obj._begin_record_action("complete","task","complete my task prepare audit report")
        check(obj._pending_intoy and obj._pending_intoy.get("type")=="confirm_record_action" and obj.db.execute("SELECT status FROM tasks WHERE id=?",(tid,)).fetchone()[0]=="Pending",
              "task completion finds the task and waits for confirmation")
        obj._handle_intoy_context("yes")
        check(obj._pending_intoy and obj._pending_intoy.get("type")=="task_accomplishment" and obj.db.execute("SELECT status FROM tasks WHERE id=?",(tid,)).fetchone()[0]=="Pending",
              "confirmed completion asks for accomplishment before changing status")
        obj._handle_intoy_context("Finished and checked all report sections")
        completed=obj.db.execute("SELECT status,accomplishment FROM tasks WHERE id=?",(tid,)).fetchone()
        check(completed[0]=="Completed" and "Finished and checked" in completed[1], "task is completed only after confirmation and accomplishment")

        # Memory regression.
        obj._runtime_memory_enabled = "on"
        obj._save_memory_statement("My name is Juan", "Self test")
        name = obj._memory_by_key("my name")
        check(name is not None and name["memory_key"]=="name" and name["memory_value"]=="Juan", "long-term memory persistence remains normalized and intact")
        obj.db.close()

    print("\nALL V1.4 HEADLESS CORE TESTS PASSED")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
