"""One welcome/reset scenario in a real (offscreen) Kat window. Run via tests/test_welcome_ui.py."""
import os, sys, json, threading, http.server, sqlite3, shutil, glob, tempfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
WORK=Path(tempfile.mkdtemp(prefix="kat_ui_"))
for name in os.listdir(ROOT):
    src=ROOT/name
    if src.suffix==".py": shutil.copy(src,WORK/name)
shutil.copytree(ROOT/"assets",WORK/"assets"); shutil.copytree(ROOT/"starter_db",WORK/"starter_db")
os.chdir(WORK); sys.path.insert(0,str(WORK))
class H(http.server.BaseHTTPRequestHandler):
    def log_message(self,*a): pass
    def do_GET(self):
        b=json.dumps({"version":"x"} if self.path=="/api/version" else {"models":[]}).encode(); self.send_response(200); self.send_header("Content-Length",str(len(b))); self.end_headers(); self.wfile.write(b)
srv=http.server.ThreadingHTTPServer(("127.0.0.1",0),H); threading.Thread(target=srv.serve_forever,daemon=True).start()
os.environ["KAT_OLLAMA_URL"]=f"http://127.0.0.1:{srv.server_address[1]}"
mode=sys.argv[1]; sys.argv=["kat_task_tracker.py"]
db=Path("kat_tracker.db"); db.unlink(missing_ok=True); shutil.copy("starter_db/kat_tracker.db",db)
if mode=="existing":
    c=sqlite3.connect(db); c.execute("INSERT INTO tasks(title,status,task_date) VALUES('old task','Pending','2026-12-17')"); c.commit(); c.close()
import kat_task_tracker as kt, kat_welcome
from PySide6.QtWidgets import QApplication, QMessageBox, QInputDialog
from PySide6.QtCore import QTimer
app=QApplication.instance() or QApplication(sys.argv)
QMessageBox.question=staticmethod(lambda *a,**k: QMessageBox.Yes); QMessageBox.information=staticmethod(lambda *a,**k: None)
QMessageBox.warning=staticmethod(lambda *a,**k: QMessageBox.Yes); QInputDialog.getText=staticmethod(lambda *a,**k: ("RESET",True))
out=[]; seen=[]
def drive():
    d=app.activeModalWidget()
    if isinstance(d,kat_welcome.WelcomeDialog):
        seen.append(d.PAGES[d.stack.currentIndex()])
        if mode=="skip": d._skip_all(); return
        d._next()  # welcome -> about
        out.append(("next disabled without name", not d.next_btn.isEnabled()))
        d.name_edit.setText("Maria Santos"); d.bday_check.setChecked(True); d.bday_edit.setDate(kt.QDate(1992,3,7))
        d._next(); d._next(); d._next()   # about -> mic -> ai -> done
        out.append(("done page", d.PAGES[d.stack.currentIndex()], "Maria" in d.done_text.text()))
        d._next(); return
    QTimer.singleShot(200,drive)
w=kt.KAT(); w.show()
QTimer.singleShot(300,drive)
def check():
    mem={r["memory_key"]:r["memory_value"] for r in w.db.execute("SELECT * FROM intoy_memory")}
    out.append(("welcome seen", bool(seen))); out.append(("memory", mem)); out.append(("welcome_done", w._setting("welcome_done")))
    out.append(("tasks", w.db.execute("select count(*) from tasks").fetchone()[0]))
    out.append(("intoy says", w.intoy_msg.toPlainText() if hasattr(w.intoy_msg,"toPlainText") else w.intoy_msg.text()))
    if mode=="reset":
        w.db.execute("INSERT INTO tasks(title,status,task_date) VALUES('to erase','Pending','2026-12-17')"); w.db.commit()
        seen.clear(); QTimer.singleShot(300,drive)
        ok=w._reset_all_data()
        out.append(("reset ok",ok,"tasks after",w.db.execute("select count(*) from tasks").fetchone()[0],"theme kept",w._setting("appearance_theme")))
        out.append(("backup", [Path(p).name.split("_2")[0] for p in glob.glob(str(kt.DATA_DIR/"backups"/"*before_reset*"))]))
        out.append(("welcome after reset", bool(seen), {r["memory_key"]:r["memory_value"] for r in w.db.execute("SELECT * FROM intoy_memory")}))
    app.quit()
QTimer.singleShot(4000 if mode!="existing" else 2500,check)
app.exec()
print(json.dumps({"mode":mode,"out":[[str(x) for x in o] for o in out]}))
