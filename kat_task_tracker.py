
import sys, sqlite3, subprocess, re, threading, tempfile, wave, calendar, json, urllib.request, urllib.parse, math, time, os, shutil, platform
from datetime import datetime, timedelta
from pathlib import Path

# --self-check[=result_file]: packaged-build startup test. Uses a throwaway data folder so it
# never touches the user's tasks, opens the main window, then exits with 0 (ok) or 1.
SELF_CHECK=next((a for a in sys.argv[1:] if a.startswith("--self-check")),None)
if SELF_CHECK and not os.environ.get("KAT_DATA_DIR"):
    os.environ["KAT_DATA_DIR"]=tempfile.mkdtemp(prefix="kat_selfcheck_")
import kat_qt_bootstrap
kat_qt_bootstrap.prepare_qt()
try:
    from PySide6.QtCore import Qt, QDateTime, QDate, QTimer, Signal, QRectF, QPointF, QSize
    from PySide6.QtGui import QIcon, QPixmap, QPainter, QColor, QPen, QPolygonF, QFontDatabase
    from PySide6.QtWidgets import (
        QApplication,QMainWindow,QWidget,QVBoxLayout,QHBoxLayout,QLabel,QPushButton,QFrame,
        QLineEdit,QComboBox,QDateTimeEdit,QDateEdit,QTableWidget,QTableWidgetItem,QHeaderView,
        QStackedWidget,QDialog,QDialogButtonBox,QFormLayout,QTextEdit,QCheckBox,QSystemTrayIcon,
        QStyle,QAbstractItemView,QMessageBox,QSpinBox,QDoubleSpinBox,QFileDialog,QProgressBar,
        QScrollArea,QSizeGrip
    )
except ImportError as _qt_error:
    if __name__ != "__main__": raise
    kat_qt_bootstrap.report_qt_failure(_qt_error, Path(__file__).resolve().parent)
    raise SystemExit(1)

from intoy_local_intelligence import IntoyLocalEngine
import kat_ollama
import kat_welcome
import kat_updater
UPDATED_TO=next((a.split('=',1)[1] for a in sys.argv[1:] if a.startswith('--updated=')),None)
UPDATE_FAILED=next((a.split('=',1)[1] for a in sys.argv[1:] if a.startswith('--update-failed=')),None)
DEFAULT_AI_MODEL=kat_ollama.recommended_model()

BASE=Path(__file__).resolve().parent
def _read_version():
    for folder in (Path(__file__).resolve().parent, Path(getattr(sys,"_MEIPASS",Path(__file__).resolve().parent))):
        try:
            v=(folder/"VERSION").read_text(encoding="utf-8").strip()
            if v: return v
        except OSError: pass
    return "0.0.0"
APP_VERSION=_read_version()
APP_EDITION="Adaptive Intelligence"
# WARNING: never change this value. A database whose marker differs is wiped once on start
# (it was used to give V1.4 a clean start). Changing it would erase every user's data.
DATA_BASELINE_EPOCH="V1.4-RC6-CLEAN"

def _kat_data_dir():
    override=os.environ.get("KAT_DATA_DIR")
    if override: Path(override).mkdir(parents=True,exist_ok=True); return Path(override)
    # Source/development keeps the historical portable DB beside the script.
    if not getattr(sys,"frozen",False): return BASE
    system=platform.system()
    if system=="Windows": root=Path(os.environ.get("LOCALAPPDATA") or Path.home()/"AppData"/"Local")/"KAT Task Tracker"
    elif system=="Darwin": root=Path.home()/"Library"/"Application Support"/"KAT Task Tracker"
    else: root=Path(os.environ.get("XDG_DATA_HOME") or Path.home()/".local"/"share")/"KAT Task Tracker"
    root.mkdir(parents=True,exist_ok=True); return root

DATA_DIR=_kat_data_dir()
DB=DATA_DIR/"kat_tracker.db"
if (getattr(sys,"frozen",False) or os.environ.get("KAT_DATA_DIR")) and not DB.exists():
    bundled=BASE/"kat_tracker.db"
    if bundled.exists():
        try: shutil.copy2(bundled,DB)
        except Exception: pass

ACCENTS={
    "Purple":"#643cff", "Blue":"#168eea", "Green":"#159a6c",
    "Orange":"#e87918", "Red":"#d84b58", "Pink":"#d94d91"
}

MEETING_BELL_NAMES=("Bell 1","Bell 2","Bell 3","Bell 4","Silent")

def parse_notification_minutes(raw):
    """Parse a user-editable meeting countdown such as ``30, 20, 10, 5``.

    The result is de-duplicated, descending and bounded to 1 minute..24 hours.
    Keeping this parser deterministic lets Settings, meeting overrides and the
    notification engine share one source of truth.
    """
    vals=[]
    for token in re.findall(r"\d+", str(raw or "")):
        try: value=int(token)
        except Exception: continue
        if 1 <= value <= 1440 and value not in vals: vals.append(value)
    return sorted(vals,reverse=True)[:12]

def build_qss(theme="light",accent_name="Purple",font_family="Segoe UI",font_size=13,font_weight="Regular",high_contrast=False):
    accent=ACCENTS.get(accent_name,ACCENTS["Purple"])
    font_family=re.sub(r'[";{}]', '', str(font_family or "Segoe UI")).strip() or "Segoe UI"
    try: font_size=max(10,min(18,int(font_size)))
    except Exception: font_size=13
    font_weight_value={"Regular":400,"Medium":500,"Semi-bold":600}.get(str(font_weight),400)
    if theme=="dark":
        c=dict(bg="#0f1420",panel="#151c2b",panel2="#1a2332",border="#2a3548",text="#f4f6fb",muted="#9aa6b8",
               navtext="#c9d2df",input="#111827",header="#1a2332",selection="#292449",violet="#211d33",green="#162820",
               amber="#2c2418",blue="#17263a",intoy="#17102f",intoy_input="#241b44",intoy_border="#47396d",danger_bg="#351b25",
               danger_text="#ff9daf",complete_bg="#143127",complete_text="#72deb2",tooltip="#080b12",white="#ffffff")
    else:
        c=dict(bg="#f7f8fc",panel="#ffffff",panel2="#fafbfe",border="#e5e8f0",text="#15182b",muted="#73778d",
               navtext="#4d5268",input="#ffffff",header="#fafbfe",selection="#eee9ff",violet="#f4f0ff",green="#effaf6",
               amber="#fff8ea",blue="#f0f6ff",intoy="#201742",intoy_input="#2b2150",intoy_border="#493b77",danger_bg="#fff5f6",
               danger_text="#ba3b50",complete_bg="#eefaf5",complete_text="#137650",tooltip="#202338",white="#ffffff")
    if high_contrast:
        c["muted"] = "#c2cad8" if theme=="dark" else "#555a6d"
        c["navtext"] = "#e2e8f1" if theme=="dark" else "#353a50"
    c["accent"]=accent
    c["font_family"]=font_family
    c["font_size"]=font_size
    c["font_weight"]=font_weight_value
    return r"""
* { font-family:"%(font_family)s"; }
QMainWindow, QDialog { background:%(bg)s; color:%(text)s; }
QWidget { color:%(text)s; font-size:%(font_size)spx; font-weight:%(font_weight)s; background:transparent; }
QWidget#appRoot, QWidget#contentRoot { background:%(bg)s; }
QLabel { background:transparent; border:none; }
QPushButton, QCheckBox, QRadioButton { background-clip:padding; }
QCheckBox { background:transparent; border:none; spacing:6px; }

QFrame#windowTitleBar { background:%(panel)s; border-bottom:1px solid %(border)s; }
QLabel#windowTitle { color:%(text)s; font-size:13px; font-weight:750; }
QLabel#windowMeta { color:%(muted)s; font-size:12px; }
QPushButton#windowControl { background:transparent; color:%(muted)s; border:0; border-radius:8px; font-size:14px; padding:0; }
QPushButton#windowControl:hover { background:%(selection)s; color:%(text)s; }
QPushButton#windowClose { background:transparent; color:%(muted)s; border:0; border-radius:8px; font-size:16px; padding:0; }
QPushButton#windowClose:hover { background:#d9435f; color:white; }
QFrame#sidebar { background:%(panel)s; border-right:1px solid %(border)s; }
QFrame#separator { background:%(border)s; border:0; }
QLabel#logoText { color:%(text)s; font-size:25px; font-weight:850; }
QLabel#logoSub { color:%(muted)s; font-size:10px; font-weight:700; letter-spacing:1.2px; }
QPushButton#nav { text-align:left; padding:11px 14px; border:0; border-radius:9px; color:%(navtext)s; background:transparent; font-weight:600; }
QPushButton#nav:hover { background:%(selection)s; color:%(accent)s; }
QPushButton#navActive { text-align:left; padding:11px 14px; border:0; border-radius:9px; color:%(accent)s; background:%(selection)s; font-weight:750; }
QFrame#topbar { background:%(panel)s; border-bottom:1px solid %(border)s; }
QLabel#pageTitle { font-size:27px; font-weight:850; color:%(text)s; }
QLabel#pageSub, QLabel#muted { color:%(muted)s; font-size:13px; }
QLabel#section { font-size:17px; font-weight:800; color:%(text)s; }
QLabel#smallCaps { color:%(muted)s; font-size:10px; font-weight:800; letter-spacing:1px; }
QFrame#card, QFrame#inlinePanel { background:%(panel)s; border:1px solid %(border)s; border-radius:14px; }
QFrame#softViolet { background:%(violet)s; border:1px solid %(border)s; border-radius:14px; }
QFrame#softGreen { background:%(green)s; border:1px solid %(border)s; border-radius:14px; }
QFrame#softAmber { background:%(amber)s; border:1px solid %(border)s; border-radius:14px; }
QFrame#softBlue { background:%(blue)s; border:1px solid %(border)s; border-radius:14px; }
QLabel#big { font-size:30px; font-weight:850; color:%(text)s; }
QPushButton#primary { background:%(accent)s; color:white; border:0; border-radius:9px; padding:9px 15px; font-weight:750; }
QPushButton#primary:hover { border:1px solid %(accent)s; }
QPushButton#secondary { background:%(panel)s; color:%(navtext)s; border:1px solid %(border)s; border-radius:9px; padding:8px 13px; font-weight:650; }
QPushButton#secondary:hover { border-color:%(accent)s; color:%(accent)s; background:%(panel2)s; }
QPushButton#danger { background:%(danger_bg)s; color:%(danger_text)s; border:1px solid %(border)s; border-radius:9px; padding:8px 13px; font-weight:700; }
QPushButton#complete { background:%(complete_bg)s; color:%(complete_text)s; border:1px solid %(border)s; border-radius:9px; padding:8px 13px; font-weight:700; }
QPushButton#module { text-align:left; background:%(panel)s; border:1px solid %(border)s; border-radius:13px; padding:15px; font-size:14px; font-weight:750; color:%(text)s; }
QPushButton#module:hover { border-color:%(accent)s; background:%(panel2)s; }
QLineEdit,QComboBox,QDateTimeEdit,QDateEdit,QTextEdit,QSpinBox,QDoubleSpinBox { background:%(input)s; border:1px solid %(border)s; border-radius:9px; padding:8px; color:%(text)s; selection-background-color:%(accent)s; }
QComboBox QAbstractItemView { background:%(panel)s; color:%(text)s; border:1px solid %(border)s; selection-background-color:%(selection)s; selection-color:%(text)s; outline:0; }
QCalendarWidget QWidget { background:%(panel)s; color:%(text)s; }
QLineEdit:focus,QComboBox:focus,QDateTimeEdit:focus,QDateEdit:focus,QTextEdit:focus,QSpinBox:focus,QDoubleSpinBox:focus { border:1px solid %(accent)s; }
QTableWidget { background:%(panel)s; alternate-background-color:%(panel2)s; border:1px solid %(border)s; border-radius:12px; gridline-color:%(border)s; selection-background-color:%(selection)s; selection-color:%(text)s; }
QHeaderView::section { background:%(header)s; color:%(muted)s; border:0; border-bottom:1px solid %(border)s; padding:9px; font-weight:750; }
QTableWidget::item { padding:8px; border-bottom:1px solid %(border)s; }
QFrame#intoy { background:%(intoy)s; border-radius:13px; }
QLabel#intoyTitle { color:#c9bcff; font-size:15px; font-weight:800; }
QLabel#intoyText { color:#d9d3ef; background:transparent; }
QTextEdit#intoyResponse { background:transparent; color:#f0ebff; border:0; padding:0; font-size:14px; selection-background-color:%(accent)s; }
QLineEdit#intoyInput { background:%(intoy_input)s; border:1px solid %(intoy_border)s; color:white; font-size:13px; }
QPushButton#intoyBtn { background:%(accent)s; color:white; border:0; border-radius:8px; padding:9px 12px; font-weight:700; }
QPushButton#stopIntoy { background:#7d2940; color:white; border:0; border-radius:8px; padding:9px 12px; font-weight:750; }
QPushButton#stopIntoy:disabled { background:#443a60; color:#8f86a8; }
QFrame#settingsNav { background:%(panel)s; border:1px solid %(border)s; border-radius:15px; }
QPushButton#settingsNav { text-align:left; padding:12px 14px; border:0; border-radius:9px; color:%(navtext)s; background:transparent; font-weight:650; }
QPushButton#settingsNav:hover { background:%(selection)s; color:%(accent)s; }
QPushButton#settingsNavActive { text-align:left; padding:12px 14px; border:0; border-radius:9px; color:white; background:%(accent)s; font-weight:750; }
QFrame#settingsCard { background:%(panel)s; border:1px solid %(border)s; border-radius:14px; }
QFrame#dashTaskCard { background:%(blue)s; border:1px solid %(border)s; border-radius:18px; }
QFrame#dashMeetingCard { background:%(violet)s; border:1px solid %(border)s; border-radius:18px; }
QFrame#dashReminderCard { background:%(amber)s; border:1px solid %(border)s; border-radius:18px; }
QFrame#dashTaskCard:hover,QFrame#dashMeetingCard:hover,QFrame#dashReminderCard:hover { border:2px solid %(accent)s; }
QFrame#dashPanel { background:%(panel)s; border:1px solid %(border)s; border-radius:18px; }
QLabel#dashWelcome { color:%(text)s; font-size:28px; font-weight:850; }
QLabel#dashHeroSub { color:%(muted)s; font-size:14px; }
QLabel#dashClock { color:%(text)s; font-size:25px; font-weight:850; }
QLabel#dashCardTitle { color:%(text)s; font-size:19px; font-weight:850; }
QLabel#dashMetric { color:%(text)s; font-size:26px; font-weight:850; }
QLabel#dashMetricGood { color:#20b985; font-size:26px; font-weight:850; }
QLabel#dashMetricWarn { color:#df5b66; font-size:26px; font-weight:850; }
QLabel#dashMetricLabel { color:%(muted)s; font-size:11px; }
QLabel#dashMuted { color:%(muted)s; font-size:13px; font-weight:400; font-family:"Segoe UI"; }
QFrame#dashTaskCard QLabel,QFrame#dashMeetingCard QLabel,QFrame#dashReminderCard QLabel,QFrame#dashPanel QLabel,QTableWidget#dashboardTable,QPushButton#quickAction { font-family:"Segoe UI"; }
QPushButton#quickAction { text-align:left; background:%(panel)s; color:%(text)s; border:1px solid %(border)s; border-radius:11px; padding:11px 15px; font-size:13px; font-weight:750; }
QPushButton#quickAction:hover { border-color:%(accent)s; color:%(accent)s; background:%(panel2)s; }
QProgressBar#dashProgress { background:%(border)s; border:0; border-radius:5px; min-height:9px; max-height:9px; text-align:center; color:transparent; }
QProgressBar#dashProgress::chunk { background:%(accent)s; border-radius:5px; }
QTableWidget#dashboardTable { background:transparent; border:0; border-radius:0; font-family:"Segoe UI"; font-size:13px; font-weight:400; }
QLabel#settingsCardTitle { color:%(text)s; font-size:15px; font-weight:800; }
QLabel#settingsHeroTitle { color:%(text)s; font-size:23px; font-weight:850; }
QLabel#healthGood { color:#28b982; font-weight:750; }
QLabel#healthWarn { color:#d98b22; font-weight:750; }
QScrollArea { border:0; background:transparent; }
QScrollArea > QWidget > QWidget { background:transparent; }
QToolTip { background:%(tooltip)s; color:white; border:0; padding:5px; }
""" % c



class IntoyAvatar(QWidget):
    """Lightweight animated vector avatar. No video/GIF decoder and no AI work on the UI thread."""
    def __init__(self,size=54,parent=None):
        super().__init__(parent); self.setFixedSize(size,size); self.state="idle"; self.phase=0
        self._timer=QTimer(self); self._timer.timeout.connect(self._tick); self._timer.start(140)
        self.setToolTip("Intoy — AI Assistant")
    def _tick(self):
        self.phase=(self.phase+1)%24; self.update()
    def set_state(self,state):
        state=(state or "idle").lower()
        if state not in {"idle","wake","listening","thinking","speaking","completed","error"}: state="idle"
        self.state=state; self.phase=0; self.update()
    def paintEvent(self,event):
        w=float(self.width()); h=float(self.height()); sc=min(w,h)/64.0
        p=QPainter(self); p.setRenderHint(QPainter.Antialiasing,True); p.translate((w-64*sc)/2,(h-64*sc)/2); p.scale(sc,sc)
        navy=QColor("#101936"); blue=QColor("#24b8ff"); blue2=QColor("#6ed9ff"); white=QColor("#f8fbff"); gray=QColor("#dce4ee")
        # soft blue halo communicates the live state without heavy animation
        halo_alpha=34 + int(18*(1+math.sin(self.phase/2.0))/2)
        if self.state in {"wake","listening","speaking"}:
            p.setPen(Qt.NoPen); c=QColor(36,184,255,halo_alpha); p.setBrush(c); p.drawEllipse(QRectF(4,4,56,56))
        # cat-ear-like robot ears from the approved Intoy direction
        p.setPen(QPen(navy,2.2)); p.setBrush(white)
        p.drawPolygon(QPolygonF([QPointF(15,18),QPointF(19,7),QPointF(28,17)]))
        p.drawPolygon(QPolygonF([QPointF(36,17),QPointF(45,7),QPointF(49,18)]))
        # headset rings
        p.setPen(Qt.NoPen); p.setBrush(QColor("#168eea")); p.drawEllipse(QRectF(7,24,10,18)); p.drawEllipse(QRectF(47,24,10,18))
        p.setBrush(blue2); p.drawEllipse(QRectF(10,27,4,12)); p.drawEllipse(QRectF(50,27,4,12))
        # head shell and face screen
        p.setPen(QPen(navy,2.4)); p.setBrush(white); p.drawRoundedRect(QRectF(13,14,38,35),12,12)
        p.setPen(Qt.NoPen); p.setBrush(navy); p.drawRoundedRect(QRectF(18,20,28,21),8,8)
        # state-specific eyes / mouth
        p.setPen(QPen(blue2,3.0,Qt.SolidLine,Qt.RoundCap,Qt.RoundJoin))
        blink=(self.state=="idle" and self.phase%20 in (0,1))
        if blink:
            p.drawLine(QPointF(24,30),QPointF(28,30)); p.drawLine(QPointF(36,30),QPointF(40,30))
        elif self.state=="thinking":
            p.setBrush(blue2); p.setPen(Qt.NoPen); p.drawEllipse(QRectF(23,27,4,5)); p.drawEllipse(QRectF(37,27,4,5))
            p.setBrush(QColor("#74809b"));
            for i in range(3): p.drawEllipse(QRectF(27+i*5,36,2.5,2.5))
        elif self.state=="error":
            p.setPen(QPen(blue2,2.8)); p.drawLine(QPointF(23,27),QPointF(28,32)); p.drawLine(QPointF(28,27),QPointF(23,32)); p.drawLine(QPointF(36,27),QPointF(41,32)); p.drawLine(QPointF(41,27),QPointF(36,32))
        else:
            p.setPen(QPen(blue2,3.0,Qt.SolidLine,Qt.RoundCap)); p.drawArc(QRectF(22,26,7,7),20*16,140*16); p.drawArc(QRectF(35,26,7,7),20*16,140*16)
        if self.state=="speaking":
            p.setPen(Qt.NoPen); p.setBrush(QColor("#ff7f91")); mh=3.0+(self.phase%4)*1.0; p.drawRoundedRect(QRectF(29,34,6,mh),2,2)
        elif self.state=="completed":
            p.setPen(QPen(blue2,2.4,Qt.SolidLine,Qt.RoundCap)); p.drawLine(QPointF(29,35),QPointF(32,38)); p.drawLine(QPointF(32,38),QPointF(37,33))
        # compact chest with checkmark
        p.setPen(QPen(navy,2)); p.setBrush(gray); p.drawRoundedRect(QRectF(22,47,20,12),6,6)
        p.setPen(QPen(blue,2.3,Qt.SolidLine,Qt.RoundCap)); p.drawLine(QPointF(28,53),QPointF(31,56)); p.drawLine(QPointF(31,56),QPointF(37,50))
        # listening waves
        if self.state in {"wake","listening"}:
            p.setPen(QPen(blue,1.8,Qt.SolidLine,Qt.RoundCap)); p.drawArc(QRectF(2,23,12,20),-60*16,120*16); p.drawArc(QRectF(50,23,12,20),120*16,120*16)

class TaskDialog(QDialog):
    def __init__(self,parent=None,row=None):
        super().__init__(parent); self.row=row; self.setWindowTitle("Edit Task" if row else "New Task"); self.setMinimumWidth(470)
        f=QFormLayout(self); self.title=QLineEdit(); f.addRow("Task",self.title)
        self.priority=QComboBox(); self.priority.addItems(["Normal","Priority"]); f.addRow("Priority",self.priority)
        self.task_date=QDateEdit(QDate.currentDate()); self.task_date.setCalendarPopup(True); self.task_date.setDisplayFormat("MMM d, yyyy"); f.addRow("Task Date",self.task_date)
        self.notes=QTextEdit(); self.notes.setMaximumHeight(90); self.notes.setPlaceholderText("Optional task details or instructions"); f.addRow("Details",self.notes)
        if row:
            self.title.setText(row["title"] or ""); self.priority.setCurrentText(row["task_type"] or "Normal")
            try: self.task_date.setDate(QDate.fromString(row["task_date"],"yyyy-MM-dd"))
            except Exception: pass
            self.notes.setPlainText(row["notes"] or "")
        bb=QDialogButtonBox(QDialogButtonBox.Save|QDialogButtonBox.Cancel); bb.accepted.connect(self.accept); bb.rejected.connect(self.reject); f.addRow(bb)

class CompleteTaskDialog(QDialog):
    def __init__(self,title,parent=None,current=""):
        super().__init__(parent); self.setWindowTitle("Complete Task"); self.setMinimumWidth(500)
        f=QFormLayout(self); lab=QLabel(title); lab.setWordWrap(True); lab.setStyleSheet("font-weight:750;font-size:15px;"); f.addRow("Task",lab)
        self.accomplishment=QTextEdit(); self.accomplishment.setMinimumHeight(125); self.accomplishment.setPlaceholderText("Describe what you completed for this duty..."); self.accomplishment.setPlainText(current or ""); f.addRow("Accomplishment",self.accomplishment)
        bb=QDialogButtonBox(QDialogButtonBox.Save|QDialogButtonBox.Cancel); bb.accepted.connect(self.accept); bb.rejected.connect(self.reject); f.addRow(bb)
    def accept(self):
        if not self.accomplishment.toPlainText().strip():
            QMessageBox.warning(self,"Description Required","Please enter the accomplishment / duty description before marking the task completed."); return
        super().accept()

class ManualTaskDialog(QDialog):
    def __init__(self,parent=None):
        super().__init__(parent); self.setWindowTitle("Add Manual Accomplishment"); self.setMinimumWidth(500)
        f=QFormLayout(self); self.task_date=QDateEdit(QDate.currentDate()); self.task_date.setCalendarPopup(True); self.task_date.setDisplayFormat("MMM d, yyyy"); f.addRow("Work Date",self.task_date)
        self.title=QLineEdit(); self.title.setPlaceholderText("Task or duty completed"); f.addRow("Task",self.title)
        self.priority=QComboBox(); self.priority.addItems(["Normal","Priority"]); f.addRow("Priority",self.priority)
        self.accomplishment=QTextEdit(); self.accomplishment.setMinimumHeight(130); self.accomplishment.setPlaceholderText("What was completed on that date?"); f.addRow("Accomplishment",self.accomplishment)
        bb=QDialogButtonBox(QDialogButtonBox.Save|QDialogButtonBox.Cancel); bb.accepted.connect(self.accept); bb.rejected.connect(self.reject); f.addRow(bb)
    def accept(self):
        if not self.title.text().strip() or not self.accomplishment.toPlainText().strip():
            QMessageBox.warning(self,"Required Fields","Task and accomplishment description are required."); return
        super().accept()

class EditTaskDialog(QDialog):
    def __init__(self,row,parent=None):
        super().__init__(parent); self.row=row; self.setWindowTitle("Edit Task"); self.setMinimumWidth(510)
        f=QFormLayout(self); src={"Default":"Daily Duty","Assigned":"Assigned Task","Manual":"Manual Entry"}.get(row["task_source"] or "Assigned",row["task_source"] or "Assigned")
        src_lab=QLabel(src); src_lab.setStyleSheet("font-weight:700;color:#6846e8;"); f.addRow("Category",src_lab)
        self.title=QLineEdit(row["title"] or ""); f.addRow("Task",self.title)
        self.priority=QComboBox(); self.priority.addItems(["Normal","Priority"]); self.priority.setCurrentText(row["task_type"] or "Normal"); f.addRow("Priority",self.priority)
        self.task_date=QDateEdit(); self.task_date.setCalendarPopup(True); self.task_date.setDisplayFormat("MMM d, yyyy"); self.task_date.setDate(QDate.fromString(row["task_date"],"yyyy-MM-dd")); f.addRow("Task Date",self.task_date)
        self.status=QComboBox(); self.status.addItems(["Pending","Completed"]); self.status.setCurrentText(row["status"] or "Pending"); f.addRow("Status",self.status)
        self.notes=QTextEdit(); self.notes.setMaximumHeight(75); self.notes.setPlainText(row["notes"] or ""); f.addRow("Task Details",self.notes)
        self.accomplishment=QTextEdit(); self.accomplishment.setMinimumHeight(110); self.accomplishment.setPlainText(row["accomplishment"] or ""); f.addRow("Accomplishment",self.accomplishment)
        bb=QDialogButtonBox(QDialogButtonBox.Save|QDialogButtonBox.Cancel); bb.accepted.connect(self.accept); bb.rejected.connect(self.reject); f.addRow(bb)
    def accept(self):
        if not self.title.text().strip(): QMessageBox.warning(self,"Task Required","Task title cannot be empty."); return
        if self.status.currentText()=="Completed" and not self.accomplishment.toPlainText().strip():
            QMessageBox.warning(self,"Description Required","A completed task must have an accomplishment description."); return
        super().accept()

class MeetingDialog(QDialog):
    def __init__(self,parent=None,row=None):
        super().__init__(parent); self.row=row; self.setWindowTitle("Edit Meeting" if row else "New Meeting"); self.setMinimumWidth(500)
        f=QFormLayout(self); self.title=QLineEdit(); f.addRow("Meeting",self.title)
        self.priority=QComboBox(); self.priority.addItems(["Normal","Priority"]); f.addRow("Priority",self.priority)
        self.when=QDateTimeEdit(QDateTime.currentDateTime().addSecs(3600)); self.when.setCalendarPopup(True); self.when.setDisplayFormat("MMM d, yyyy  h:mm AP"); f.addRow("Date / Time",self.when)
        self.people=QLineEdit(); self.people.setPlaceholderText("Jeff, Mark, Ana"); f.addRow("Participants",self.people)
        self.notes=QTextEdit(); self.notes.setMaximumHeight(100); f.addRow("Notes",self.notes)
        self.notify_minutes=QLineEdit(); self.notify_minutes.setPlaceholderText("Blank = use Notification Settings, e.g. 30, 20, 10, 5"); f.addRow("Notify before",self.notify_minutes)
        self.notify_sound=QComboBox(); self.notify_sound.addItems(["Default",*MEETING_BELL_NAMES]); f.addRow("Final alert sound",self.notify_sound)
        self.status=QComboBox(); self.status.addItems(["Scheduled","Held"]); f.addRow("Status",self.status)
        if row:
            self.title.setText(row["title"] or ""); self.priority.setCurrentText(row["priority"] or "Normal")
            try: self.when.setDateTime(QDateTime(datetime.fromisoformat(row["meeting_at"])))
            except Exception: pass
            self.people.setText(row["participants"] or ""); self.notes.setPlainText(row["notes"] or ""); self.status.setCurrentText(row["status"] or "Scheduled")
            try: self.notify_minutes.setText(row["notification_minutes"] or "")
            except Exception: pass
            try: self.notify_sound.setCurrentText(row["notification_sound"] or "Default")
            except Exception: pass
        else: self.status.setVisible(False)
        bb=QDialogButtonBox(QDialogButtonBox.Save|QDialogButtonBox.Cancel); bb.accepted.connect(self.accept); bb.rejected.connect(self.reject); f.addRow(bb)
    def accept(self):
        if not self.title.text().strip(): QMessageBox.warning(self,"Meeting Required","Meeting title cannot be empty."); return
        raw=self.notify_minutes.text().strip()
        if raw and not parse_notification_minutes(raw):
            QMessageBox.warning(self,"Notification Time","Enter one or more minutes from 1 to 1440, separated by commas."); return
        if raw: self.notify_minutes.setText(", ".join(str(x) for x in parse_notification_minutes(raw)))
        super().accept()

class ReminderDialog(QDialog):
    def __init__(self,parent=None,row=None):
        super().__init__(parent); self.row=row; self.setWindowTitle("Edit Reminder" if row else "New Reminder"); self.setMinimumWidth(480)
        f=QFormLayout(self); self.title=QLineEdit(); f.addRow("Reminder",self.title)
        self.when=QDateTimeEdit(QDateTime.currentDateTime().addSecs(3600)); self.when.setCalendarPopup(True); self.when.setDisplayFormat("MMM d, yyyy  h:mm AP"); f.addRow("Remind Me",self.when)
        self.notes=QTextEdit(); self.notes.setMaximumHeight(100); f.addRow("Notes",self.notes)
        self.status=QComboBox(); self.status.addItems(["Pending","Done"]); f.addRow("Status",self.status)
        if row:
            self.title.setText(row["title"] or "")
            try: self.when.setDateTime(QDateTime(datetime.fromisoformat(row["remind_at"])))
            except Exception: pass
            self.notes.setPlainText(row["notes"] or ""); self.status.setCurrentText(row["status"] or "Pending")
        else: self.status.setVisible(False)
        bb=QDialogButtonBox(QDialogButtonBox.Save|QDialogButtonBox.Cancel); bb.accepted.connect(self.accept); bb.rejected.connect(self.reject); f.addRow(bb)
    def accept(self):
        if not self.title.text().strip(): QMessageBox.warning(self,"Reminder Required","Reminder title cannot be empty."); return
        super().accept()

class DefaultTaskDialog(QDialog):
    DAY_NAMES=["Mon","Tue","Wed","Thu","Fri","Sat","Sun"]
    def __init__(self,parent=None,row=None):
        super().__init__(parent); self.row=row; self.setWindowTitle("Edit Default Task" if row else "New Default Task"); self.setMinimumWidth(520)
        f=QFormLayout(self); self.title=QLineEdit(); f.addRow("Default Task",self.title)
        self.details=QTextEdit(); self.details.setMaximumHeight(90); self.details.setPlaceholderText("Optional instructions for this daily duty"); f.addRow("Instructions",self.details)
        daysw=QWidget(); dh=QHBoxLayout(daysw); dh.setContentsMargins(0,0,0,0); self.days=[]
        for name in self.DAY_NAMES:
            cb=QCheckBox(name); self.days.append(cb); dh.addWidget(cb)
        f.addRow("Appears On",daysw)
        self.active=QCheckBox("Active"); self.active.setChecked(True); f.addRow("",self.active)
        if row:
            self.title.setText(row["title"] or ""); self.details.setPlainText(row["details"] or ""); active_days={int(x) for x in (row["days"] or "").split(',') if x.strip().isdigit()}
            for i,cb in enumerate(self.days): cb.setChecked(i in active_days)
            self.active.setChecked(bool(row["active"]))
        else:
            for i in range(5): self.days[i].setChecked(True)
        bb=QDialogButtonBox(QDialogButtonBox.Save|QDialogButtonBox.Cancel); bb.accepted.connect(self.accept); bb.rejected.connect(self.reject); f.addRow(bb)
    def days_value(self): return ",".join(str(i) for i,cb in enumerate(self.days) if cb.isChecked())
    def accept(self):
        if not self.title.text().strip(): QMessageBox.warning(self,"Task Required","Default task title cannot be empty."); return
        if not self.days_value(): QMessageBox.warning(self,"Days Required","Select at least one day for this default task."); return
        super().accept()

class HistoryDialog(QDialog):
    def __init__(self,title,entries,parent=None):
        super().__init__(parent); self.setWindowTitle(title+" — Edit History"); self.resize(720,430)
        l=QVBoxLayout(self); out=QTextEdit(); out.setReadOnly(True)
        lines=[]
        for r in entries:
            lines.append(f"{r['changed_at']}  •  {r['action']}")
            try:
                before=json.loads(r['before_json'] or '{}'); after=json.loads(r['after_json'] or '{}')
                keys=sorted(set(before)|set(after))
                for k in keys:
                    if before.get(k)!=after.get(k): lines.append(f"    {k}: {before.get(k)!r}  →  {after.get(k)!r}")
            except Exception: pass
            lines.append("")
        out.setPlainText("\n".join(lines) if lines else "No edit history recorded for this item."); l.addWidget(out)
        bb=QDialogButtonBox(QDialogButtonBox.Close); bb.rejected.connect(self.reject); bb.accepted.connect(self.accept); l.addWidget(bb)


class MemoryDialog(QDialog):
    def __init__(self,parent=None,row=None):
        super().__init__(parent); self.row=row; self.setWindowTitle("Edit Intoy Memory" if row else "Add Intoy Memory"); self.setMinimumWidth(500)
        f=QFormLayout(self)
        self.key=QLineEdit(); self.key.setPlaceholderText("Example: name, address, company, RoboCap project"); f.addRow("Memory key",self.key)
        self.value=QTextEdit(); self.value.setMaximumHeight(120); self.value.setPlaceholderText("Store the value only, e.g. Juan Dela Cruz"); f.addRow("Memory value",self.value)
        self.category=QComboBox(); self.category.addItems(["Personal","General","Project","Preference","Work"]); f.addRow("Category",self.category)
        if row:
            self.key.setText(row["memory_key"] or ""); self.value.setPlainText(row["memory_value"] or ""); self.category.setCurrentText(row["category"] or "General")
        bb=QDialogButtonBox(QDialogButtonBox.Save|QDialogButtonBox.Cancel); bb.accepted.connect(self.accept); bb.rejected.connect(self.reject); f.addRow(bb)


class ClickableDashboardCard(QFrame):
    """Simple dashboard card that behaves like a navigation button without looking like one."""
    clicked = Signal()
    def __init__(self, object_name, parent=None):
        super().__init__(parent)
        self.setObjectName(object_name)
        self.setCursor(Qt.PointingHandCursor)
        self.setProperty("dashboardCard", True)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.clicked.emit()
            event.accept()
            return
        super().mouseReleaseEvent(event)


class TaskProgressRing(QWidget):
    """Lightweight custom donut chart for the Overview page."""
    def __init__(self, owner=None, parent=None):
        super().__init__(parent)
        self.owner = owner
        self.completed = 0
        self.total = 0
        self.overdue = 0
        self.setMinimumSize(170, 170)
        self.setMaximumSize(210, 210)
        self.setToolTip("Today's task completion progress")

    def set_values(self, completed, total, overdue=0):
        self.completed = max(0, int(completed or 0))
        self.total = max(0, int(total or 0))
        self.overdue = max(0, int(overdue or 0))
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        side = min(self.width(), self.height()) - 24
        rect = QRectF((self.width()-side)/2, (self.height()-side)/2, side, side)
        theme = "light"
        accent_name = "Purple"
        if self.owner is not None:
            try:
                preview_theme=self.owner.set_theme.currentText() if hasattr(self.owner,"set_theme") else None
                preview_accent=self.owner.set_accent.currentText() if hasattr(self.owner,"set_accent") else None
                theme = self.owner._resolved_theme(preview_theme)
                accent_name = preview_accent or getattr(self.owner, "_runtime_accent_color", "Purple")
            except Exception:
                pass
        track = QColor("#2a3548" if theme == "dark" else "#e8ebf3")
        text = QColor("#f4f6fb" if theme == "dark" else "#15182b")
        muted = QColor("#9aa6b8" if theme == "dark" else "#73778d")
        accent = QColor(ACCENTS.get(accent_name, ACCENTS["Purple"]))
        pen = QPen(track, 14)
        pen.setCapStyle(Qt.RoundCap)
        p.setPen(pen)
        p.drawArc(rect, 0, 360*16)
        ratio = (self.completed / self.total) if self.total else 0.0
        if ratio > 0:
            pen.setColor(accent)
            p.setPen(pen)
            p.drawArc(rect, 90*16, int(-360*16*min(1.0, ratio)))
        p.setPen(text)
        font = p.font(); font.setPointSize(24); font.setBold(True); p.setFont(font)
        pct = int(round(ratio*100)) if self.total else 0
        p.drawText(rect, Qt.AlignCenter, f"{pct}%")
        inner = QRectF(rect.left(), rect.center().y()+24, rect.width(), 28)
        p.setPen(muted); font.setPointSize(9); font.setBold(False); p.setFont(font)
        p.drawText(inner, Qt.AlignHCenter|Qt.AlignTop, "COMPLETED")


def make_nav_icon(kind, color="#9aa6b8"):
    """Create small transparent line icons so navigation stays crisp in light/dark themes."""
    pm = QPixmap(24, 24)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing, True)
    pen = QPen(QColor(color), 1.9)
    pen.setCapStyle(Qt.RoundCap); pen.setJoinStyle(Qt.RoundJoin)
    p.setPen(pen)
    k = (kind or "").lower()
    if k == "overview":
        p.drawLine(4, 11, 12, 4); p.drawLine(12, 4, 20, 11); p.drawRoundedRect(QRectF(6.5, 10, 11, 9), 1.6, 1.6); p.drawLine(11.5, 19, 11.5, 14)
    elif k == "tasks":
        p.drawRoundedRect(QRectF(4.5, 4.5, 15, 15), 3, 3); p.drawLine(7.5, 12, 10.3, 14.6); p.drawLine(10.3, 14.6, 16.7, 8.7)
    elif k == "meetings":
        p.drawRoundedRect(QRectF(4.5, 6, 15, 13.5), 2.5, 2.5); p.drawLine(4.5, 9.5, 19.5, 9.5); p.drawLine(8, 3.5, 8, 7.5); p.drawLine(16, 3.5, 16, 7.5)
    elif k == "reminders":
        p.drawArc(QRectF(7, 5, 10, 12), 15*16, 150*16); p.drawArc(QRectF(7, 5, 10, 12), 195*16, 150*16); p.drawLine(6.5, 16.5, 17.5, 16.5); p.drawEllipse(QRectF(10.5, 18, 3, 2))
    elif k == "reports":
        p.drawLine(5, 19, 5, 13); p.drawLine(10, 19, 10, 9); p.drawLine(15, 19, 15, 5); p.drawLine(20, 19, 20, 11)
    elif k == "settings":
        p.drawEllipse(QRectF(7, 7, 10, 10)); p.drawEllipse(QRectF(10.2, 10.2, 3.6, 3.6))
        for a,b,c,d in [(12,3,12,6),(12,18,12,21),(3,12,6,12),(18,12,21,12),(5.6,5.6,7.8,7.8),(16.2,16.2,18.4,18.4),(16.2,7.8,18.4,5.6),(5.6,18.4,7.8,16.2)]: p.drawLine(a,b,c,d)
    elif k == "general":
        p.drawLine(4,7,20,7); p.drawLine(4,12,20,12); p.drawLine(4,17,20,17); p.drawEllipse(QRectF(7,5,4,4)); p.drawEllipse(QRectF(14,10,4,4)); p.drawEllipse(QRectF(9,15,4,4))
    elif k == "intoy":
        p.drawRoundedRect(QRectF(5,6,14,13),4,4); p.drawEllipse(QRectF(8,10,2.5,2.5)); p.drawEllipse(QRectF(13.5,10,2.5,2.5)); p.drawLine(9,16,15,16); p.drawLine(12,3,12,6); p.drawEllipse(QRectF(11,2,2,2))
    elif k == "ai":
        p.drawRoundedRect(QRectF(6,6,12,12),2,2); p.drawEllipse(QRectF(9.5,9.5,5,5));
        for x in (8,12,16): p.drawLine(x,3,x,6); p.drawLine(x,18,x,21)
        for y in (8,12,16): p.drawLine(3,y,6,y); p.drawLine(18,y,21,y)
    elif k == "memory":
        p.drawEllipse(QRectF(5,5,14,5)); p.drawArc(QRectF(5,8,14,5),180*16,180*16); p.drawArc(QRectF(5,12,14,5),180*16,180*16); p.drawLine(5,7.5,5,16); p.drawLine(19,7.5,19,16); p.drawArc(QRectF(5,14,14,5),180*16,180*16)
    elif k == "notifications":
        p.drawArc(QRectF(7,5,10,12),15*16,150*16); p.drawArc(QRectF(7,5,10,12),195*16,150*16); p.drawLine(6.5,16.5,17.5,16.5); p.drawEllipse(QRectF(10.5,18,3,2))
    elif k == "audio":
        p.drawRoundedRect(QRectF(9,4,6,11),3,3); p.drawArc(QRectF(6,8,12,10),180*16,180*16); p.drawLine(12,18,12,21); p.drawLine(9,21,15,21)
    elif k == "backup":
        p.drawArc(QRectF(5,9,14,9),0,180*16); p.drawLine(5,13.5,5,17); p.drawLine(19,13.5,19,17); p.drawLine(5,17,19,17); p.drawLine(12,16,12,8); p.drawLine(9,11,12,8); p.drawLine(15,11,12,8)
    elif k == "health":
        p.drawLine(3,13,7,13); p.drawLine(7,13,9,8); p.drawLine(9,8,12,17); p.drawLine(12,17,15,10); p.drawLine(15,10,17,13); p.drawLine(17,13,21,13)
    else:
        p.drawEllipse(QRectF(5,5,14,14))
    p.end()
    return QIcon(pm)


class ModernTitleBar(QFrame):
    """Frameless title bar that keeps native move/maximize behavior."""
    def __init__(self, window):
        super().__init__(window)
        self._window=window
        self.setObjectName("windowTitleBar")
        self.setFixedHeight(44)
        h=QHBoxLayout(self); h.setContentsMargins(14,5,10,5); h.setSpacing(8)
        icon=QLabel(); icon_path=BASE/"assets"/"kat_logo.png"
        if icon_path.exists():
            pm=QPixmap(str(icon_path)); icon.setPixmap(pm.scaled(26,26,Qt.KeepAspectRatio,Qt.SmoothTransformation))
        icon.setFixedSize(28,28); h.addWidget(icon)
        self.title=QLabel(f"KAT Task Tracker V{APP_VERSION} — {APP_EDITION}"); self.title.setObjectName("windowTitle"); h.addWidget(self.title)
        h.addStretch()
        self.clock=QLabel(""); self.clock.setObjectName("windowMeta"); h.addWidget(self.clock); h.addSpacing(10)
        self.min_btn=QPushButton("—"); self.min_btn.setObjectName("windowControl"); self.min_btn.setFixedSize(38,30); self.min_btn.clicked.connect(window.showMinimized); h.addWidget(self.min_btn)
        self.max_btn=QPushButton("□"); self.max_btn.setObjectName("windowControl"); self.max_btn.setFixedSize(38,30); self.max_btn.clicked.connect(self.toggle_maximize); h.addWidget(self.max_btn)
        self.close_btn=QPushButton("×"); self.close_btn.setObjectName("windowClose"); self.close_btn.setFixedSize(42,30); self.close_btn.clicked.connect(window.close); h.addWidget(self.close_btn)
        self._clock_timer=QTimer(self); self._clock_timer.timeout.connect(self._tick_clock); self._clock_timer.start(1000); self._tick_clock()

    def _tick_clock(self):
        self.clock.setText(datetime.now().strftime("%A, %B %d, %Y   •   %I:%M %p"))

    def toggle_maximize(self):
        if self._window.isMaximized(): self._window.showNormal()
        else: self._window.showMaximized()
        QTimer.singleShot(0,self._sync_button)

    def _sync_button(self):
        self.max_btn.setText("❐" if self._window.isMaximized() else "□")

    def mousePressEvent(self,event):
        if event.button()==Qt.LeftButton:
            try:
                handle=self._window.windowHandle()
                if handle and hasattr(handle,"startSystemMove") and handle.startSystemMove():
                    event.accept(); return
            except Exception:
                pass
            try: self._drag_offset=event.globalPosition().toPoint()-self._window.frameGeometry().topLeft()
            except Exception: self._drag_offset=None
        super().mousePressEvent(event)

    def mouseMoveEvent(self,event):
        if event.buttons() & Qt.LeftButton and getattr(self,"_drag_offset",None) is not None and not self._window.isMaximized():
            try: self._window.move(event.globalPosition().toPoint()-self._drag_offset); event.accept(); return
            except Exception: pass
        super().mouseMoveEvent(event)

    def mouseDoubleClickEvent(self,event):
        if event.button()==Qt.LeftButton:
            self.toggle_maximize(); event.accept(); return
        super().mouseDoubleClickEvent(event)


class KAT(QMainWindow):
    heard = Signal(str)
    listen_error = Signal(str)
    wake_heard = Signal(str)
    wake_status = Signal(str)
    ai_done = Signal(object)
    ai_setup_progress = Signal(str, float)
    ai_setup_done = Signal(str, str)
    update_checked = Signal(object, str, bool)
    update_progress = Signal(str, float)
    update_downloaded = Signal(object, str)
    def __init__(self):
        super().__init__()
        self.setWindowTitle(f"KAT Task Tracker V{APP_VERSION} — {APP_EDITION}")
        self.setWindowFlags(Qt.Window | Qt.FramelessWindowHint)
        self.resize(1440,860)
        self.setMinimumSize(1080,700)
        icon_path=BASE/"assets"/"kat_icon.ico"
        if icon_path.exists(): self.setWindowIcon(QIcon(str(icon_path)))

        self.db=sqlite3.connect(DB)
        self.db.row_factory=sqlite3.Row
        self.init_db()

        self.heard.connect(self.on_heard)
        self.listen_error.connect(self.on_listen_error)
        self.wake_heard.connect(self._on_wake_heard)
        self.wake_status.connect(self._on_wake_status)
        self.ai_done.connect(self._on_ai_done)

        self._mic_lock=threading.Lock()
        self._listen_cancel=threading.Event()
        self._wake_stop=threading.Event()
        self._wake_proc=None
        self._wake_reader=None
        self._tts_proc=None
        self._conversation=[]
        self._last_web_sources=[]
        self._web_cache={}
        self._last_user_request=""
        self._active_input_device=None
        self._intoy_state="idle"
        self._voice_session=False
        self._listening_followup=False
        self._after_speech_action=None
        self._pending_intoy=None
        self._last_task_results=[]
        self._last_context_kind=None; self._last_query=None
        self._last_navigation_context="overview"
        self._meeting_bell_proc=None
        self._wake_ready=False
        self._intoy_perf={}

        # Runtime settings are cached so background workers never touch SQLite.
        self._reload_runtime_settings()
        self.local_intelligence=IntoyLocalEngine()
        self._learned_intents={}
        self._reload_learned_cache()
        self._last_intoy_response_text=""
        self._apply_theme()
        self._ai_job_seq=0
        self._active_ai_job=0
        self._ai_busy=False

        self.nav=[]
        self.build()
        self.go(0)
        self.refresh_all()

        tray_icon=QIcon(str(BASE/"assets"/"kat_icon.ico")) if (BASE/"assets"/"kat_icon.ico").exists() else self.style().standardIcon(QStyle.SP_ComputerIcon)
        self.tray=QSystemTrayIcon(tray_icon,self)
        self.tray.setToolTip("KAT Task Tracker")
        self.tray.show()

        self.reminded=set()
        self.timer=QTimer(self)
        self.timer.timeout.connect(self.check_notifications)
        self.timer.start(30000)

        self.tts_timer=QTimer(self)
        self.tts_timer.timeout.connect(self._poll_tts)
        self.tts_timer.setInterval(160)

        QTimer.singleShot(250,self.start_wake_word)
        self.ai_setup_progress.connect(self._on_ai_setup_progress); self.ai_setup_done.connect(self._on_ai_setup_done)
        self._ai_setup_running=False; self._ai_state='checking'
        QTimer.singleShot(450,lambda: self._start_ai_setup(user_requested=False))
        QTimer.singleShot(900,self._maybe_first_run)
        self.update_checked.connect(self._on_update_checked); self.update_progress.connect(self._on_update_progress); self.update_downloaded.connect(self._on_update_downloaded)
        self._update_busy=False; self._update_dialog=None
        QTimer.singleShot(1500,self._announce_update_result)
        if not SELF_CHECK and self._setting("auto_update_check","on")=="on": QTimer.singleShot(8000,lambda: self._check_for_updates(user=False))
        QTimer.singleShot(650,self._refresh_mic_devices)
        QTimer.singleShot(850,self._refresh_system_health)
    def init_db(self):
        self.db.executescript("""
        CREATE TABLE IF NOT EXISTS tasks(id INTEGER PRIMARY KEY,title TEXT,task_type TEXT,due_at TEXT,notes TEXT,status TEXT DEFAULT 'Pending',created_at TEXT,completed_at TEXT);
        CREATE TABLE IF NOT EXISTS meetings(id INTEGER PRIMARY KEY,title TEXT,priority TEXT,meeting_at TEXT,participants TEXT,notes TEXT,status TEXT DEFAULT 'Scheduled',created_at TEXT,completed_at TEXT);
        CREATE TABLE IF NOT EXISTS reminders(id INTEGER PRIMARY KEY,title TEXT,remind_at TEXT,notes TEXT,status TEXT DEFAULT 'Pending',created_at TEXT,completed_at TEXT);
        CREATE TABLE IF NOT EXISTS activity_log(id INTEGER PRIMARY KEY,created_at TEXT,source TEXT,command TEXT,action TEXT,details TEXT);
        CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY,value TEXT);
        CREATE TABLE IF NOT EXISTS default_task_templates(
            id INTEGER PRIMARY KEY,title TEXT NOT NULL,details TEXT DEFAULT '',days TEXT NOT NULL DEFAULT '0,1,2,3,4',active INTEGER NOT NULL DEFAULT 1,
            created_at TEXT NOT NULL,modified_at TEXT);
        CREATE TABLE IF NOT EXISTS edit_history(
            id INTEGER PRIMARY KEY,entity_type TEXT NOT NULL,entity_id INTEGER NOT NULL,changed_at TEXT NOT NULL,action TEXT NOT NULL,before_json TEXT,after_json TEXT);
        CREATE TABLE IF NOT EXISTS intoy_memory(
            id INTEGER PRIMARY KEY,memory_key TEXT NOT NULL,memory_value TEXT NOT NULL,category TEXT NOT NULL DEFAULT 'General',source TEXT NOT NULL DEFAULT 'User',created_at TEXT NOT NULL,updated_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS intoy_learned_expressions(
            id INTEGER PRIMARY KEY,normalized_phrase TEXT NOT NULL UNIQUE,intent TEXT NOT NULL,source TEXT NOT NULL DEFAULT 'Adaptive',confidence REAL NOT NULL DEFAULT 0.95,use_count INTEGER NOT NULL DEFAULT 0,created_at TEXT NOT NULL,last_used TEXT,enabled INTEGER NOT NULL DEFAULT 1);
        CREATE TABLE IF NOT EXISTS meeting_notification_log(
            id INTEGER PRIMARY KEY,meeting_id INTEGER NOT NULL,minutes_before INTEGER NOT NULL,fired_at TEXT NOT NULL,
            UNIQUE(meeting_id,minutes_before));
        CREATE INDEX IF NOT EXISTS idx_history_entity ON edit_history(entity_type,entity_id,changed_at);
        CREATE INDEX IF NOT EXISTS idx_meeting_notification_log ON meeting_notification_log(meeting_id,minutes_before);
        CREATE INDEX IF NOT EXISTS idx_memory_key ON intoy_memory(memory_key COLLATE NOCASE);
        CREATE INDEX IF NOT EXISTS idx_learned_intent ON intoy_learned_expressions(intent,enabled);
        """)
        defaults=[
            ("intoy_model",DEFAULT_AI_MODEL),("intoy_ai","on"),("wake_word","on"),("web_enabled","on"),
            ("silence_seconds","0.75"),("max_listen_seconds","12"),("continuous_voice","on"),("followup_seconds","12"),
            ("ollama_keep_alive","30m"),("memory_enabled","on"),("adaptive_learning","on"),("microphone_device","default"),("mic_sensitivity","normal"),
            ("voice_enabled","on"),("meeting_notifications","on"),("meeting_voice_notifications","on"),("meeting_bell_5min","on"),("meeting_notification_minutes","30,20,10,5"),("meeting_notification_sound","Bell 1"),("reminder_notifications","on"),("task_notifications","on"),
            ("daily_summary","off"),("confirm_delete","on"),("start_minimized","off"),("date_format","MMM d, yyyy"),
            ("appearance_theme","Light"),("accent_color","Purple"),("interface_font_family","Segoe UI"),("interface_font_size","13"),("interface_font_weight","Regular"),("interface_text_contrast","Standard")]
        for key,value in defaults: self.db.execute("INSERT OR IGNORE INTO settings(key,value) VALUES(?,?)",(key,value))
        # V1.5: move installs still on the old small default model to the recommended qwen3 model once.
        if not self.db.execute("SELECT 1 FROM settings WHERE key='ai_model_migrated_v15'").fetchone():
            self.db.execute("UPDATE settings SET value=? WHERE key='intoy_model' AND value=?",(DEFAULT_AI_MODEL,kat_ollama.OLD_DEFAULT_MODEL))
            self.db.execute("INSERT OR REPLACE INTO settings(key,value) VALUES('ai_model_migrated_v15','1')")
        def addcol(table,name,decl):
            cols={r[1] for r in self.db.execute(f"PRAGMA table_info({table})").fetchall()}
            if name not in cols: self.db.execute(f"ALTER TABLE {table} ADD COLUMN {name} {decl}")
        addcol("tasks","participants","TEXT DEFAULT ''"); addcol("tasks","recurrence","TEXT DEFAULT 'Once'")
        addcol("tasks","task_date","TEXT"); addcol("tasks","task_source","TEXT DEFAULT 'Assigned'")
        addcol("tasks","template_id","INTEGER"); addcol("tasks","accomplishment","TEXT DEFAULT ''")
        addcol("tasks","entered_at","TEXT"); addcol("tasks","modified_at","TEXT")
        self.db.execute("CREATE INDEX IF NOT EXISTS idx_tasks_template_date ON tasks(template_id,task_date)")
        addcol("meetings","modified_at","TEXT"); addcol("meetings","notification_minutes","TEXT DEFAULT ''"); addcol("meetings","notification_sound","TEXT DEFAULT ''"); addcol("reminders","modified_at","TEXT")
        rows=self.db.execute("SELECT * FROM tasks").fetchall()
        for r in rows:
            if not r["task_date"]:
                raw=r["due_at"] or r["created_at"] or datetime.now().isoformat()
                try: td=datetime.fromisoformat(raw).date().isoformat()
                except Exception: td=datetime.now().date().isoformat()
                self.db.execute("UPDATE tasks SET task_date=? WHERE id=?",(td,r["id"]))
            if not r["entered_at"]: self.db.execute("UPDATE tasks SET entered_at=COALESCE(created_at,?) WHERE id=?",(datetime.now().isoformat(timespec="seconds"),r["id"]))
            if not r["task_source"]: self.db.execute("UPDATE tasks SET task_source='Assigned' WHERE id=?",(r["id"],))
        self.db.execute("DELETE FROM meeting_notification_log WHERE meeting_id NOT IN (SELECT id FROM meetings)")
        legacy=self.db.execute("SELECT * FROM tasks WHERE recurrence='Daily' AND template_id IS NULL").fetchall()
        for r in legacy:
            existing=self.db.execute("SELECT id FROM default_task_templates WHERE lower(title)=lower(?) LIMIT 1",(r["title"],)).fetchone()
            if existing: tid=existing[0]
            else:
                now=datetime.now().isoformat(timespec="seconds")
                cur=self.db.execute("INSERT INTO default_task_templates(title,details,days,active,created_at) VALUES(?,?,?,?,?)",(r["title"],r["notes"] or "","0,1,2,3,4,5,6",1,now)); tid=cur.lastrowid
            self.db.execute("UPDATE tasks SET task_source='Default',template_id=?,recurrence='Once' WHERE id=?",(tid,r["id"]))

        # Jep requested this V1.4 candidate to start from a genuinely clean data baseline.
        # This one-time epoch also cleans an existing installed RC database in LOCALAPPDATA,
        # then records the epoch so records created in this build are never erased on restart.
        marker=self.db.execute("SELECT value FROM settings WHERE key='data_baseline_epoch'").fetchone()
        if not marker or marker[0]!=DATA_BASELINE_EPOCH:
            for table in ("tasks","meetings","reminders","activity_log","edit_history","intoy_memory","intoy_learned_expressions","default_task_templates","meeting_notification_log"):
                self.db.execute(f"DELETE FROM {table}")
            try:
                self.db.execute("DELETE FROM sqlite_sequence WHERE name IN ('tasks','meetings','reminders','activity_log','edit_history','intoy_memory','intoy_learned_expressions','default_task_templates','meeting_notification_log')")
            except Exception:
                pass
            self.db.execute("INSERT OR REPLACE INTO settings(key,value) VALUES('data_baseline_epoch',?)",(DATA_BASELINE_EPOCH,))
        self._normalize_existing_memory_rows()
        self.db.commit()


    def _reload_runtime_settings(self):
        self._runtime_silence_seconds=float(self._setting("silence_seconds","0.75"))
        self._runtime_max_listen_seconds=float(self._setting("max_listen_seconds","12"))
        self._runtime_wake_word=self._setting("wake_word","on")
        self._runtime_intoy_model=self._setting("intoy_model",DEFAULT_AI_MODEL)
        self._runtime_intoy_ai=self._setting("intoy_ai","on")
        self._runtime_web_enabled=self._setting("web_enabled","on")
        self._runtime_continuous_voice=self._setting("continuous_voice","on")
        self._runtime_followup_seconds=float(self._setting("followup_seconds","12"))
        self._runtime_ollama_keep_alive=self._setting("ollama_keep_alive","30m")
        self._runtime_memory_enabled=self._setting("memory_enabled","on")
        self._runtime_adaptive_learning=self._setting("adaptive_learning","on")
        self._runtime_microphone_device=self._setting("microphone_device","default")
        self._runtime_mic_sensitivity=self._setting("mic_sensitivity","normal")
        self._runtime_voice_enabled=self._setting("voice_enabled","on")
        self._runtime_meeting_voice_notifications=self._setting("meeting_voice_notifications","on")
        self._runtime_meeting_bell_5min=self._setting("meeting_bell_5min","on")
        self._runtime_meeting_notification_minutes=self._setting("meeting_notification_minutes","30,20,10,5")
        self._runtime_meeting_notification_sound=self._setting("meeting_notification_sound","Bell 1")
        self._runtime_appearance_theme=self._setting("appearance_theme","Light")
        self._runtime_accent_color=self._setting("accent_color","Purple")
        self._runtime_font_family=self._setting("interface_font_family","Segoe UI")
        self._runtime_font_size=int(float(self._setting("interface_font_size","13") or 13))
        self._runtime_font_weight=self._setting("interface_font_weight","Regular")
        self._runtime_text_contrast=self._setting("interface_text_contrast","Standard")

    def _set_setting(self,key,value):
        self.db.execute("INSERT OR REPLACE INTO settings(key,value) VALUES(?,?)",(key,str(value)))

    def _resolved_theme(self,theme=None):
        theme=(theme or getattr(self,"_runtime_appearance_theme","Light") or "Light").strip().lower()
        if theme=="system":
            try:
                return "dark" if QApplication.palette().window().color().lightness()<128 else "light"
            except Exception:
                return "light"
        return "dark" if theme=="dark" else "light"

    def _apply_theme(self,theme=None,accent=None):
        theme_name=theme or getattr(self,"_runtime_appearance_theme","Light")
        accent_name=accent or getattr(self,"_runtime_accent_color","Purple")
        app=QApplication.instance()
        if app is not None:
            app.setStyleSheet(build_qss(self._resolved_theme(theme_name),accent_name,getattr(self,"_runtime_font_family","Segoe UI"),getattr(self,"_runtime_font_size",13),getattr(self,"_runtime_font_weight","Regular"),getattr(self,"_runtime_text_contrast","Standard")=="High Contrast"))

    def _preview_theme(self):
        if hasattr(self,"set_theme") and hasattr(self,"set_accent"):
            theme=self.set_theme.currentText(); accent_name=self.set_accent.currentText()
            family=self.set_font_family.currentText() if hasattr(self,"set_font_family") else getattr(self,"_runtime_font_family","Segoe UI")
            size=self.set_font_size.value() if hasattr(self,"set_font_size") else getattr(self,"_runtime_font_size",13)
            weight=self.set_font_weight.currentText() if hasattr(self,"set_font_weight") else getattr(self,"_runtime_font_weight","Regular")
            contrast=self.set_text_contrast.currentText() if hasattr(self,"set_text_contrast") else getattr(self,"_runtime_text_contrast","Standard")
            app=QApplication.instance()
            if app is not None: app.setStyleSheet(build_qss(self._resolved_theme(theme),accent_name,family,size,weight,contrast=="High Contrast"))
            accent=ACCENTS.get(accent_name,ACCENTS["Purple"]); muted="#9aa6b8" if self._resolved_theme(theme)=="dark" else "#73778d"
            current=self.stack.currentIndex() if hasattr(self,"stack") else -1
            for i,b in enumerate(getattr(self,"nav",[])):
                kinds=getattr(self,"nav_kinds",[])
                if i<len(kinds): b.setIcon(make_nav_icon(kinds[i],accent if i==current else muted))
            sub=self.settings_stack.currentIndex() if hasattr(self,"settings_stack") else -1
            for i,b in enumerate(getattr(self,"settings_nav_buttons",[])):
                kinds=getattr(self,"settings_nav_kinds",[])
                if i<len(kinds): b.setIcon(make_nav_icon(kinds[i],"#ffffff" if i==sub else muted))
            if hasattr(self,"task_progress_ring"): self.task_progress_ring.update()

    def _show_settings_page(self,index):
        if hasattr(self,"settings_stack"): self.settings_stack.setCurrentIndex(index)
        section_names=["general","intoy","ai_model","memory","notifications","audio_microphone","backup","system_health"]
        if 0 <= index < len(section_names): self._last_navigation_context=section_names[index]
        accent=ACCENTS.get(getattr(self,"_runtime_accent_color","Purple"),ACCENTS["Purple"]); muted="#9aa6b8" if self._resolved_theme()=="dark" else "#73778d"
        for i,b in enumerate(getattr(self,"settings_nav_buttons",[])):
            active=(i==index); b.setObjectName("settingsNavActive" if active else "settingsNav")
            kinds=getattr(self,"settings_nav_kinds",[])
            if i < len(kinds): b.setIcon(make_nav_icon(kinds[i],"#ffffff" if active else muted))
            b.style().unpolish(b); b.style().polish(b)

    def toggle_default_task_panel(self):
        self.default_panel.setVisible(not self.default_panel.isVisible())
        if self.default_panel.isVisible(): self.refresh_all()

    def _reset_typography_preview(self):
        if hasattr(self,"set_font_family"):
            idx=self.set_font_family.findText("Segoe UI")
            if idx>=0: self.set_font_family.setCurrentIndex(idx)
            else: self.set_font_family.setEditText("Segoe UI")
        if hasattr(self,"set_font_size"): self.set_font_size.setValue(13)
        if hasattr(self,"set_font_weight"): self.set_font_weight.setCurrentText("Regular")
        if hasattr(self,"set_text_contrast"): self.set_text_contrast.setCurrentText("Standard")
        self._preview_theme()

    def save_global_settings(self):
        meeting_minutes=parse_notification_minutes(self.set_meeting_minutes.text()) if hasattr(self,"set_meeting_minutes") else [30,20,10,5]
        if not meeting_minutes:
            QMessageBox.warning(self,"Meeting Notifications","Enter at least one notification time from 1 to 1440 minutes before a meeting."); return
        if hasattr(self,"set_meeting_minutes"): self.set_meeting_minutes.setText(", ".join(str(x) for x in meeting_minutes))
        pairs={
            "start_minimized":"on" if self.set_start_min.isChecked() else "off",
            "confirm_delete":"on" if self.set_confirm_delete.isChecked() else "off",
            "date_format":self.set_date_format.currentText(),
            "appearance_theme":self.set_theme.currentText(),
            "accent_color":self.set_accent.currentText(),
            "interface_font_family":self.set_font_family.currentText().strip() or "Segoe UI",
            "interface_font_size":str(self.set_font_size.value()),
            "interface_font_weight":self.set_font_weight.currentText(),
            "interface_text_contrast":self.set_text_contrast.currentText(),
            "wake_word":"on" if self.set_wake.isChecked() else "off",
            "continuous_voice":"on" if self.set_continuous.isChecked() else "off",
            "voice_enabled":"on" if self.set_voice.isChecked() else "off",
            "followup_seconds":str(self.set_followup.value()),
            "intoy_model":self.set_model.text().strip() or DEFAULT_AI_MODEL,
            "web_enabled":"on" if self.set_web.isChecked() else "off",
            "intoy_ai":"on" if self.set_ai.isChecked() else "off",
            "ollama_keep_alive":self.set_keepalive.currentText(),
            "memory_enabled":"on" if self.set_memory.isChecked() else "off",
            "adaptive_learning":"on" if self.set_adaptive_learning.isChecked() else "off",
            "task_notifications":"on" if self.set_task_notify.isChecked() else "off",
            "meeting_notifications":"on" if self.set_meeting_notify.isChecked() else "off",
            "meeting_voice_notifications":"on" if self.set_meeting_voice_notify.isChecked() else "off",
            "meeting_bell_5min":"on" if self.set_meeting_bell.isChecked() else "off",
            "meeting_notification_minutes":",".join(str(x) for x in meeting_minutes),
            "meeting_notification_sound":self.set_meeting_sound.currentText() if self.set_meeting_sound.currentText() in MEETING_BELL_NAMES else "Bell 1",
            "reminder_notifications":"on" if self.set_rem_notify.isChecked() else "off",
            "daily_summary":"on" if self.set_daily_summary.isChecked() else "off",
            "mic_sensitivity":self.set_sensitivity.currentText(),
            "silence_seconds":str(self.set_silence.value()),
            "max_listen_seconds":str(self.set_maxlisten.value())}
        data=self.mic_device_combo.currentData() if hasattr(self,"mic_device_combo") else None
        pairs["microphone_device"]="default" if data in (None,"default") else str(data)
        for k,v in pairs.items(): self._set_setting(k,v)
        self.db.commit(); self._reload_runtime_settings(); self._apply_theme(); self._preview_theme(); self.speakbox.setChecked(self._runtime_voice_enabled=="on")
        if self._runtime_wake_word=="on": self.start_wake_word()
        else: self.stop_wake_word(); self.wake_btn.setText("Wake: OFF")
        self._refresh_system_health(); self.respond("System settings saved.",follow_up=False)

    def _refresh_mic_devices(self):
        if not hasattr(self,"mic_device_combo"): return
        self.mic_device_combo.clear(); self.mic_device_combo.addItem("System Default","default")
        saved=self._setting("microphone_device","default")
        try:
            import sounddevice as sd
            for i,info in enumerate(sd.query_devices()):
                if info.get("max_input_channels",0)>0: self.mic_device_combo.addItem(f"{i}: {info.get('name','Microphone')}",str(i))
            idx=self.mic_device_combo.findData(str(saved)); self.mic_device_combo.setCurrentIndex(idx if idx>=0 else 0)
        except Exception as ex:
            self._write_debug("Microphone enumeration",ex)

    def _test_microphone(self):
        if not hasattr(self,"mic_level"): return
        data=self.mic_device_combo.currentData(); old=self._runtime_microphone_device; self._runtime_microphone_device="default" if data in (None,"default") else str(data)
        self.mic_level.setValue(0)
        try:
            import sounddevice as sd, numpy as np
            idx,rate=self._get_input_device(); seconds=0.7; sample_rate=int(rate or 16000)
            audio=sd.rec(int(seconds*sample_rate),samplerate=sample_rate,channels=1,dtype="float32",device=idx,blocking=True)
            rms=float(np.sqrt(np.mean(audio**2))) if audio.size else 0.0; level=max(1,min(100,int(rms*650)))
            self.mic_level.setValue(level); QMessageBox.information(self,"Microphone Test",f"Microphone input detected. Level: {level}%")
        except Exception as ex:
            self._write_debug("Microphone test failed",ex); QMessageBox.warning(self,"Microphone Test","KAT could not read from the selected microphone. Check the device and Windows/macOS microphone permission.")
        finally: self._runtime_microphone_device=old

    def _backup_database(self):
        folder=DATA_DIR/"backups"; folder.mkdir(exist_ok=True); dest=folder/f"kat_tracker_{datetime.now().strftime('%Y%m%d_%H%M%S')}.db"
        try:
            self.db.commit(); target=sqlite3.connect(dest); self.db.backup(target); target.close(); QMessageBox.information(self,"Backup Complete",f"Backup created:\n{dest}")
        except Exception as ex: QMessageBox.warning(self,"Backup Failed",str(ex))

    def _restore_database(self):
        src,_=QFileDialog.getOpenFileName(self,"Restore KAT Backup",str(DATA_DIR/"backups"),"SQLite Database (*.db);;All Files (*)")
        if not src: return
        ans=QMessageBox.question(self,"Restore Backup","Restoring will replace the current KAT database. KAT will close after the restore. Continue?",QMessageBox.Yes|QMessageBox.No)
        if ans!=QMessageBox.Yes: return
        try:
            self.db.close(); shutil.copy2(src,DB)
            # An explicit user restore is intentional data recovery, so stamp the current
            # baseline epoch and do not treat the restored file as an automatic old-app upgrade.
            restored=sqlite3.connect(DB)
            restored.execute("CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY,value TEXT)")
            restored.execute("INSERT OR REPLACE INTO settings(key,value) VALUES('data_baseline_epoch',?)",(DATA_BASELINE_EPOCH,))
            restored.commit(); restored.close()
            QMessageBox.information(self,"Restore Complete","Backup restored. Please reopen KAT."); QApplication.quit()
        except Exception as ex: QMessageBox.warning(self,"Restore Failed",str(ex))

    def _open_backup_folder(self):
        folder=DATA_DIR/"backups"; folder.mkdir(exist_ok=True)
        try:
            if platform.system()=="Windows": os.startfile(folder)
            elif platform.system()=="Darwin": subprocess.Popen(["open",str(folder)])
            else: subprocess.Popen(["xdg-open",str(folder)])
        except Exception as ex: QMessageBox.information(self,"Backup Folder",str(folder))

    def _test_ollama(self):
        try:
            req=urllib.request.Request(kat_ollama.OLLAMA_URL+"/api/tags")
            with urllib.request.urlopen(req,timeout=3) as r: data=json.loads(r.read().decode())
            names=[m.get("name","") for m in data.get("models",[])]; QMessageBox.information(self,"Ollama",("Connected.\nModels: "+", ".join(names[:8])) if names else "Connected to Ollama.")
        except Exception as ex: QMessageBox.warning(self,"Ollama","Ollama is not reachable at 127.0.0.1:11434.")
        self._refresh_system_health()

    def _set_health(self,label,ok,text):
        if label is None: return
        label.setText(("✓ " if ok else "⚠ ")+text); label.setObjectName("healthGood" if ok else "healthWarn"); label.style().unpolish(label); label.style().polish(label)

    def _refresh_system_health(self):
        if not hasattr(self,"health_db"): return
        try: ok=self.db.execute("PRAGMA integrity_check").fetchone()[0].lower()=="ok"
        except Exception: ok=False
        self._set_health(self.health_db,ok,"Healthy" if ok else "Needs attention")
        st=kat_ollama.status(self._runtime_intoy_model)
        self._set_health(self.health_ollama,st=="ready",{"ready":f"Ready ({self._runtime_intoy_model})","model_missing":f"Running, model {self._runtime_intoy_model} not downloaded","stopped":"Installed, not running","not_installed":"Not installed"}.get(st,st))
        try: self._get_input_device(); m=True
        except Exception: m=False
        self._set_health(self.health_mic,m,"Available" if m else "No usable input")
        wake_ok=(platform.system()=="Windows" and (BASE/"intoy_wake_windows.ps1").exists())
        wake_text="Supported" if wake_ok else ("Manual Talk in macOS sample" if platform.system()=="Darwin" else "Manual Talk mode")
        self._set_health(self.health_wake,wake_ok,wake_text)
        tts_ok=(platform.system()=="Windows" and (BASE/"intoy_tts_windows.ps1").exists()) or platform.system()=="Darwin"
        self._set_health(self.health_tts,tts_ok,"Available" if tts_ok else "Unavailable")

    def _memory_add(self):
        d=MemoryDialog(self)
        if d.exec()!=QDialog.Accepted or not d.value.toPlainText().strip(): return
        key=d.key.text().strip() or d.value.toPlainText().strip()[:60]
        self._save_memory_fact(key,d.value.toPlainText().strip(),d.category.currentText(),"Settings")

    def _memory_edit(self):
        i=self.id_from(self.memory_table)
        if not i: return
        r=self.db.execute("SELECT * FROM intoy_memory WHERE id=?",(i,)).fetchone(); d=MemoryDialog(self,r)
        if d.exec()!=QDialog.Accepted or not d.value.toPlainText().strip(): return
        key=self._canonical_memory_key(d.key.text().strip() or r["memory_key"]); value=self._clean_memory_value(key,d.value.toPlainText()); category=self._memory_category_for_key(key,d.category.currentText()); now=datetime.now().isoformat(timespec="seconds")
        duplicate=self.db.execute("SELECT id FROM intoy_memory WHERE lower(memory_key)=lower(?) AND id<>? ORDER BY updated_at DESC LIMIT 1",(key,i)).fetchone()
        if duplicate:
            self.db.execute("UPDATE intoy_memory SET memory_value=?,category=?,source='Settings',updated_at=? WHERE id=?",(value,category,now,duplicate["id"])); self.db.execute("DELETE FROM intoy_memory WHERE id=?",(i,))
        else:
            self.db.execute("UPDATE intoy_memory SET memory_key=?,memory_value=?,category=?,updated_at=? WHERE id=?",(key,value,category,now,i))
        self.db.commit(); self.refresh_all()

    def _memory_delete(self):
        i=self.id_from(self.memory_table)
        if not i: return
        if QMessageBox.question(self,"Delete Memory","Delete the selected Intoy memory?",QMessageBox.Yes|QMessageBox.No)!=QMessageBox.Yes: return
        self.db.execute("DELETE FROM intoy_memory WHERE id=?",(i,)); self.db.commit(); self.refresh_all()

    def _clear_conversation(self):
        self._conversation=[]; self._last_task_results=[]; self._last_context_kind=None; self._pending_intoy=None; QMessageBox.information(self,"Intoy","Current conversation context cleared. Long-term memory was not deleted.")

    def _is_stop_command(self,text):
        q=re.sub(r"[^a-z0-9' ]+"," ",(text or "").lower()).strip(); q=re.sub(r"\s+"," ",q)
        return bool(re.fullmatch(r"(?:intoy\s+)?stop(?:\s+now)?|stop\s+intoy|stop\s+now|cancel\s+follow\s*up|end\s+conversation",q))

    def _canonical_memory_key(self,key):
        k=re.sub(r"\s+"," ",(key or "").strip().lower().strip(" .:,-"))
        if k.startswith("my "): k=k[3:].strip()
        aliases={
            "user name":"name","username":"name","full name":"name","my full name":"name",
            "company name":"company","my company name":"company",
            "nickname":"preferred name","what to call me":"preferred name",
            "date of birth":"birthday","dob":"birthday",
            "home address":"address","current address":"address","location":"address",
            "mobile number":"phone number","contact number":"phone number","phone":"phone number",
            "e-mail":"email","email address":"email",
            "job":"occupation","profession":"occupation"
        }
        return aliases.get(k,k or "memory")

    def _clean_memory_value(self,key,value):
        key=self._canonical_memory_key(key); v=re.sub(r"\s+"," ",(value or "").strip().strip(' \"“”'))
        if not v: return ""
        # Upgrade legacy sentence-shaped values into the actual fact value.
        prefixes=[
            rf"^(?:my\s+)?{re.escape(key)}\s+(?:is|are)\s+",
            r"^my\s+(?:full\s+)?name\s+is\s+" if key=="name" else r"$^",
            r"^my\s+(?:home\s+)?address\s+is\s+" if key=="address" else r"$^",
            r"^my\s+(?:date of birth|birthday)\s+is\s+" if key=="birthday" else r"$^",
            r"^my\s+(?:company|company name)\s+is\s+" if key=="company" else r"$^",
            r"^call\s+me\s+" if key=="preferred name" else r"$^",
        ]
        for pat in prefixes:
            nv=re.sub(pat,"",v,flags=re.I).strip(" .")
            if nv!=v.strip(" ."):
                v=nv; break
        return v.strip(" .")

    def _memory_category_for_key(self,key,category="General"):
        key=self._canonical_memory_key(key)
        if str(category or "").lower() in {"person","personal"}: return "Personal"
        if key in {"name","preferred name","address","birthday","age","phone number","email","birthplace","school","children","occupation"}: return "Personal"
        return category or "General"

    def _normalize_existing_memory_rows(self):
        """Migrate legacy ``my name`` / ``My name is ...`` rows without losing facts."""
        try: rows=self.db.execute("SELECT * FROM intoy_memory ORDER BY updated_at DESC,id DESC").fetchall()
        except Exception: return
        seen={}
        for r in rows:
            key=self._canonical_memory_key(r["memory_key"]); value=self._clean_memory_value(key,r["memory_value"]); category=self._memory_category_for_key(key,r["category"])
            if not value: continue
            if key in seen:
                self.db.execute("DELETE FROM intoy_memory WHERE id=?",(r["id"],)); continue
            seen[key]=r["id"]
            self.db.execute("UPDATE intoy_memory SET memory_key=?,memory_value=?,category=? WHERE id=?",(key,value,category,r["id"]))

    def _memory_key_from_statement(self,statement):
        s=statement.strip(" .")
        m=re.match(r"(?i)my\s+([a-z][a-z0-9 _-]{0,35}?)\s+is\s+(.+)",s)
        if m: return self._canonical_memory_key(m.group(1).strip()), m.group(2).strip()
        m=re.match(r"(?i)call\s+me\s+(.+)",s)
        if m: return "preferred name", m.group(1).strip()
        m=re.match(r"(?i)([A-Za-z0-9 _.-]{1,50})\s+is\s+(.+)",s)
        if m: return self._canonical_memory_key(m.group(1).strip()), m.group(2).strip()
        words=re.findall(r"[A-Za-z0-9]+",s); return self._canonical_memory_key(" ".join(words[:7]) or "memory"),s

    def _save_memory_fact(self,key,value,category="General",source="User"):
        if self._runtime_memory_enabled!="on": return None
        key=self._canonical_memory_key(key); value=self._clean_memory_value(key,value); category=self._memory_category_for_key(key,category); now=datetime.now().isoformat(timespec="seconds")
        if not value: return None
        existing=self.db.execute("SELECT id FROM intoy_memory WHERE lower(memory_key)=lower(?) ORDER BY id DESC LIMIT 1",(key,)).fetchone()
        if existing:
            self.db.execute("UPDATE intoy_memory SET memory_value=?,category=?,source=?,updated_at=? WHERE id=?",(value,category,source,now,existing["id"]))
        else:
            self.db.execute("INSERT INTO intoy_memory(memory_key,memory_value,category,source,created_at,updated_at) VALUES(?,?,?,?,?,?)",(key,value,category,source,now,now))
        self.db.commit()
        if "task_table" in self.__dict__: self.refresh_all()
        return key

    def _save_memory_statement(self,statement,source="Voice"):
        fact=self.local_intelligence.extract_stable_fact(statement) if hasattr(self,"local_intelligence") else None
        if fact:
            key,value,category=fact
            return self._save_memory_fact(key,value,category,source)
        key,value=self._memory_key_from_statement(statement)
        return self._save_memory_fact(key,value,"General",source)

    def _memory_by_key(self,*keys):
        canonical=[self._canonical_memory_key(k) for k in keys if k]
        if not canonical: return None
        placeholders=",".join("?" for _ in canonical)
        return self.db.execute(f"SELECT * FROM intoy_memory WHERE lower(memory_key) IN ({placeholders}) ORDER BY updated_at DESC,id DESC LIMIT 1",tuple(k.lower() for k in canonical)).fetchone()

    def _find_memories(self,query,limit=6):
        if self._runtime_memory_enabled!="on": return []
        q=(query or "").lower().strip(); canonical=self._canonical_memory_key(q)
        rows=self.db.execute("SELECT * FROM intoy_memory ORDER BY updated_at DESC,id DESC").fetchall()
        stop={"what","remember","about","intoy","memory","tell","know","does","have","from","your","this","that","please","could","would","who","am"}
        tokens=[x for x in re.findall(r"[a-z0-9]+",q) if len(x)>2 and x not in stop]
        scored=[]
        for r in rows:
            key=(r["memory_key"] or "").lower(); blob=(key+" "+(r["memory_value"] or "").lower())
            score=0
            if key==canonical: score+=20
            if canonical and canonical in key: score+=8
            score+=sum(2 for t in tokens if t in key)
            score+=sum(1 for t in tokens if t in blob)
            if score: scored.append((score,r))
        if not tokens and not scored: return rows[:limit]
        return [r for _,r in sorted(scored,key=lambda x:(-x[0],-(x[1]["id"] or 0)))[:limit]]

    def _relevant_memory_context(self,query):
        rows=self._find_memories(query,6)
        return "\n".join(f"- {r['memory_key']}: {r['memory_value']}" for r in rows)

    def _answer_saved_name(self):
        row=self._memory_by_key("my name","preferred name")
        if not row:
            rows=self._find_memories("my name",3); row=rows[0] if rows else None
        if not row:
            self.respond("I don't have your name saved in my memory yet."); return True
        name=self._clean_memory_value("name",row["memory_value"] or "")
        self.respond(f"Your name is {name}."); return True

    def _answer_memory_summary(self):
        rows=self.db.execute("SELECT * FROM intoy_memory ORDER BY updated_at DESC,id DESC LIMIT 8").fetchall() if self._runtime_memory_enabled=="on" else []
        if not rows: self.respond("I don't have any long-term memories saved about you yet."); return True
        self.respond("Here are some things I remember: "+"; ".join(f"{(r['memory_key'] or 'memory').title()}: {r['memory_value']}" for r in rows)); return True

    def _handle_memory_command(self,raw):
        if self._runtime_memory_enabled!="on": return False
        q=raw.strip()
        save_patterns=[r"^(?:please\s+)?(?:save this to your memory|save to your memory|remember this|remember that|remember)\s*[:,-]?\s*(.+)$",r"^(?:intoy\s+)?don't forget(?: that)?\s+(.+)$"]
        for pat in save_patterns:
            m=re.match(pat,q,re.I)
            if m and m.group(1).strip():
                statement=m.group(1).strip(); key=self._save_memory_statement(statement,"User command"); self.log_intoy(raw,"memory_save",key or ""); self.respond(f"I saved that to my memory: {statement}",state="completed"); return True
        if re.search(r"(?i)^(?:what(?:'s| is) my name|do you remember my name|tell me my name|who am i|what am i called)[?.]*$",q):
            return self._answer_saved_name()
        if re.search(r"(?i)^(?:what do you know about me|what do you remember about me|tell me what you remember about me)[?.]*$",q):
            return self._answer_memory_summary()
        m=re.match(r"(?i)^(?:what do you remember about|what do you know about|tell me what you know about|recall)\s+(.+?)[?.]*$",q)
        if m:
            topic=m.group(1).strip(); rows=self._find_memories(topic,6)
            if not rows: self.respond(f"I don't have a saved memory about {topic}."); return True
            self.respond("I remember: "+"; ".join(r["memory_value"] for r in rows)); return True
        m=re.match(r"(?i)^(?:forget|remove from your memory|delete from your memory)\s+(?:what i told you about\s+)?(.+?)[?.]*$",q)
        if m:
            topic=m.group(1).strip(); rows=self._find_memories(topic,20)
            if not rows: self.respond(f"I don't have a saved memory matching {topic}."); return True
            ids=[r["id"] for r in rows]; self.db.executemany("DELETE FROM intoy_memory WHERE id=?",[(i,) for i in ids]); self.db.commit();
            if "task_table" in self.__dict__: self.refresh_all()
            self.log_intoy(raw,"memory_delete",topic); self.respond(f"I removed the saved memory matching {topic}."); return True
        return False

    def _personal_question_key(self,raw):
        """Return a memory key for questions about the user, or None.

        Personal questions are intentionally handled before web/Ollama routing so
        Intoy never tries to discover private user details online or invent them.
        KAT operational questions (tasks/meetings/reminders/reports) are excluded.
        """
        q=re.sub(r"\s+"," ",(raw or "").lower().replace("’","'")).strip(" ?.!")
        if not q: return None
        if re.search(r"\b(tasks?|meetings?|reminders?|reports?|default tasks?|schedule)\b",q): return None
        direct={
            r"\bwhere do i live\b|\bwhat(?:'s| is) my (?:home )?address\b|\bwhat address do i have\b":"my address",
            r"\bwhat(?:'s| is) my birthday\b|\bwhen is my birthday\b|\bwhat(?:'s| is) my date of birth\b":"my birthday",
            r"\bhow old am i\b|\bwhat(?:'s| is) my age\b":"my age",
            r"\bwhat(?:'s| is) my (?:phone|mobile|contact) number\b":"my phone number",
            r"\bwhat(?:'s| is) my e-?mail(?: address)?\b":"my email",
            r"\bwhat(?:'s| is) my company(?: name)?\b|\bwhere do i work\b":"my company",
            r"\bwhat(?:'s| is) my (?:job|occupation|profession)\b|\bwhat do i do for work\b":"my occupation",
            r"\bwhat(?:'s| is) my name\b|\btell me my name\b|\bwho am i\b":"my name",
            r"\bwhat(?:'s| is) my nickname\b|\bwhat do you call me\b":"preferred name",
            r"\bwhere was i born\b|\bwhat(?:'s| is) my birthplace\b":"my birthplace",
            r"\bwhat school did i (?:attend|go to)\b|\bwhere did i go to school\b|\bwhat(?:'s| is) my school\b":"my school",
        }
        for pat,key in direct.items():
            if re.search(pat,q): return key
        # Generic personal-property questions such as "what is my favorite food?"
        # or "do you know my daughter's name?" are routed to local memory first.
        generic=[
            r"^(?:please\s+)?(?:what(?:'s| is| are)|tell me|do you know|do you remember|can you tell me)\s+my\s+(.+)$",
            r"^(?:please\s+)?who\s+is\s+my\s+(.+)$",
        ]
        for pat in generic:
            m=re.match(pat,q)
            if m:
                topic=re.sub(r"\b(?:again|please)\b$","",m.group(1)).strip(" ?.!")
                if topic and len(topic)<=70: return self._canonical_memory_key("my "+topic)
        m=re.match(r"^(?:how many|do you know how many)\s+([a-z][a-z -]{1,40})\s+do i have$",q)
        if m:
            topic=m.group(1).strip()
            if not re.search(r"\b(?:tasks?|meetings?|reminders?|reports?)\b",topic): return self._canonical_memory_key("my "+topic)
        return None

    def _personal_prompt_label(self,key):
        labels={
            "my address":"address or location","my birthday":"birthday","my age":"age",
            "my phone number":"phone number","my email":"email address","my company":"company",
            "my occupation":"job or occupation","my name":"name","preferred name":"preferred name",
            "my birthplace":"birthplace","my school":"school",
        }
        return labels.get(key,key[3:] if key.startswith("my ") else key)

    def _handle_personal_question(self,raw,key=None):
        key=key or self._personal_question_key(raw)
        if not key: return False
        row=self._memory_by_key(key,"preferred name") if key=="my name" else self._memory_by_key(key)
        if not row:
            # A narrowly matched memory search helps with user-created custom keys
            # while avoiding guesses from unrelated memories.
            candidates=self._find_memories(key,3)
            for candidate in candidates:
                ck=self._canonical_memory_key(candidate["memory_key"])
                if ck==self._canonical_memory_key(key): row=candidate; break
        if row:
            self.log_intoy(raw,"personal_memory_answer",key)
            self.respond(f"I remember: {row['memory_value']}")
            return True
        label=self._personal_prompt_label(key)
        self._pending_intoy={"type":"personal_fact_answer","memory_key":key,"label":label}
        self.log_intoy(raw,"personal_memory_missing",key)
        self.respond(f"I don't have your {label} saved yet. What {label} would you like me to remember?",follow_up=True)
        return True

    def _maybe_learn_stable_fact(self,raw):
        if self._runtime_memory_enabled!="on": return False
        fact=self.local_intelligence.extract_stable_fact(raw)
        if not fact: return False
        key,value,category=fact; self._save_memory_fact(key,value,category,"Natural conversation"); self.log_intoy(raw,"memory_learn",key); self.respond(f"I'll remember that: {value}",state="completed"); return True

    def _handle_local_match(self,raw,match):
        if not match: return False
        kind=match.kind
        if kind=="response": self.log_intoy(raw,"local_answer",match.value[:120]); self.respond(match.value); return True
        if kind=="app_version": self.respond(f"This is KAT Task Tracker V{APP_VERSION} — {APP_EDITION}."); return True
        if kind=="memory_name": return self._answer_saved_name()
        if kind=="memory_summary": return self._answer_memory_summary()
        if kind=="memory_topic":
            rows=self._find_memories(match.value,6)
            self.respond("I remember: "+"; ".join(r["memory_value"] for r in rows) if rows else f"I don't have a saved memory about {match.value}."); return True
        if kind in {"current_time","current_date","current_day"}:
            now=datetime.now().astimezone()
            if kind=="current_time": self.respond(f"The current time is {now.strftime('%I:%M %p')}.")
            else: self.respond(f"Today is {now.strftime('%A, %B %d, %Y')}.")
            return True
        if kind=="repeat":
            last=getattr(self,"_last_intoy_response_text","")
            self.respond(last if last else "I don't have a previous answer to repeat yet."); return True
        if kind=="kat_intent": self._route_intoy_command(raw,None,match.value); return True
        return False

    def _reload_learned_cache(self):
        self._learned_intents={}
        try:
            rows=self.db.execute("SELECT normalized_phrase,intent FROM intoy_learned_expressions WHERE enabled=1").fetchall()
            self._learned_intents={r["normalized_phrase"]:r["intent"] for r in rows}
        except Exception:
            self._learned_intents={}

    def _learned_expression_count(self):
        try: return int(self.db.execute("SELECT COUNT(*) FROM intoy_learned_expressions WHERE enabled=1").fetchone()[0])
        except Exception: return 0

    def _learned_intent(self,raw):
        if getattr(self,"_runtime_adaptive_learning","on")!="on": return None
        norm=self.local_intelligence.normalize(raw)
        intent=getattr(self,"_learned_intents",{}).get(norm)
        if intent:
            try:
                self.db.execute("UPDATE intoy_learned_expressions SET use_count=use_count+1,last_used=? WHERE normalized_phrase=?",(datetime.now().isoformat(timespec="seconds"),norm)); self.db.commit()
            except Exception: pass
        return intent

    def _learn_expression(self,raw,intent,source="Adaptive",confidence=.95):
        # Auto-learning is deliberately limited to non-destructive query/navigation
        # intents. Creation/completion requests may contain one-off content and are
        # never learned automatically.
        safe={"query_task","query_meeting","query_reminder","open_overview","open_report","open_settings","open_tasks","open_meetings","open_reminders","open_general_settings","open_intoy_settings","open_ai_settings","open_memory_settings","open_notification_settings","open_audio_settings","open_backup_settings","open_system_health","open_default_tasks"}
        if getattr(self,"_runtime_adaptive_learning","on")!="on" or intent not in safe or confidence<.90: return False
        norm=self.local_intelligence.normalize(raw)
        if len(norm)<4 or len(norm)>220: return False
        now=datetime.now().isoformat(timespec="seconds")
        try:
            self.db.execute("""INSERT INTO intoy_learned_expressions(normalized_phrase,intent,source,confidence,use_count,created_at,last_used,enabled)
                VALUES(?,?,?,?,0,?,?,1)
                ON CONFLICT(normalized_phrase) DO UPDATE SET intent=excluded.intent,source=excluded.source,confidence=MAX(confidence,excluded.confidence),last_used=excluded.last_used,enabled=1""",
                (norm,intent,source,float(confidence),now,now))
            self.db.commit(); self._reload_learned_cache()
            if hasattr(self,"intelligence_learned_label"): self.intelligence_learned_label.setText(f"Learned expressions: {self._learned_expression_count():,}")
            return True
        except Exception as ex:
            self._write_debug("Adaptive learning failed",ex); return False

    def _rowdict(self,row): return {k:row[k] for k in row.keys()} if row else {}
    def _audit(self,entity_type,entity_id,action,before=None,after=None):
        try:
            self.db.execute("INSERT INTO edit_history(entity_type,entity_id,changed_at,action,before_json,after_json) VALUES(?,?,?,?,?,?)",
                (entity_type,entity_id,datetime.now().isoformat(timespec="seconds"),action,json.dumps(before or {},default=str),json.dumps(after or {},default=str)))
        except Exception: pass
    def _days_label(self,days):
        names=["Mon","Tue","Wed","Thu","Fri","Sat","Sun"]
        vals=[int(x) for x in (days or "").split(',') if x.strip().isdigit()]
        if vals==list(range(7)): return "Mon–Sun"
        if vals==list(range(5)): return "Mon–Fri"
        return ", ".join(names[i] for i in vals if 0<=i<7) or "—"
    def ensure_default_tasks(self,day=None):
        """Materialize due Default Task templates as ordinary task rows exactly once per template/day."""
        day=day or datetime.now().date(); wd=day.weekday(); ds=day.isoformat(); now=datetime.now().isoformat(timespec="seconds")
        templates=self.db.execute("SELECT * FROM default_task_templates WHERE active=1 ORDER BY id").fetchall()
        changed=False
        for t in templates:
            days={int(x) for x in (t["days"] or "").split(',') if x.strip().isdigit()}
            if wd not in days: continue
            cur=self.db.execute("""
                INSERT INTO tasks(title,task_type,due_at,notes,status,created_at,completed_at,participants,recurrence,task_date,task_source,template_id,accomplishment,entered_at,modified_at)
                SELECT ?,?,?,?,?,?,?,?,?,?,?,?,?,?,?
                WHERE NOT EXISTS (SELECT 1 FROM tasks WHERE template_id=? AND task_date=?)
            """,(t["title"],"Normal",ds+"T09:00",t["details"] or "","Pending",now,None,"","Once",ds,"Default",t["id"],"",now,None,t["id"],ds))
            if cur.rowcount: changed=True
        if changed: self.db.commit()
        return changed

    def build(self):
        base=QWidget(); base.setObjectName("appRoot"); self.setCentralWidget(base)
        root=QVBoxLayout(base); root.setContentsMargins(0,0,0,0); root.setSpacing(0)
        self.window_title_bar=ModernTitleBar(self); root.addWidget(self.window_title_bar)
        content=QWidget(); content.setObjectName("contentRoot"); out=QHBoxLayout(content); out.setContentsMargins(0,0,0,0); out.setSpacing(0); root.addWidget(content,1)
        side=QFrame(); side.setObjectName("sidebar"); side.setFixedWidth(224); sv=QVBoxLayout(side); sv.setContentsMargins(17,22,17,18); sv.setSpacing(7)
        brand=QWidget(); bh=QHBoxLayout(brand); bh.setContentsMargins(5,0,0,0); bh.setSpacing(10)
        icon=QLabel(); p=QPixmap(str(BASE/"assets"/"kat_logo.png")); icon.setPixmap(p.scaled(37,37,Qt.KeepAspectRatio,Qt.SmoothTransformation)); bh.addWidget(icon)
        bt=QVBoxLayout(); bt.setSpacing(0); bt.addWidget(self.lab("KAT","logoText")); bt.addWidget(self.lab("KEEP · ASSIST · TRACK","logoSub")); bh.addLayout(bt); bh.addStretch(); sv.addWidget(brand); sv.addSpacing(17)
        nav_items=[("Overview","overview"),("Tasks","tasks"),("Meetings","meetings"),("Reminders","reminders"),("Reports","reports")]
        self.nav_kinds=[]
        for i,(label,kind) in enumerate(nav_items):
            b=QPushButton(label); b.setObjectName("nav"); b.setIcon(make_nav_icon(kind,"#9aa6b8")); b.setIconSize(QSize(21,21)); b.clicked.connect(lambda _,x=i:self.go(x)); sv.addWidget(b); self.nav.append(b); self.nav_kinds.append(kind)
        sv.addSpacing(12); line=QFrame(); line.setObjectName("separator"); line.setFixedHeight(1); sv.addWidget(line); sv.addSpacing(5)
        b=QPushButton("Settings"); b.setObjectName("nav"); b.setIcon(make_nav_icon("settings","#9aa6b8")); b.setIconSize(QSize(21,21)); b.clicked.connect(lambda:self.go(5)); sv.addWidget(b); self.nav.append(b); self.nav_kinds.append("settings")
        sv.addStretch()
        box=QFrame(); box.setObjectName("intoy"); bh2=QHBoxLayout(box); bh2.setContentsMargins(10,9,10,9); bh2.setSpacing(9); self.intoy_side_avatar=IntoyAvatar(52); bh2.addWidget(self.intoy_side_avatar); bvt=QVBoxLayout(); bvt.setSpacing(1); bvt.addWidget(self.lab("Intoy","intoyTitle")); bvt.addWidget(self.lab("Your AI Assistant","intoyText")); bh2.addLayout(bvt); bh2.addStretch(); sv.addWidget(box)
        out.addWidget(side)
        right=QWidget(); rv=QVBoxLayout(right); rv.setContentsMargins(0,0,0,0); rv.setSpacing(0)
        top=QFrame(); top.setObjectName("topbar"); th=QHBoxLayout(top); th.setContentsMargins(24,13,26,13)
        titlebox=QVBoxLayout(); titlebox.setSpacing(0); self.pageTitle=self.lab("Overview","pageTitle"); self.pageSub=self.lab("Your work at a glance","pageSub"); titlebox.addWidget(self.pageTitle); titlebox.addWidget(self.pageSub); th.addLayout(titlebox); th.addStretch(); rv.addWidget(top)
        self.stack=QStackedWidget(); self.stack.addWidget(self.dashboard_page()); self.stack.addWidget(self.tasks_page()); self.stack.addWidget(self.meetings_page()); self.stack.addWidget(self.reminders_page()); self.stack.addWidget(self.reports_page()); self.stack.addWidget(self.settings_page())
        rv.addWidget(self.stack,1); rv.addWidget(self.intoy_bar()); out.addWidget(right,1)
        self._last_task_day=datetime.now().date()

    def lab(self,text,obj): x=QLabel(text); x.setObjectName(obj); return x
    def pagewrap(self):
        w=QWidget(); l=QVBoxLayout(w); l.setContentsMargins(24,20,24,20); l.setSpacing(14); return w,l
    def _metric(self,title,obj):
        c=QFrame(); c.setObjectName(obj); v=QVBoxLayout(c); v.setContentsMargins(18,15,18,15); v.addWidget(self.lab(title,"smallCaps")); n=self.lab("0","big"); v.addWidget(n); return c,n

    def _dashboard_display_name(self):
        """Best-effort local dashboard name; never performs web/AI work."""
        try:
            row=self._memory_by_key("preferred name","my name") if getattr(self,"_runtime_memory_enabled","on")=="on" else None
            if row:
                value=(row["memory_value"] or "").strip()
                m=re.search(r"(?i)(?:call me|my name is)\s+(.+)",value)
                if m: return m.group(1).strip(" .")
                if value and len(value)<=50: return value
        except Exception:
            pass
        return "Boss"

    def _dashboard_card(self,object_name,title,kind,page_index):
        card=ClickableDashboardCard(object_name); card.clicked.connect(lambda:self.go(page_index))
        v=QVBoxLayout(card); v.setContentsMargins(20,17,20,16); v.setSpacing(10)
        top=QHBoxLayout(); icon=QLabel(); accent=ACCENTS.get(getattr(self,"_runtime_accent_color","Purple"),ACCENTS["Purple"]); icon.setPixmap(make_nav_icon(kind,accent).pixmap(30,30)); icon.setFixedSize(34,34); top.addWidget(icon)
        top.addWidget(self.lab(title,"dashCardTitle")); top.addStretch(); arrow=self.lab("›","dashCardTitle"); arrow.setToolTip(f"Open {title}"); top.addWidget(arrow); v.addLayout(top)
        metrics=QHBoxLayout(); metrics.setSpacing(18); labels=[]
        for idx in range(3):
            box=QVBoxLayout(); box.setSpacing(1); number=self.lab("0","dashMetric"); caption=self.lab("—","dashMetricLabel"); box.addWidget(number); box.addWidget(caption); metrics.addLayout(box); labels.append((number,caption))
        metrics.addStretch(); v.addLayout(metrics)
        return card,v,labels

    def dashboard_page(self):
        w,l=self.pagewrap(); l.setSpacing(16)

        # Modern dashboard hero.
        hero=QHBoxLayout(); hero.setSpacing(16)
        hello=QVBoxLayout(); hello.setSpacing(2); self.dash_greeting=self.lab("Good morning, Boss!","dashWelcome"); self.dash_hero_sub=self.lab("Here’s your work overview for today.","dashHeroSub"); hello.addWidget(self.dash_greeting); hello.addWidget(self.dash_hero_sub); hero.addLayout(hello); hero.addStretch()
        clock=QVBoxLayout(); clock.setSpacing(0); self.dash_date=self.lab("","dashMuted"); self.dash_date.setAlignment(Qt.AlignRight); self.dash_time=self.lab("","dashClock"); self.dash_time.setAlignment(Qt.AlignRight); clock.addWidget(self.dash_date); clock.addWidget(self.dash_time); hero.addLayout(clock); l.addLayout(hero)

        # Clickable summary cards.
        cards=QHBoxLayout(); cards.setSpacing(14)
        self.dash_task_card,task_v,self.dash_task_metrics=self._dashboard_card("dashTaskCard","Tasks","tasks",1)
        self.dash_task_metrics[0][1].setText("Pending"); self.dash_task_metrics[1][1].setText("Completed"); self.dash_task_metrics[2][1].setText("Overdue")
        self.dash_task_metrics[1][0].setObjectName("dashMetricGood"); self.dash_task_metrics[2][0].setObjectName("dashMetricWarn")
        self.dash_task_progress=QProgressBar(); self.dash_task_progress.setObjectName("dashProgress"); self.dash_task_progress.setRange(0,100); self.dash_task_progress.setTextVisible(False); task_v.addWidget(self.dash_task_progress)
        cards.addWidget(self.dash_task_card,1)

        self.dash_meeting_card,_,self.dash_meeting_metrics=self._dashboard_card("dashMeetingCard","Meetings","meetings",2)
        self.dash_meeting_metrics[0][1].setText("Today"); self.dash_meeting_metrics[1][1].setText("Tomorrow"); self.dash_meeting_metrics[2][1].setText("This Week")
        cards.addWidget(self.dash_meeting_card,1)

        self.dash_reminder_card,_,self.dash_reminder_metrics=self._dashboard_card("dashReminderCard","Reminders","reminders",3)
        self.dash_reminder_metrics[0][1].setText("Pending"); self.dash_reminder_metrics[1][1].setText("Today"); self.dash_reminder_metrics[2][1].setText("Overdue")
        self.dash_reminder_metrics[2][0].setObjectName("dashMetricWarn")
        cards.addWidget(self.dash_reminder_card,1)
        l.addLayout(cards)

        # Quick actions stay compact and never stretch into oversized controls.
        quick=QHBoxLayout(); quick.setSpacing(10)
        for text,func in [("＋  Add Task",self.new_task),("▣  Add Meeting",self.new_meeting),("◷  Add Reminder",self.new_reminder),("▤  Open Reports",lambda:self.go(4))]:
            b=QPushButton(text); b.setObjectName("quickAction"); b.clicked.connect(func); quick.addWidget(b)
        quick.addStretch(); l.addLayout(quick)

        lower=QHBoxLayout(); lower.setSpacing(14)
        upcoming=QFrame(); upcoming.setObjectName("dashPanel"); uv=QVBoxLayout(upcoming); uv.setContentsMargins(18,15,18,15); uv.setSpacing(8)
        uh=QHBoxLayout(); uh.addWidget(self.lab("Upcoming Today","section")); uh.addStretch(); view=QPushButton("View Tasks"); view.setObjectName("secondary"); view.clicked.connect(lambda:self.go(1)); uh.addWidget(view); uv.addLayout(uh)
        self.today_table=self.table(["TYPE","ITEM","WHEN","STATUS"]); self.today_table.setObjectName("dashboardTable"); self.today_table.setMinimumHeight(220); self.today_table.cellDoubleClicked.connect(self._open_dashboard_item); uv.addWidget(self.today_table,1); lower.addWidget(upcoming,3)

        progress=QFrame(); progress.setObjectName("dashPanel"); pv=QVBoxLayout(progress); pv.setContentsMargins(18,15,18,15); pv.setSpacing(8); pv.addWidget(self.lab("Task Progress","section")); pv.addWidget(self.lab("Today’s completion status","dashMuted")); self.task_progress_ring=TaskProgressRing(self); pv.addWidget(self.task_progress_ring,0,Qt.AlignHCenter); self.dash_progress_detail=self.lab("0 completed · 0 pending · 0 overdue","dashMuted"); self.dash_progress_detail.setAlignment(Qt.AlignCenter); self.dash_progress_detail.setWordWrap(True); pv.addWidget(self.dash_progress_detail); lower.addWidget(progress,1)

        focus=QFrame(); focus.setObjectName("dashPanel"); fv=QVBoxLayout(focus); fv.setContentsMargins(18,15,18,15); fv.setSpacing(8); fv.addWidget(self.lab("Today’s Focus","section")); fv.addWidget(self.lab("Priority work and next meeting","dashMuted")); self.dash_focus=self.lab("Nothing urgent right now.","dashMuted"); self.dash_focus.setWordWrap(True); self.dash_focus.setAlignment(Qt.AlignTop|Qt.AlignLeft); fv.addWidget(self.dash_focus,1); lower.addWidget(focus,1)
        l.addLayout(lower,1)
        return w

    def _open_dashboard_item(self,row,column=0):
        item=self.today_table.item(row,0) if hasattr(self,"today_table") else None
        kind=(item.text().lower() if item else "")
        if "meeting" in kind: self.go(2)
        elif "reminder" in kind: self.go(3)
        else: self.go(1)

    def tasks_page(self):
        w,l=self.pagewrap(); top=QHBoxLayout(); top.addWidget(self.lab("Tasks of the Day","section")); top.addStretch()
        self.task_filter=QComboBox(); self.task_filter.addItems(["Today","All Tasks","Completed"]); self.task_filter.currentTextChanged.connect(lambda:self.refresh_all()); top.addWidget(self.task_filter)
        defaults=QPushButton("⚙ Default Task Settings"); defaults.setObjectName("secondary"); defaults.clicked.connect(self.toggle_default_task_panel); top.addWidget(defaults)
        manual=QPushButton("＋ Manual Accomplishment"); manual.setObjectName("secondary"); manual.clicked.connect(self.manual_task); top.addWidget(manual)
        add=QPushButton("＋ Add Task"); add.setObjectName("primary"); add.clicked.connect(self.new_task); top.addWidget(add); l.addLayout(top)
        cards=QHBoxLayout(); self.task_counts=[]
        for t,obj in [("TASKS TODAY","softViolet"),("COMPLETED","softGreen"),("REMAINING","softAmber"),("DAILY DUTIES","softBlue")]:
            c,n=self._metric(t,obj); self.task_counts.append(n); cards.addWidget(c)
        l.addLayout(cards)
        self.task_table=self.table(["TASK","CATEGORY","PRIORITY","TASK DATE","STATUS","COMPLETED","MODIFIED","ID"]); self.task_table.setColumnHidden(7,True); self.task_table.cellDoubleClicked.connect(lambda *_:self.edit_task()); l.addWidget(self.task_table,1)
        a=QHBoxLayout(); done=QPushButton("✓ Mark Completed"); done.setObjectName("complete"); done.clicked.connect(self.complete_task); edit=QPushButton("✎ Edit"); edit.setObjectName("secondary"); edit.clicked.connect(self.edit_task); hist=QPushButton("History"); hist.setObjectName("secondary"); hist.clicked.connect(lambda:self.show_history("task")); delete=QPushButton("Delete"); delete.setObjectName("danger"); delete.clicked.connect(lambda:self.delete_selected(self.task_table,"tasks")); a.addWidget(done); a.addWidget(edit); a.addWidget(hist); a.addWidget(delete); a.addStretch(); l.addLayout(a)

        self.default_panel=QFrame(); self.default_panel.setObjectName("inlinePanel"); self.default_panel.setVisible(False)
        dv=QVBoxLayout(self.default_panel); dv.setContentsMargins(14,12,14,12); dh=QHBoxLayout(); dh.addWidget(self.lab("Default Task Settings","section")); dh.addStretch(); addd=QPushButton("＋ Add Default Task"); addd.setObjectName("primary"); addd.clicked.connect(self.new_default_task); dh.addWidget(addd); dv.addLayout(dh)
        hint=self.lab("Configure recurring duties here. When a selected weekday arrives, KAT creates the duty in the same Tasks list and Dashboard widget.","muted"); hint.setWordWrap(True); dv.addWidget(hint)
        self.default_table=self.table(["DEFAULT TASK","DAYS","ACTIVE","LAST MODIFIED","ID"]); self.default_table.setColumnHidden(4,True); self.default_table.setMaximumHeight(210); self.default_table.cellDoubleClicked.connect(lambda *_:self.edit_default_task()); dv.addWidget(self.default_table)
        da=QHBoxLayout(); de=QPushButton("✎ Edit"); de.setObjectName("secondary"); de.clicked.connect(self.edit_default_task); dt=QPushButton("Enable / Disable"); dt.setObjectName("secondary"); dt.clicked.connect(self.toggle_default_task); dd=QPushButton("Delete"); dd.setObjectName("danger"); dd.clicked.connect(self.delete_default_task); close=QPushButton("Close"); close.setObjectName("secondary"); close.clicked.connect(lambda:self.default_panel.setVisible(False)); da.addWidget(de); da.addWidget(dt); da.addWidget(dd); da.addStretch(); da.addWidget(close); dv.addLayout(da)
        l.addWidget(self.default_panel)
        return w

    def meetings_page(self):
        w,l=self.pagewrap(); top=QHBoxLayout(); top.addWidget(self.lab("Meetings","section")); top.addStretch(); b=QPushButton("＋ New Meeting"); b.setObjectName("primary"); b.clicked.connect(self.new_meeting); top.addWidget(b); l.addLayout(top)
        self.meeting_table=self.table(["MEETING","PRIORITY","DATE & TIME","PARTICIPANTS","STATUS","MODIFIED","ID"]); self.meeting_table.setColumnHidden(6,True); self.meeting_table.cellDoubleClicked.connect(lambda *_:self.edit_meeting()); l.addWidget(self.meeting_table,1)
        a=QHBoxLayout(); done=QPushButton("✓ Mark Held"); done.setObjectName("complete"); done.clicked.connect(self.complete_meeting); edit=QPushButton("✎ Edit"); edit.setObjectName("secondary"); edit.clicked.connect(self.edit_meeting); hist=QPushButton("History"); hist.setObjectName("secondary"); hist.clicked.connect(lambda:self.show_history("meeting")); delete=QPushButton("Delete"); delete.setObjectName("danger"); delete.clicked.connect(lambda:self.delete_selected(self.meeting_table,"meetings")); a.addWidget(done); a.addWidget(edit); a.addWidget(hist); a.addWidget(delete); a.addStretch(); l.addLayout(a); return w

    def reminders_page(self):
        w,l=self.pagewrap(); top=QHBoxLayout(); top.addWidget(self.lab("Reminders","section")); top.addStretch(); b=QPushButton("＋ New Reminder"); b.setObjectName("primary"); b.clicked.connect(self.new_reminder); top.addWidget(b); l.addLayout(top)
        l.addWidget(self.lab("Use Reminders for anything that must happen on a specific date or time.","muted"))
        self.rem_table=self.table(["REMINDER","REMIND AT","STATUS","MODIFIED","ID"]); self.rem_table.setColumnHidden(4,True); self.rem_table.cellDoubleClicked.connect(lambda *_:self.edit_reminder()); l.addWidget(self.rem_table,1)
        a=QHBoxLayout(); done=QPushButton("✓ Done"); done.setObjectName("complete"); done.clicked.connect(self.complete_reminder); edit=QPushButton("✎ Edit"); edit.setObjectName("secondary"); edit.clicked.connect(self.edit_reminder); hist=QPushButton("History"); hist.setObjectName("secondary"); hist.clicked.connect(lambda:self.show_history("reminder")); delete=QPushButton("Delete"); delete.setObjectName("danger"); delete.clicked.connect(lambda:self.delete_selected(self.rem_table,"reminders")); a.addWidget(done); a.addWidget(edit); a.addWidget(hist); a.addWidget(delete); a.addStretch(); l.addLayout(a); return w

    def reports_page(self):
        w,l=self.pagewrap(); top=QHBoxLayout(); top.addWidget(self.lab("Activity Report","section")); top.addStretch(); self.fromd=QDateEdit(QDate.currentDate()); self.fromd.setCalendarPopup(True); self.tod=QDateEdit(QDate.currentDate()); self.tod.setCalendarPopup(True); run=QPushButton("Generate"); run.setObjectName("primary"); run.clicked.connect(self.refresh_report); top.addWidget(QLabel("From")); top.addWidget(self.fromd); top.addWidget(QLabel("To")); top.addWidget(self.tod); top.addWidget(run); l.addLayout(top)
        self.report_summary=self.lab("","muted"); l.addWidget(self.report_summary); self.report_table=self.table(["TYPE","ITEM","DATE","STATUS","DETAILS","COMPLETED / EVENT","MODIFIED"]); self.report_table.horizontalHeader().setSectionResizeMode(4,QHeaderView.Stretch); l.addWidget(self.report_table,1); return w

    def settings_page(self):
        w,l=self.pagewrap()
        top=QHBoxLayout(); titlebox=QVBoxLayout(); titlebox.setSpacing(1); titlebox.addWidget(self.lab("Settings","settingsHeroTitle")); titlebox.addWidget(self.lab("Customize KAT and Intoy to fit your workflow.","muted")); top.addLayout(titlebox); top.addStretch()
        save=QPushButton("Save Settings"); save.setObjectName("primary"); save.clicked.connect(self.save_global_settings); top.addWidget(save); l.addLayout(top)

        body=QWidget(); bh=QHBoxLayout(body); bh.setContentsMargins(0,0,0,0); bh.setSpacing(14)
        navframe=QFrame(); navframe.setObjectName("settingsNav"); navframe.setFixedWidth(220); nv=QVBoxLayout(navframe); nv.setContentsMargins(12,14,12,14); nv.setSpacing(5)
        nv.addWidget(self.lab("KAT SETTINGS","smallCaps")); nv.addSpacing(4)
        nav_items=[
            ("General","Appearance, startup and behavior","general"),
            ("Intoy","Assistant and conversation","intoy"),
            ("AI & Model","Ollama and web intelligence","ai"),
            ("Memory","Long-term remembered facts","memory"),
            ("Notifications","Tasks, meetings and reminders","notifications"),
            ("Audio / Microphone","Voice input and recognition","audio"),
            ("Backup","Backup and restore","backup"),
            ("System Health","Diagnostics and status","health"),
        ]
        self.settings_nav_buttons=[]; self.settings_nav_kinds=[]
        for i,(name,tip,kind) in enumerate(nav_items):
            b=QPushButton(name); b.setObjectName("settingsNav"); b.setIcon(make_nav_icon(kind,"#9aa6b8")); b.setIconSize(QSize(19,19)); b.setToolTip(tip); b.clicked.connect(lambda _,x=i:self._show_settings_page(x)); nv.addWidget(b); self.settings_nav_buttons.append(b); self.settings_nav_kinds.append(kind)
        nv.addStretch(); about=QFrame(); about.setObjectName("settingsCard"); av=QVBoxLayout(about); av.setContentsMargins(12,10,12,10); av.setSpacing(2); av.addWidget(self.lab("KAT Task Tracker","settingsCardTitle")); av.addWidget(self.lab(f"Version {APP_VERSION} · {APP_EDITION}","muted")); nv.addWidget(about); bh.addWidget(navframe)

        self.settings_stack=QStackedWidget(); bh.addWidget(self.settings_stack,1); l.addWidget(body,1)

        def page(title,subtitle):
            scroll=QScrollArea(); scroll.setWidgetResizable(True); scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
            inner=QWidget(); iv=QVBoxLayout(inner); iv.setContentsMargins(2,2,8,8); iv.setSpacing(12)
            hero=QFrame(); hero.setObjectName("settingsCard"); hv=QVBoxLayout(hero); hv.setContentsMargins(18,14,18,14); hv.setSpacing(2); hv.addWidget(self.lab(title,"settingsHeroTitle")); sub=self.lab(subtitle,"muted"); sub.setWordWrap(True); hv.addWidget(sub); iv.addWidget(hero)
            scroll.setWidget(inner); self.settings_stack.addWidget(scroll); return iv

        def card(parent_layout,title,subtitle=""):
            frame=QFrame(); frame.setObjectName("settingsCard"); cv=QVBoxLayout(frame); cv.setContentsMargins(18,15,18,15); cv.setSpacing(8); cv.addWidget(self.lab(title,"settingsCardTitle"))
            if subtitle:
                st=self.lab(subtitle,"muted"); st.setWordWrap(True); cv.addWidget(st)
            parent_layout.addWidget(frame); return cv

        # General / Appearance
        gv=page("General Settings","Configure KAT's appearance, startup and everyday behavior.")
        c=card(gv,"Application Appearance","Theme changes apply across Dashboard, Tasks, Meetings, Reminders, Reports, Settings and dialogs."); form=QFormLayout(); form.setSpacing(10)
        self.set_theme=QComboBox(); self.set_theme.addItems(["Light","Dark","System"]); self.set_theme.setCurrentText(self._setting("appearance_theme","Light")); self.set_theme.currentTextChanged.connect(lambda *_:self._preview_theme()); form.addRow("Theme",self.set_theme)
        self.set_accent=QComboBox(); self.set_accent.addItems(list(ACCENTS.keys())); self.set_accent.setCurrentText(self._setting("accent_color","Purple")); self.set_accent.currentTextChanged.connect(lambda *_:self._preview_theme()); form.addRow("Accent color",self.set_accent)
        self.set_font_family=QComboBox(); self.set_font_family.setEditable(True)
        try:
            families=sorted(set(QFontDatabase.families()))
        except Exception:
            families=["Segoe UI","Arial","Calibri","Tahoma","Verdana"]
        preferred=[x for x in ["Segoe UI","Arial","Calibri","Tahoma","Verdana"] if x in families]
        remaining=[x for x in families if x not in preferred]
        self.set_font_family.addItems(preferred+remaining)
        saved_font=self._setting("interface_font_family","Segoe UI")
        idx=self.set_font_family.findText(saved_font); self.set_font_family.setCurrentIndex(idx if idx>=0 else 0)
        if idx<0: self.set_font_family.setEditText(saved_font)
        self.set_font_family.currentTextChanged.connect(lambda *_:self._preview_theme()); form.addRow("Interface font",self.set_font_family)
        self.set_font_size=QSpinBox(); self.set_font_size.setRange(10,18); self.set_font_size.setValue(int(float(self._setting("interface_font_size","13") or 13))); self.set_font_size.setSuffix(" px"); self.set_font_size.valueChanged.connect(lambda *_:self._preview_theme()); form.addRow("Base font size",self.set_font_size)
        self.set_font_weight=QComboBox(); self.set_font_weight.addItems(["Regular","Medium","Semi-bold"]); self.set_font_weight.setCurrentText(self._setting("interface_font_weight","Regular")); self.set_font_weight.currentTextChanged.connect(lambda *_:self._preview_theme()); form.addRow("Font weight",self.set_font_weight)
        self.set_text_contrast=QComboBox(); self.set_text_contrast.addItems(["Standard","High Contrast"]); self.set_text_contrast.setCurrentText(self._setting("interface_text_contrast","Standard")); self.set_text_contrast.currentTextChanged.connect(lambda *_:self._preview_theme()); form.addRow("Text contrast",self.set_text_contrast)
        reset_font=QPushButton("Reset Typography"); reset_font.setObjectName("secondary"); reset_font.clicked.connect(self._reset_typography_preview); form.addRow("Typography",reset_font)
        note=self.lab("Typography settings apply to the main KAT interface. Overview dashboard widgets keep their designed typography for consistency and readability.","muted"); note.setWordWrap(True); form.addRow("",note); c.addLayout(form)
        c=card(gv,"Startup and Safety"); form=QFormLayout(); form.setSpacing(10); self.set_start_min=QCheckBox("Start KAT minimized"); self.set_start_min.setChecked(self._setting("start_minimized","off")=="on"); form.addRow("Startup",self.set_start_min); self.set_confirm_delete=QCheckBox("Ask before destructive deletes"); self.set_confirm_delete.setChecked(self._setting("confirm_delete","on")=="on"); form.addRow("Safety",self.set_confirm_delete); self.set_date_format=QComboBox(); self.set_date_format.addItems(["MMM d, yyyy","MMMM d, yyyy","yyyy-MM-dd"]); self.set_date_format.setCurrentText(self._setting("date_format","MMM d, yyyy")); form.addRow("Date display",self.set_date_format); c.addLayout(form); gv.addStretch()

        # Intoy
        iv=page("Intoy Settings","Control how Intoy listens, speaks and continues a conversation.")
        c=card(iv,"Conversation and Voice"); form=QFormLayout(); form.setSpacing(10); self.set_wake=QCheckBox("Enable ‘Hey Intoy’ wake listener where supported"); self.set_wake.setChecked(self._setting("wake_word","on")=="on"); form.addRow("Wake word",self.set_wake); self.set_continuous=QCheckBox("Continue listening for follow-up questions"); self.set_continuous.setChecked(self._setting("continuous_voice","on")=="on"); form.addRow("Conversation",self.set_continuous); self.set_voice=QCheckBox("Speak Intoy responses"); self.set_voice.setChecked(self._setting("voice_enabled","on")=="on"); form.addRow("Voice",self.set_voice); self.set_followup=QSpinBox(); self.set_followup.setRange(5,30); self.set_followup.setValue(int(float(self._setting("followup_seconds","12")))); self.set_followup.setSuffix(" sec"); form.addRow("Follow-up window",self.set_followup); c.addLayout(form)
        c=card(iv,"Adaptive Local Intelligence","Common questions and KAT commands are answered locally first. V1.4 uses a deterministic grammar model instead of a hard-coded phrase estimate.")
        coverage=self.local_intelligence.verified_phrase_coverage()
        self.intelligence_coverage_label=self.lab(f"Verified grammar coverage: {coverage:,}+ natural-language variations","healthGood"); c.addWidget(self.intelligence_coverage_label)
        self.intelligence_learned_label=self.lab(f"Learned expressions: {self._learned_expression_count():,}","muted"); c.addWidget(self.intelligence_learned_label)
        self.set_adaptive_learning=QCheckBox("Enable safe adaptive learning for high-confidence KAT query/navigation wording"); self.set_adaptive_learning.setChecked(self._setting("adaptive_learning","on")=="on"); c.addWidget(self.set_adaptive_learning)
        online=self.lab(f"Online Intelligence: {'ON' if self._setting('web_enabled','on')=='on' else 'OFF'}  •  Local AI: {'ON' if self._setting('intoy_ai','on')=='on' else 'OFF'}","muted"); c.addWidget(online); iv.addStretch()

        # AI
        av=page("AI & Model","Configure local Ollama reasoning and Intoy Online Intelligence for fresh information.")
        c=card(av,"Reasoning and Online Intelligence","Current questions can search the web first; Ollama then reasons over the fresh results when available. Web results still remain usable if Ollama is temporarily offline."); form=QFormLayout(); form.setSpacing(10); self.set_model=QLineEdit(self._setting("intoy_model",DEFAULT_AI_MODEL)); self.set_model.setPlaceholderText(f"Recommended for this computer: {DEFAULT_AI_MODEL}"); form.addRow("Ollama model",self.set_model); self.ai_status_label=self.lab("Checking…","muted"); form.addRow("Intoy AI status",self.ai_status_label); self.ai_setup_btn=QPushButton("Set Up Intoy AI"); self.ai_setup_btn.setObjectName("primary"); self.ai_setup_btn.clicked.connect(lambda: self._start_ai_setup(user_requested=True)); form.addRow("Install / repair",self.ai_setup_btn); self.ai_progress=QProgressBar(); self.ai_progress.setVisible(False); self.ai_progress.setTextVisible(True); form.addRow("",self.ai_progress); self.set_web=QCheckBox("Allow web search for fresh information"); self.set_web.setChecked(self._setting("web_enabled","on")=="on"); form.addRow("Web search",self.set_web); self.set_ai=QCheckBox("Enable local Ollama AI fallback"); self.set_ai.setChecked(self._setting("intoy_ai","on")=="on"); form.addRow("Local AI",self.set_ai); self.set_keepalive=QComboBox(); self.set_keepalive.addItems(["5m","15m","30m","1h"]); self.set_keepalive.setCurrentText(self._setting("ollama_keep_alive","30m")); form.addRow("Keep model warm",self.set_keepalive); test=QPushButton("Test Ollama"); test.setObjectName("secondary"); test.clicked.connect(self._test_ollama); form.addRow("Connection",test); c.addLayout(form); av.addStretch()

        # Memory
        mv=page("Intoy Memory","Review the durable facts and preferences Intoy can recall later.")
        c=card(mv,"Long-term Memory","Stable facts such as your name, company and preferences can be learned locally. Temporary chat remains short-term context."); self.set_memory=QCheckBox("Enable Intoy long-term memory"); self.set_memory.setChecked(self._setting("memory_enabled","on")=="on"); c.addWidget(self.set_memory); self.memory_table=self.table(["KEY","MEMORY","CATEGORY","UPDATED","ID"]); self.memory_table.setColumnHidden(4,True); self.memory_table.horizontalHeader().setSectionResizeMode(1,QHeaderView.Stretch); self.memory_table.setMinimumHeight(250); self.memory_table.cellDoubleClicked.connect(lambda *_:self._memory_edit()); c.addWidget(self.memory_table,1); mh=QHBoxLayout(); ma=QPushButton("＋ Add Memory"); ma.setObjectName("primary"); ma.clicked.connect(self._memory_add); me=QPushButton("✎ Edit"); me.setObjectName("secondary"); me.clicked.connect(self._memory_edit); md=QPushButton("Delete"); md.setObjectName("danger"); md.clicked.connect(self._memory_delete); cc=QPushButton("Clear Conversation Context"); cc.setObjectName("secondary"); cc.clicked.connect(self._clear_conversation); mh.addWidget(ma); mh.addWidget(me); mh.addWidget(md); mh.addStretch(); mh.addWidget(cc); c.addLayout(mh); mv.addStretch()

        # Notifications
        nvpage=page("Notifications","Choose which KAT events should alert you.")
        c=card(nvpage,"Alerts and Daily Summary")
        form=QFormLayout(); form.setSpacing(10)
        self.set_task_notify=QCheckBox("Task notifications"); self.set_task_notify.setChecked(self._setting("task_notifications","on")=="on"); form.addRow("Tasks",self.set_task_notify)
        self.set_meeting_notify=QCheckBox("Meeting notifications"); self.set_meeting_notify.setChecked(self._setting("meeting_notifications","on")=="on"); form.addRow("Meetings",self.set_meeting_notify)
        self.set_rem_notify=QCheckBox("Reminder notifications"); self.set_rem_notify.setChecked(self._setting("reminder_notifications","on")=="on"); form.addRow("Reminders",self.set_rem_notify)
        self.set_daily_summary=QCheckBox("Daily summary notifications"); self.set_daily_summary.setChecked(self._setting("daily_summary","off")=="on"); form.addRow("Daily summary",self.set_daily_summary)
        c.addLayout(form)
        c=card(nvpage,"Meeting Countdown","Set your own reminder times. Use comma-separated minutes; each interval fires once. The closest/final warning can play your selected bell.")
        nf=QFormLayout(); nf.setSpacing(10)
        self.set_meeting_minutes=QLineEdit(self._setting("meeting_notification_minutes","30,20,10,5")); self.set_meeting_minutes.setPlaceholderText("Example: 60, 30, 15, 5"); nf.addRow("Minutes before",self.set_meeting_minutes)
        self.set_meeting_sound=QComboBox(); self.set_meeting_sound.addItems(list(MEETING_BELL_NAMES)); self.set_meeting_sound.setCurrentText(self._setting("meeting_notification_sound","Bell 1")); nf.addRow("Final alert sound",self.set_meeting_sound)
        preview_bell=QPushButton("Preview Bell"); preview_bell.setObjectName("secondary"); preview_bell.clicked.connect(lambda:self._play_meeting_bell(self.set_meeting_sound.currentText(),preview=True)); nf.addRow("Sound preview",preview_bell)
        c.addLayout(nf)
        self.set_meeting_voice_notify=QCheckBox("Let Intoy speak meeting countdown notifications when voice is enabled"); self.set_meeting_voice_notify.setChecked(self._setting("meeting_voice_notifications","on")=="on"); c.addWidget(self.set_meeting_voice_notify)
        self.set_meeting_bell=QCheckBox("Play the selected bell on the final meeting warning"); self.set_meeting_bell.setChecked(self._setting("meeting_bell_5min","on")=="on"); c.addWidget(self.set_meeting_bell)
        bell_note=self.lab("Bell 1–4 are built in. Silent gives a popup/voice notification without a bell. Each meeting can override the default times and sound from its Edit/New Meeting window.","muted"); bell_note.setWordWrap(True); c.addWidget(bell_note)
        nvpage.addStretch()

        # Audio / Microphone
        auv=page("Audio / Microphone","Select and test the device Intoy uses for voice input.")
        c=card(auv,"Microphone and Recognition"); form=QFormLayout(); form.setSpacing(10); self.mic_device_combo=QComboBox(); form.addRow("Microphone device",self.mic_device_combo); refresh=QPushButton("Refresh Devices"); refresh.setObjectName("secondary"); refresh.clicked.connect(self._refresh_mic_devices); form.addRow("Devices",refresh); self.set_sensitivity=QComboBox(); self.set_sensitivity.addItems(["low","normal","high"]); self.set_sensitivity.setCurrentText(self._setting("mic_sensitivity","normal")); form.addRow("Recognition sensitivity",self.set_sensitivity); self.set_silence=QDoubleSpinBox(); self.set_silence.setRange(0.4,2.0); self.set_silence.setSingleStep(0.05); self.set_silence.setDecimals(2); self.set_silence.setValue(float(self._setting("silence_seconds","0.75"))); self.set_silence.setSuffix(" sec"); form.addRow("Silence cutoff",self.set_silence); self.set_maxlisten=QSpinBox(); self.set_maxlisten.setRange(5,30); self.set_maxlisten.setValue(int(float(self._setting("max_listen_seconds","12")))); self.set_maxlisten.setSuffix(" sec"); form.addRow("Maximum listening",self.set_maxlisten); self.mic_level=QProgressBar(); self.mic_level.setRange(0,100); self.mic_level.setValue(0); form.addRow("Input test level",self.mic_level); tm=QPushButton("Test Microphone"); tm.setObjectName("primary"); tm.clicked.connect(self._test_microphone); form.addRow("Microphone test",tm); c.addLayout(form); auv.addStretch()

        # Backup
        bv=page("Backup","Protect your local KAT database and restore it when needed.")
        c=card(bv,"Database Backup and Restore"); form=QFormLayout(); form.setSpacing(10); b1=QPushButton("Backup Now"); b1.setObjectName("primary"); b1.clicked.connect(self._backup_database); form.addRow("Create backup",b1); b2=QPushButton("Restore Backup…"); b2.setObjectName("secondary"); b2.clicked.connect(self._restore_database); form.addRow("Restore",b2); b3=QPushButton("Open Backup Folder"); b3.setObjectName("secondary"); b3.clicked.connect(self._open_backup_folder); form.addRow("Backup folder",b3); c.addLayout(form)
        c=card(bv,"Start Fresh","Run the first-run welcome again, or erase everything in Kat and start empty. Reset always makes a backup first, and keeps your settings.")
        form=QFormLayout(); form.setSpacing(10); b4=QPushButton("Run Welcome Again"); b4.setObjectName("secondary"); b4.clicked.connect(self._show_welcome); form.addRow("Welcome",b4)
        b5=QPushButton("Reset All Data…"); b5.setObjectName("danger"); b5.clicked.connect(self._reset_all_data); form.addRow("Erase everything",b5); c.addLayout(form); bv.addStretch()

        # System Health
        sv=page("System Health","Check the components KAT and Intoy rely on.")
        c=card(sv,"Diagnostics and Status"); form=QFormLayout(); form.setSpacing(10); self.health_db=self.lab("Checking…","muted"); self.health_ollama=self.lab("Checking…","muted"); self.health_mic=self.lab("Checking…","muted"); self.health_wake=self.lab("Checking…","muted"); self.health_tts=self.lab("Checking…","muted"); form.addRow("Database",self.health_db); form.addRow("Ollama",self.health_ollama); form.addRow("Microphone",self.health_mic); form.addRow("Hey Intoy",self.health_wake); form.addRow("TTS / Speech",self.health_tts); info=self.lab(f"KAT V{APP_VERSION} {APP_EDITION}  •  {platform.system()} {platform.release()}  •  Database: {DB}","muted"); info.setWordWrap(True); form.addRow("About",info); diag=QPushButton("Run Diagnostics"); diag.setObjectName("primary"); diag.clicked.connect(self._refresh_system_health); form.addRow("System health",diag); c.addLayout(form)
        c=card(sv,"Updates","Kat checks GitHub for new versions and always asks before installing. Your tasks, meetings and Intoy's memory are kept.")
        form=QFormLayout(); form.setSpacing(10); form.addRow("Installed version",self.lab(APP_VERSION,"muted"))
        self.update_status=self.lab("Not checked yet","muted"); self.update_status.setWordWrap(True); form.addRow("Status",self.update_status)
        self.update_btn=QPushButton("Check for Updates"); self.update_btn.setObjectName("primary"); self.update_btn.clicked.connect(lambda: self._check_for_updates(user=True)); form.addRow("",self.update_btn)
        self.set_auto_update=QCheckBox("Check for updates when Kat starts"); self.set_auto_update.setChecked(self._setting("auto_update_check","on")=="on")
        self.set_auto_update.toggled.connect(lambda on: (self._set_setting("auto_update_check","on" if on else "off"), self.db.commit())); form.addRow("Automatic check",self.set_auto_update)
        c.addLayout(form); sv.addStretch()

        self._show_settings_page(0)
        return w

    def intoy_bar(self):
        f=QFrame(); f.setObjectName("intoy"); h=QHBoxLayout(f); h.setContentsMargins(14,7,18,7); h.setSpacing(10)
        self.intoy_avatar=IntoyAvatar(48); h.addWidget(self.intoy_avatar)
        textbox=QVBoxLayout(); textbox.setSpacing(0); textbox.addWidget(self.lab("Intoy","intoyTitle")); self.intoy_msg=QTextEdit(); self.intoy_msg.setObjectName("intoyResponse"); self.intoy_msg.setReadOnly(True); self.intoy_msg.setPlainText("Ready, Boss."); self.intoy_msg.setFixedHeight(48); self.intoy_msg.setMinimumWidth(180); self.intoy_msg.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded); self.intoy_msg.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff); textbox.addWidget(self.intoy_msg); h.addLayout(textbox,1)
        self.cmd=QLineEdit(); self.cmd.setObjectName("intoyInput"); self.cmd.setPlaceholderText('Ask Intoy or say “Hey Intoy”'); self.cmd.setMinimumWidth(220); self.cmd.setMaximumWidth(340); self.cmd.returnPressed.connect(self.ask_intoy); h.addWidget(self.cmd,0)
        self.speakbox=QCheckBox("Voice"); self.speakbox.setChecked(self._runtime_voice_enabled=="on"); self.speakbox.setStyleSheet("color:#d9d3ef;background:transparent;"); self.speakbox.setFixedWidth(72); h.addWidget(self.speakbox)
        self.mic=QPushButton("🎙 Talk"); self.mic.setObjectName("intoyBtn"); self.mic.setFixedWidth(112); self.mic.clicked.connect(self.listen_intoy); h.addWidget(self.mic)
        self.wake_btn=QPushButton("Wake: "+self._runtime_wake_word.upper()); self.wake_btn.setObjectName("intoyBtn"); self.wake_btn.setFixedWidth(128); self.wake_btn.clicked.connect(self.toggle_wake_word); h.addWidget(self.wake_btn)
        self.stop_btn=QPushButton("■ Stop"); self.stop_btn.setObjectName("stopIntoy"); self.stop_btn.setFixedWidth(104); self.stop_btn.clicked.connect(self.stop_intoy); self.stop_btn.setEnabled(False); h.addWidget(self.stop_btn)
        self.resize_grip=QSizeGrip(f); self.resize_grip.setFixedSize(14,14); h.addWidget(self.resize_grip,0,Qt.AlignBottom)
        return f

    def table(self,heads):
        t=QTableWidget(0,len(heads)); t.setHorizontalHeaderLabels(heads); t.horizontalHeader().setSectionResizeMode(0,QHeaderView.Stretch)
        for i in range(1,len(heads)): t.horizontalHeader().setSectionResizeMode(i,QHeaderView.ResizeToContents)
        t.setAlternatingRowColors(True); t.setSelectionBehavior(QAbstractItemView.SelectRows); t.setSelectionMode(QAbstractItemView.SingleSelection); t.setEditTriggers(QAbstractItemView.NoEditTriggers); return t
    def go(self,i):
        titles=[("Overview","Your work at a glance"),("Tasks","Your work for today"),("Meetings","Scheduled discussions and outcomes"),("Reminders","Date and time alerts"),("Reports","Accomplishments and activity history"),("Settings","System-wide KAT and Intoy configuration")]
        i=max(0,min(int(i),len(titles)-1))
        self.stack.setCurrentIndex(i); self.pageTitle.setText(titles[i][0]); self.pageSub.setText(titles[i][1])
        main_context=["overview","tasks","meetings","reminders","reports","settings"][i]
        self._last_navigation_context=main_context
        accent=ACCENTS.get(getattr(self,"_runtime_accent_color","Purple"),ACCENTS["Purple"])
        muted="#9aa6b8" if self._resolved_theme()=="dark" else "#73778d"
        for x,b in enumerate(self.nav):
            active=(x==i); b.setObjectName("navActive" if active else "nav")
            if x < len(getattr(self,"nav_kinds",[])): b.setIcon(make_nav_icon(self.nav_kinds[x],accent if active else muted))
            b.style().unpolish(b); b.style().polish(b)
        self.refresh_all()
    def fill(self,t,rows,fields):
        t.setRowCount(len(rows))
        for rr,row in enumerate(rows):
            for c,f in enumerate(fields):
                v=row[f] if isinstance(f,str) else f(row); t.setItem(rr,c,QTableWidgetItem("" if v is None else str(v)))
    def fmt(self,x):
        try: return datetime.fromisoformat(x).strftime("%b %d, %Y  %I:%M %p") if x else "—"
        except Exception: return x or "—"
    def fmt_date(self,x):
        try: return datetime.fromisoformat(x).strftime("%b %d, %Y") if x and "T" in x else datetime.strptime(x,"%Y-%m-%d").strftime("%b %d, %Y")
        except Exception: return x or "—"
    def category(self,r): return {"Default":"Daily Duty","Assigned":"Assigned","Manual":"Manual Entry"}.get(r["task_source"] or "Assigned",r["task_source"] or "Assigned")

    def refresh_all(self):
        if not hasattr(self,"task_table"): return
        now=datetime.now(); today=now.date(); self.ensure_default_tasks(today); ds=today.isoformat()
        all_tasks=self.db.execute("SELECT * FROM tasks ORDER BY task_date DESC, status='Completed', id DESC").fetchall()
        today_tasks=[r for r in all_tasks if r["task_date"]==ds]; done_today=[r for r in today_tasks if r["status"]=="Completed"]; remaining=[r for r in today_tasks if r["status"]!="Completed"]; daily=[r for r in today_tasks if r["task_source"]=="Default"]
        for lab,n in zip(self.task_counts,[len(today_tasks),len(done_today),len(remaining),len(daily)]): lab.setText(str(n))
        flt=self.task_filter.currentText() if hasattr(self,"task_filter") else "Today"
        shown=today_tasks if flt=="Today" else ([r for r in all_tasks if r["status"]=="Completed"] if flt=="Completed" else all_tasks)
        self.fill(self.task_table,shown,["title",self.category,"task_type",lambda r:self.fmt_date(r["task_date"]),"status",lambda r:self.fmt(r["completed_at"]),lambda r:self.fmt(r["modified_at"]),"id"])
        meetings=self.db.execute("SELECT * FROM meetings ORDER BY status='Held',meeting_at").fetchall(); rems=self.db.execute("SELECT * FROM reminders ORDER BY status='Done',remind_at").fetchall()
        self.fill(self.meeting_table,meetings,["title","priority",lambda r:self.fmt(r["meeting_at"]),"participants","status",lambda r:self.fmt(r["modified_at"]),"id"])
        self.fill(self.rem_table,rems,["title",lambda r:self.fmt(r["remind_at"]),"status",lambda r:self.fmt(r["modified_at"]),"id"])
        if hasattr(self,"default_table"):
            temps=self.db.execute("SELECT * FROM default_task_templates ORDER BY active DESC,title COLLATE NOCASE").fetchall(); self.fill(self.default_table,temps,["title",lambda r:self._days_label(r["days"]),lambda r:"Yes" if r["active"] else "No",lambda r:self.fmt(r["modified_at"] or r["created_at"]),"id"])
        if hasattr(self,"memory_table"):
            memories=self.db.execute("SELECT * FROM intoy_memory ORDER BY updated_at DESC,id DESC").fetchall(); self.fill(self.memory_table,memories,[lambda r:(r["memory_key"] or "memory").replace("_"," ").title(),"memory_value","category",lambda r:self.fmt(r["updated_at"]),"id"])
        meet_up=[r for r in meetings if r["status"]!="Held" and self._safe_dt(r["meeting_at"])>=now]; rem_p=[r for r in rems if r["status"]!="Done"]

        # Overview dashboard metrics use real database state and stay cheap enough
        # to refresh every notification tick/navigation change.
        overdue_tasks=[r for r in all_tasks if r["status"]!="Completed" and (r["task_date"] or "9999-99-99")<ds]
        tomorrow=today+timedelta(days=1); week_end=today+timedelta(days=(6-today.weekday()))
        meetings_today=[r for r in meet_up if self._safe_dt(r["meeting_at"]).date()==today]
        meetings_tomorrow=[r for r in meet_up if self._safe_dt(r["meeting_at"]).date()==tomorrow]
        meetings_week=[r for r in meet_up if today<=self._safe_dt(r["meeting_at"]).date()<=week_end]
        reminders_today=[r for r in rem_p if self._safe_dt(r["remind_at"]).date()==today]
        overdue_reminders=[r for r in rem_p if self._safe_dt(r["remind_at"])<now]
        if hasattr(self,"dash_task_metrics"):
            task_values=[len(remaining),len(done_today),len(overdue_tasks)]
            for (number,_),value in zip(self.dash_task_metrics,task_values): number.setText(str(value))
            meeting_values=[len(meetings_today),len(meetings_tomorrow),len(meetings_week)]
            for (number,_),value in zip(self.dash_meeting_metrics,meeting_values): number.setText(str(value))
            reminder_values=[len(rem_p),len(reminders_today),len(overdue_reminders)]
            for (number,_),value in zip(self.dash_reminder_metrics,reminder_values): number.setText(str(value))
            pct=int(round((len(done_today)/len(today_tasks))*100)) if today_tasks else 0
            self.dash_task_progress.setValue(pct)
            self.task_progress_ring.set_values(len(done_today),len(today_tasks),len(overdue_tasks))
            self.dash_progress_detail.setText(f"{len(done_today)} completed · {len(remaining)} pending · {len(overdue_tasks)} overdue")
            hour=now.hour; greeting="Good morning" if hour<12 else ("Good afternoon" if hour<18 else "Good evening")
            self.dash_greeting.setText(f"{greeting}, {self._dashboard_display_name()}!")
            self.dash_date.setText(now.strftime("%A, %B %d, %Y")); self.dash_time.setText(now.strftime("%I:%M %p"))
            focus=[]
            priority=[r for r in remaining if (r["task_type"] or "").lower()=="priority"]
            if priority: focus.append("★ Priority: "+priority[0]["title"])
            elif remaining: focus.append("• Task: "+remaining[0]["title"])
            if meet_up:
                nxt=meet_up[0]; focus.append("▣ Next meeting: "+nxt["title"]+" · "+self._safe_dt(nxt["meeting_at"]).strftime("%b %d, %I:%M %p"))
            self.dash_focus.setText("\n\n".join(focus) if focus else "Nothing urgent right now.")

        items=[]
        for r in today_tasks:
            items.append((datetime.combine(today,datetime.min.time()),self.category(r),r["title"],"Today",r["status"]))
        for r in meetings_today:
            dt=self._safe_dt(r["meeting_at"]); items.append((dt,"Meeting",r["title"],dt.strftime("%I:%M %p"),r["status"]))
        for r in reminders_today:
            dt=self._safe_dt(r["remind_at"]); items.append((dt,"Reminder",r["title"],dt.strftime("%I:%M %p"),r["status"]))
        items.sort(key=lambda x:x[0])
        self.today_table.setRowCount(len(items))
        for i,row in enumerate(items):
            for j,v in enumerate(row[1:]): self.today_table.setItem(i,j,QTableWidgetItem(str(v)))
        self.refresh_report()
    def _safe_dt(self,x):
        try: return datetime.fromisoformat(x)
        except Exception: return datetime.max
    def id_from(self,t,col=None):
        if col is None: col=t.columnCount()-1
        r=t.currentRow(); return int(t.item(r,col).text()) if r>=0 and t.item(r,col) else None

    def new_task(self):
        d=TaskDialog(self)
        if d.exec()!=QDialog.Accepted: return
        title=d.title.text().strip()
        if not title: return QMessageBox.warning(self,"Task Required","Task title cannot be empty.")
        td=d.task_date.date().toPython().isoformat(); now=datetime.now().isoformat(timespec="seconds")
        cur=self.db.execute("INSERT INTO tasks(title,task_type,due_at,notes,status,created_at,completed_at,participants,recurrence,task_date,task_source,template_id,accomplishment,entered_at,modified_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (title,d.priority.currentText(),td+"T09:00",d.notes.toPlainText().strip(),"Pending",now,None,"","Once",td,"Assigned",None,"",now,None)); self._audit("task",cur.lastrowid,"created",{},self._rowdict(self.db.execute("SELECT * FROM tasks WHERE id=?",(cur.lastrowid,)).fetchone())); self.db.commit(); self.refresh_all(); self.respond("Task saved.")
    def manual_task(self):
        d=ManualTaskDialog(self)
        if d.exec()!=QDialog.Accepted: return
        td=d.task_date.date().toPython().isoformat(); now=datetime.now().isoformat(timespec="seconds")
        cur=self.db.execute("INSERT INTO tasks(title,task_type,due_at,notes,status,created_at,completed_at,participants,recurrence,task_date,task_source,template_id,accomplishment,entered_at,modified_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (d.title.text().strip(),d.priority.currentText(),td+"T09:00","","Completed",now,now,"","Once",td,"Manual",None,d.accomplishment.toPlainText().strip(),now,None)); self._audit("task",cur.lastrowid,"manual accomplishment added",{},self._rowdict(self.db.execute("SELECT * FROM tasks WHERE id=?",(cur.lastrowid,)).fetchone())); self.db.commit(); self.refresh_all(); self.respond("Manual accomplishment saved with its work date and entry timestamp.")
    def complete_task_record(self,i,source="User"):
        r=self.db.execute("SELECT * FROM tasks WHERE id=?",(i,)).fetchone()
        if not r: return
        if r["status"]=="Completed": return QMessageBox.information(self,"Already Completed","This task is already completed. Use Edit if you need to correct its details.")
        d=CompleteTaskDialog(r["title"],self,r["accomplishment"] or "")
        if d.exec()!=QDialog.Accepted: return
        before=self._rowdict(r); now=datetime.now().isoformat(timespec="seconds")
        self.db.execute("UPDATE tasks SET status='Completed',accomplishment=?,completed_at=?,modified_at=? WHERE id=?",(d.accomplishment.toPlainText().strip(),now,now,i)); after=self._rowdict(self.db.execute("SELECT * FROM tasks WHERE id=?",(i,)).fetchone()); self._audit("task",i,f"completed via {source}",before,after); self.db.commit(); self.refresh_all(); self.respond("Task completed and accomplishment recorded.")
    def complete_task(self):
        i=self.id_from(self.task_table,7)
        if i: self.complete_task_record(i)
    def edit_task(self):
        i=self.id_from(self.task_table,7)
        if not i: return
        r=self.db.execute("SELECT * FROM tasks WHERE id=?",(i,)).fetchone(); d=EditTaskDialog(r,self)
        if d.exec()!=QDialog.Accepted: return
        before=self._rowdict(r); now=datetime.now().isoformat(timespec="seconds"); new_status=d.status.currentText(); completed=r["completed_at"]
        if r["status"]!="Completed" and new_status=="Completed": completed=now
        elif r["status"]=="Completed" and new_status!="Completed": completed=None
        td=d.task_date.date().toPython().isoformat()
        self.db.execute("UPDATE tasks SET title=?,task_type=?,task_date=?,due_at=?,notes=?,status=?,accomplishment=?,completed_at=?,modified_at=? WHERE id=?",
            (d.title.text().strip(),d.priority.currentText(),td,td+"T09:00",d.notes.toPlainText().strip(),new_status,d.accomplishment.toPlainText().strip(),completed,now,i)); after=self._rowdict(self.db.execute("SELECT * FROM tasks WHERE id=?",(i,)).fetchone()); self._audit("task",i,"edited",before,after); self.db.commit(); self.refresh_all(); self.respond("Task updated. The modification time was recorded.")

    def new_meeting(self):
        d=MeetingDialog(self)
        if d.exec()!=QDialog.Accepted: return
        now=datetime.now().isoformat(timespec="seconds"); cur=self.db.execute("INSERT INTO meetings(title,priority,meeting_at,participants,notes,status,created_at,completed_at,modified_at,notification_minutes,notification_sound) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
            (d.title.text().strip(),d.priority.currentText(),d.when.dateTime().toPython().isoformat(timespec="minutes"),d.people.text().strip(),d.notes.toPlainText().strip(),"Scheduled",now,None,None,d.notify_minutes.text().strip(),"" if d.notify_sound.currentText()=="Default" else d.notify_sound.currentText())); self._audit("meeting",cur.lastrowid,"created",{},self._rowdict(self.db.execute("SELECT * FROM meetings WHERE id=?",(cur.lastrowid,)).fetchone())); self.db.commit(); self.refresh_all(); self.respond("Meeting saved.")
    def edit_meeting(self):
        i=self.id_from(self.meeting_table,6)
        if not i: return
        r=self.db.execute("SELECT * FROM meetings WHERE id=?",(i,)).fetchone(); d=MeetingDialog(self,r)
        if d.exec()!=QDialog.Accepted: return
        before=self._rowdict(r); now=datetime.now().isoformat(timespec="seconds"); status=d.status.currentText(); completed=r["completed_at"]
        if r["status"]!="Held" and status=="Held": completed=now
        elif r["status"]=="Held" and status!="Held": completed=None
        self.db.execute("UPDATE meetings SET title=?,priority=?,meeting_at=?,participants=?,notes=?,status=?,completed_at=?,modified_at=?,notification_minutes=?,notification_sound=? WHERE id=?",
            (d.title.text().strip(),d.priority.currentText(),d.when.dateTime().toPython().isoformat(timespec="minutes"),d.people.text().strip(),d.notes.toPlainText().strip(),status,completed,now,d.notify_minutes.text().strip(),"" if d.notify_sound.currentText()=="Default" else d.notify_sound.currentText(),i)); self.db.execute("DELETE FROM meeting_notification_log WHERE meeting_id=?",(i,)); after=self._rowdict(self.db.execute("SELECT * FROM meetings WHERE id=?",(i,)).fetchone()); self._audit("meeting",i,"edited",before,after); self.db.commit(); self.refresh_all(); self.respond("Meeting updated. The modification time was recorded.")
    def complete_meeting(self):
        i=self.id_from(self.meeting_table,6)
        if not i: return
        r=self.db.execute("SELECT * FROM meetings WHERE id=?",(i,)).fetchone()
        if not r or r["status"]=="Held": return
        before=self._rowdict(r); now=datetime.now().isoformat(timespec="seconds"); self.db.execute("UPDATE meetings SET status='Held',completed_at=?,modified_at=? WHERE id=?",(now,now,i)); after=self._rowdict(self.db.execute("SELECT * FROM meetings WHERE id=?",(i,)).fetchone()); self._audit("meeting",i,"marked held",before,after); self.db.commit(); self.refresh_all(); self.respond("Meeting marked as held.")

    def new_reminder(self):
        d=ReminderDialog(self)
        if d.exec()!=QDialog.Accepted: return
        now=datetime.now().isoformat(timespec="seconds"); cur=self.db.execute("INSERT INTO reminders(title,remind_at,notes,status,created_at,completed_at,modified_at) VALUES(?,?,?,?,?,?,?)",
            (d.title.text().strip(),d.when.dateTime().toPython().isoformat(timespec="minutes"),d.notes.toPlainText().strip(),"Pending",now,None,None)); self._audit("reminder",cur.lastrowid,"created",{},self._rowdict(self.db.execute("SELECT * FROM reminders WHERE id=?",(cur.lastrowid,)).fetchone())); self.db.commit(); self.refresh_all(); self.respond("Reminder saved.")
    def edit_reminder(self):
        i=self.id_from(self.rem_table,4)
        if not i: return
        r=self.db.execute("SELECT * FROM reminders WHERE id=?",(i,)).fetchone(); d=ReminderDialog(self,r)
        if d.exec()!=QDialog.Accepted: return
        before=self._rowdict(r); now=datetime.now().isoformat(timespec="seconds"); status=d.status.currentText(); completed=r["completed_at"]
        if r["status"]!="Done" and status=="Done": completed=now
        elif r["status"]=="Done" and status!="Done": completed=None
        self.db.execute("UPDATE reminders SET title=?,remind_at=?,notes=?,status=?,completed_at=?,modified_at=? WHERE id=?",
            (d.title.text().strip(),d.when.dateTime().toPython().isoformat(timespec="minutes"),d.notes.toPlainText().strip(),status,completed,now,i)); after=self._rowdict(self.db.execute("SELECT * FROM reminders WHERE id=?",(i,)).fetchone()); self._audit("reminder",i,"edited",before,after); self.db.commit(); self.refresh_all(); self.respond("Reminder updated. The modification time was recorded.")
    def complete_reminder(self):
        i=self.id_from(self.rem_table,4)
        if not i: return
        r=self.db.execute("SELECT * FROM reminders WHERE id=?",(i,)).fetchone()
        if not r or r["status"]=="Done": return
        before=self._rowdict(r); now=datetime.now().isoformat(timespec="seconds"); self.db.execute("UPDATE reminders SET status='Done',completed_at=?,modified_at=? WHERE id=?",(now,now,i)); after=self._rowdict(self.db.execute("SELECT * FROM reminders WHERE id=?",(i,)).fetchone()); self._audit("reminder",i,"marked done",before,after); self.db.commit(); self.refresh_all(); self.respond("Reminder marked done.")

    def new_default_task(self):
        d=DefaultTaskDialog(self)
        if d.exec()!=QDialog.Accepted: return
        now=datetime.now().isoformat(timespec="seconds"); cur=self.db.execute("INSERT INTO default_task_templates(title,details,days,active,created_at,modified_at) VALUES(?,?,?,?,?,?)",
            (d.title.text().strip(),d.details.toPlainText().strip(),d.days_value(),1 if d.active.isChecked() else 0,now,None)); self._audit("default_task",cur.lastrowid,"created",{},self._rowdict(self.db.execute("SELECT * FROM default_task_templates WHERE id=?",(cur.lastrowid,)).fetchone())); self.db.commit(); self.ensure_default_tasks(); self.refresh_all(); self.respond("Default task saved.")
    def edit_default_task(self):
        i=self.id_from(self.default_table,4)
        if not i: return
        r=self.db.execute("SELECT * FROM default_task_templates WHERE id=?",(i,)).fetchone(); d=DefaultTaskDialog(self,r)
        if d.exec()!=QDialog.Accepted: return
        before=self._rowdict(r); now=datetime.now().isoformat(timespec="seconds"); self.db.execute("UPDATE default_task_templates SET title=?,details=?,days=?,active=?,modified_at=? WHERE id=?",
            (d.title.text().strip(),d.details.toPlainText().strip(),d.days_value(),1 if d.active.isChecked() else 0,now,i))
        # Future generation uses the new template; today's still-pending instance can safely follow the correction.
        ds=datetime.now().date().isoformat(); self.db.execute("UPDATE tasks SET title=?,notes=?,modified_at=? WHERE template_id=? AND task_date=? AND status='Pending'",(d.title.text().strip(),d.details.toPlainText().strip(),now,i,ds))
        after=self._rowdict(self.db.execute("SELECT * FROM default_task_templates WHERE id=?",(i,)).fetchone()); self._audit("default_task",i,"edited",before,after); self.db.commit(); self.ensure_default_tasks(); self.refresh_all(); self.respond("Default task updated.")
    def toggle_default_task(self):
        i=self.id_from(self.default_table,4)
        if not i: return
        r=self.db.execute("SELECT * FROM default_task_templates WHERE id=?",(i,)).fetchone(); before=self._rowdict(r); now=datetime.now().isoformat(timespec="seconds"); self.db.execute("UPDATE default_task_templates SET active=?,modified_at=? WHERE id=?",(0 if r["active"] else 1,now,i)); after=self._rowdict(self.db.execute("SELECT * FROM default_task_templates WHERE id=?",(i,)).fetchone()); self._audit("default_task",i,"enabled" if after["active"] else "disabled",before,after); self.db.commit(); self.ensure_default_tasks(); self.refresh_all()
    def delete_default_task(self):
        i=self.id_from(self.default_table,4)
        if not i: return
        if self._setting("confirm_delete","on")=="on" and QMessageBox.question(self,"Delete Default Task","Delete this default task template? Existing historical task records will remain.")!=QMessageBox.Yes: return
        r=self.db.execute("SELECT * FROM default_task_templates WHERE id=?",(i,)).fetchone(); self._audit("default_task",i,"deleted",self._rowdict(r),{}); self.db.execute("DELETE FROM default_task_templates WHERE id=?",(i,)); self.db.commit(); self.refresh_all()

    def delete_selected(self,t,table):
        col={"tasks":7,"meetings":6,"reminders":4}[table]; i=self.id_from(t,col)
        if not i: return
        if self._setting("confirm_delete","on")=="on" and QMessageBox.question(self,"Confirm Delete","Delete the selected item? Its audit history will remain.")!=QMessageBox.Yes: return
        entity={"tasks":"task","meetings":"meeting","reminders":"reminder"}[table]; r=self.db.execute(f"SELECT * FROM {table} WHERE id=?",(i,)).fetchone(); self._audit(entity,i,"deleted",self._rowdict(r),{}); self.db.execute(f"DELETE FROM {table} WHERE id=?",(i,))
        if table=="meetings": self.db.execute("DELETE FROM meeting_notification_log WHERE meeting_id=?",(i,))
        self.db.commit(); self.refresh_all()
    def show_history(self,entity):
        if entity=="task": i=self.id_from(self.task_table,7); table="tasks"
        elif entity=="meeting": i=self.id_from(self.meeting_table,6); table="meetings"
        else: i=self.id_from(self.rem_table,4); table="reminders"
        if not i: return
        r=self.db.execute(f"SELECT title FROM {table} WHERE id=?",(i,)).fetchone(); title=r[0] if r else entity.title(); entries=self.db.execute("SELECT * FROM edit_history WHERE entity_type=? AND entity_id=? ORDER BY id DESC",(entity,i)).fetchall(); HistoryDialog(title,entries,self).exec()

    def refresh_report(self):
        if not hasattr(self,"report_table"): return
        a=self.fromd.date().toPython(); b=self.tod.date().toPython(); rows=[]
        for r in self.db.execute("SELECT * FROM tasks ORDER BY task_date,id").fetchall():
            try: d=datetime.strptime(r["task_date"],"%Y-%m-%d").date()
            except Exception: continue
            if a<=d<=b: rows.append((f"Task · {self.category(r)}",r["title"],str(d),r["status"],r["accomplishment"] or r["notes"] or "",self.fmt(r["completed_at"]),self.fmt(r["modified_at"])))
        for r in self.db.execute("SELECT * FROM meetings ORDER BY meeting_at").fetchall():
            try: d=datetime.fromisoformat(r["meeting_at"]).date()
            except Exception: continue
            if a<=d<=b: rows.append(("Meeting",r["title"],str(d),r["status"],r["notes"] or r["participants"] or "",self.fmt(r["meeting_at"]),self.fmt(r["modified_at"])))
        for r in self.db.execute("SELECT * FROM reminders ORDER BY remind_at").fetchall():
            try: d=datetime.fromisoformat(r["remind_at"]).date()
            except Exception: continue
            if a<=d<=b: rows.append(("Reminder",r["title"],str(d),r["status"],r["notes"] or "",self.fmt(r["remind_at"]),self.fmt(r["modified_at"])))
        rows.sort(key=lambda x:(x[2],x[0],x[1]),reverse=True); self.report_table.setRowCount(len(rows))
        for i,row in enumerate(rows):
            for j,v in enumerate(row): self.report_table.setItem(i,j,QTableWidgetItem(str(v)))
        tasks=[x for x in rows if x[0].startswith("Task")]; done=sum(1 for x in tasks if x[3]=="Completed"); manual=sum(1 for x in tasks if "Manual" in x[0]); self.report_summary.setText(f"{len(tasks)} task record(s)  •  {done} completed  •  {manual} manual accomplishment(s)  •  {a} to {b}")

    def set_intoy_state(self,state,message=None):
        self._intoy_state=(state or "idle").lower()
        for name in ("intoy_avatar","intoy_side_avatar"):
            avatar=getattr(self,name,None)
            if avatar is not None: avatar.set_state(self._intoy_state)
        if message and hasattr(self,"intoy_msg"):
            if isinstance(self.intoy_msg,QTextEdit): self.intoy_msg.setPlainText(message)
            else: self.intoy_msg.setText(message)
            self.intoy_msg.setToolTip(message)

    def _perf_mark(self,key):
        self._intoy_perf[key]=time.perf_counter()

    def _perf_elapsed_ms(self,start_key):
        t=self._intoy_perf.get(start_key)
        return int((time.perf_counter()-t)*1000) if t else None

    def _warm_ollama_async(self):
        if self._runtime_intoy_ai!="on": return
        threading.Thread(target=self._warm_ollama_worker,daemon=True).start()

    def _warm_ollama_worker(self):
        try:
            payload=json.dumps({"model":self._runtime_intoy_model,"prompt":"","stream":False,"keep_alive":self._runtime_ollama_keep_alive,"options":{"num_predict":1},**kat_ollama.chat_extras(self._runtime_intoy_model)}).encode()
            req=urllib.request.Request(kat_ollama.OLLAMA_URL+"/api/generate",data=payload,headers={"Content-Type":"application/json"})
            with urllib.request.urlopen(req,timeout=25) as r: r.read()
            self._write_debug("Ollama warmup","ready")
        except Exception as ex:
            self._write_debug("Ollama warmup skipped",ex)

    # ---- Intoy AI setup (Ollama install / start / model download) ----
    AI_STATE_TEXT={
        "checking":"Checking…","ready":"✓ Ready","starting":"Starting Ollama…","not_installed":"Not installed — press Set Up Intoy AI",
        "model_missing":"Model not downloaded — press Set Up Intoy AI","stopped":"Ollama is installed but not running","working":"Setting up…",
        "off":"Turned off in Settings","error":"Setup failed — see message"}

    def _ai_unavailable_message(self):
        if self._runtime_intoy_ai!="on": return "My local AI brain is turned off. Turn on Local AI in Settings → AI & Model."
        if self._ai_setup_running: return "I'm still setting up my AI brain. Tasks, meetings and reminders work now; general questions will work when the setup finishes."
        if self._ai_state in ("not_installed","model_missing","error"): return "My AI brain isn't set up yet. Open Settings → AI & Model and press Set Up Intoy AI. Tasks, meetings and reminders still work."
        return "My local AI brain didn't answer. I'll try to restart it; please ask again in a moment."

    def _set_ai_state(self,state,detail=""):
        self._ai_state=state
        if hasattr(self,"ai_status_label"):
            self.ai_status_label.setText(self.AI_STATE_TEXT.get(state,state)+(f" ({detail})" if detail and state=="ready" else ""))
        if hasattr(self,"ai_setup_btn"):
            self.ai_setup_btn.setEnabled(not self._ai_setup_running)
            self.ai_setup_btn.setText("Repair Intoy AI" if state=="ready" else "Set Up Intoy AI")

    def _start_ai_setup(self,user_requested=False,skip_confirm=False):
        """At launch: start Ollama if installed and warm the model. On request: full install/download."""
        if self._ai_setup_running: return
        if SELF_CHECK and not user_requested: return
        if self._runtime_intoy_ai!="on" and not user_requested: self._set_ai_state("off"); return
        model=self._runtime_intoy_model
        if user_requested and not skip_confirm:
            installed=bool(kat_ollama.find_installed()) or kat_ollama.is_running()
            have=kat_ollama.has_model(model) if kat_ollama.is_running() else False
            if not (installed and have):
                parts=[]
                if not installed: parts.append(f"Ollama (free, about {kat_ollama.INSTALLER_SIZE_GB.get(kat_ollama.system_name(),1):g} GB)")
                if not have: parts.append(f"the AI model {model} (about {kat_ollama.MODEL_SIZES_GB.get(model,5):g} GB)")
                need=kat_ollama.space_needed_gb(model,not installed)
                msg=("Intoy needs "+" and ".join(parts)+" to think. This is a one-time download from Ollama's official site.\n\n"
                     f"Free space needed: about {need:g} GB (you have {kat_ollama.free_disk_gb():.0f} GB).\n"
                     "You can keep using Kat while it downloads.\n\nDownload and set up now?")
                if QMessageBox.question(self,"Set Up Intoy AI",msg)!=QMessageBox.Yes: return
        self._announce_ai_ready=user_requested; self._ai_setup_running=True; self._ai_setup_cancel=threading.Event(); self._set_ai_state("working" if user_requested else "checking")
        if hasattr(self,"ai_progress") and user_requested: self.ai_progress.setVisible(True); self.ai_progress.setRange(0,0)
        threading.Thread(target=self._ai_setup_worker,args=(model,user_requested),daemon=True).start()

    def _safe_emit(self,signal,*args):
        try: signal.emit(*args)
        except (RuntimeError,TypeError): pass  # window already closed while setup was running

    def _ai_setup_worker(self,model,user_requested):
        try:
            if user_requested:
                kat_ollama.ensure_ready(model,progress=lambda t,p: self._safe_emit(self.ai_setup_progress,t,-1.0 if p is None else float(p)),cancel=self._ai_setup_cancel)
            else:
                if not kat_ollama.is_running() and kat_ollama.find_installed():
                    self._safe_emit(self.ai_setup_progress,"Starting Ollama",-1.0); kat_ollama.start()
            st=kat_ollama.status(model)
            if st=="ready": self._warm_ollama_worker()
            self._safe_emit(self.ai_setup_done,st,"")
        except kat_ollama.Cancelled:
            self._safe_emit(self.ai_setup_done,"error","Setup cancelled.")
        except Exception as ex:
            self._write_debug("Intoy AI setup failed",ex); self._safe_emit(self.ai_setup_done,"error",str(ex))

    def _on_ai_setup_progress(self,text,pct):
        if hasattr(self,"ai_status_label"): self.ai_status_label.setText(text+(f" — {pct:.0f}%" if pct>=0 else "…"))
        if hasattr(self,"ai_progress") and self.ai_progress.isVisible():
            if pct<0: self.ai_progress.setRange(0,0)
            else: self.ai_progress.setRange(0,100); self.ai_progress.setValue(int(pct))

    def _on_ai_setup_done(self,state,error):
        self._ai_setup_running=False
        if hasattr(self,"ai_progress"): self.ai_progress.setVisible(False)
        self._set_ai_state(state,self._runtime_intoy_model)
        self._write_debug("Intoy AI status",f"{state} {error}".strip())
        if state=="error" and error:
            QMessageBox.warning(self,"Intoy AI setup",error+"\n\nKat still works for tasks, meetings and reminders. You can retry from Settings → AI & Model.")
        elif state=="ready" and getattr(self,"_announce_ai_ready",False):
            self.respond("My AI brain is ready, Boss.")
        if hasattr(self,"health_ollama"): self._refresh_system_health()

    # ---- First-run welcome and Reset all data ----
    OPERATIONAL_TABLES=("tasks","meetings","reminders","activity_log","edit_history","intoy_memory","intoy_learned_expressions","default_task_templates","meeting_notification_log")

    def _maybe_first_run(self):
        if SELF_CHECK or self._setting("welcome_done","")=="1": return
        has_data=any(self.db.execute(f"SELECT 1 FROM {t} LIMIT 1").fetchone() for t in ("tasks","meetings","reminders","intoy_memory"))
        if has_data:  # an existing user upgrading: never interrupt them with the welcome
            self._set_setting("welcome_done","1"); self.db.commit(); return
        self._show_welcome()

    def _show_welcome(self):
        d=kat_welcome.WelcomeDialog(self)
        accepted=d.exec()==QDialog.Accepted
        self._refresh_mic_devices(); self.refresh_all()
        if not accepted: return False
        name=kat_welcome.first_name(d.result_data.get("name",""))
        if d.result_data.get("setup_ai"): self._start_ai_setup(user_requested=True,skip_confirm=True)
        self.respond(f"Welcome, {name}! I'll call you Boss. I'm ready when you are." if name else "Welcome! I'm ready when you are, Boss.")
        return True

    def _backup_to(self,label):
        folder=DATA_DIR/"backups"; folder.mkdir(exist_ok=True); dest=folder/f"kat_tracker_{label}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.db"
        self.db.commit(); target=sqlite3.connect(dest); self.db.backup(target); target.close(); return dest

    def _reset_all_data(self):
        from PySide6.QtWidgets import QInputDialog
        if QMessageBox.warning(self,"Reset All Data","This erases ALL tasks, meetings, reminders, history and everything Intoy remembers about you.\n\n"
                               "A backup is saved first, and your settings are kept.\n\nContinue?",QMessageBox.Yes|QMessageBox.No,QMessageBox.No)!=QMessageBox.Yes: return False
        text,ok=QInputDialog.getText(self,"Confirm Reset","Type RESET to erase all data:")
        if not ok or text.strip().upper()!="RESET":
            QMessageBox.information(self,"Reset All Data","Nothing was changed."); return False
        try: dest=self._backup_to("before_reset")
        except Exception as ex:
            QMessageBox.warning(self,"Reset All Data",f"The backup failed, so nothing was erased.\n\n{ex}"); return False
        for t in self.OPERATIONAL_TABLES: self.db.execute(f"DELETE FROM {t}")
        try: self.db.execute("DELETE FROM sqlite_sequence WHERE name IN (%s)"%",".join("?"*len(self.OPERATIONAL_TABLES)),self.OPERATIONAL_TABLES)
        except sqlite3.OperationalError: pass
        self._set_setting("welcome_done","0"); self.db.commit()
        self._conversation=[]; self._last_task_results=[]; self._pending_intoy=None
        self.refresh_all(); self._write_debug("Reset all data",str(dest))
        QMessageBox.information(self,"Reset All Data",f"All data was erased. A backup was saved here:\n{dest}")
        self._show_welcome(); return True

    # ---- Updates (GitHub Releases, ask before installing) ----
    def _update_log_path(self): return DATA_DIR/"update.log"

    def _announce_update_result(self):
        if UPDATED_TO:
            self.respond(f"I've been updated to version {UPDATED_TO}. Everything you saved is still here.")
        elif UPDATE_FAILED:
            QMessageBox.warning(self,"Update not installed",f"Kat could not install version {UPDATE_FAILED}, so it kept version {APP_VERSION}. Nothing was lost.\n\nDetails are in:\n{self._update_log_path()}")

    def _check_for_updates(self,user=False):
        if self._update_busy: return
        self._update_busy=True
        if hasattr(self,"update_status"): self.update_status.setText("Checking…")
        if hasattr(self,"update_btn"): self.update_btn.setEnabled(False)
        def work():
            try: self._safe_emit(self.update_checked,kat_updater.check(APP_VERSION),"",user)
            except Exception as ex:
                self._write_debug("Update check failed",ex); self._safe_emit(self.update_checked,None,str(ex),user)
        threading.Thread(target=work,daemon=True).start()

    def _on_update_checked(self,info,error,user):
        self._update_busy=False
        if hasattr(self,"update_btn"): self.update_btn.setEnabled(True)
        stamp=datetime.now().strftime("%b %d, %I:%M %p")
        if error:
            if hasattr(self,"update_status"): self.update_status.setText(f"Couldn't check ({stamp}). Are you online?")
            if user: QMessageBox.warning(self,"Check for Updates","Kat couldn't reach GitHub to check for updates. Check your internet connection and try again.")
            return
        if info is None:
            if hasattr(self,"update_status"): self.update_status.setText(f"✓ Up to date (checked {stamp})")
            if user: QMessageBox.information(self,"Check for Updates",f"You have the latest version of Kat ({APP_VERSION}).")
            return
        if hasattr(self,"update_status"): self.update_status.setText(f"Version {info.version} is available")
        if not user and self._setting("update_skipped_version","")==info.version: return
        self._offer_update(info)

    def _offer_update(self,info):
        box=QMessageBox(self); box.setWindowTitle("Update available"); box.setIcon(QMessageBox.Information)
        box.setText(f"Kat {info.version} is available. You have {APP_VERSION}.")
        box.setInformativeText("What's new:\n"+info.notes)
        installable=kat_updater.is_installed_build() and kat_updater.install_target() is not None
        install=box.addButton("Install now" if installable else "Open download page",QMessageBox.AcceptRole)
        later=box.addButton("Later",QMessageBox.RejectRole); skip=box.addButton("Skip this version",QMessageBox.DestructiveRole)
        box.setDefaultButton(install); box.exec()
        clicked=box.clickedButton()
        if clicked is skip:
            self._set_setting("update_skipped_version",info.version); self.db.commit(); return
        if clicked is not install: return
        if not installable:
            import webbrowser; webbrowser.open(info.page); return
        self._start_update_download(info)

    def _start_update_download(self,info):
        from PySide6.QtWidgets import QProgressDialog
        self._update_cancel=threading.Event(); self._update_busy=True
        dlg=QProgressDialog(f"Downloading Kat {info.version}…","Cancel",0,100,self); dlg.setWindowTitle("Updating Kat"); dlg.setMinimumDuration(0); dlg.setAutoClose(False); dlg.setAutoReset(False)
        dlg.canceled.connect(self._update_cancel.set); dlg.show(); self._update_dialog=dlg
        def work():
            try: self._safe_emit(self.update_downloaded,(info,kat_updater.download(info,progress=lambda t,p: self._safe_emit(self.update_progress,t,-1.0 if p is None else float(p)),cancel=self._update_cancel)),"")
            except kat_updater.Cancelled: self._safe_emit(self.update_downloaded,None,"cancelled")
            except Exception as ex:
                self._write_debug("Update download failed",ex); self._safe_emit(self.update_downloaded,None,str(ex))
        threading.Thread(target=work,daemon=True).start()

    def _on_update_progress(self,text,pct):
        if self._update_dialog is not None and pct>=0: self._update_dialog.setValue(int(pct))

    def _on_update_downloaded(self,result,error):
        self._update_busy=False
        if self._update_dialog is not None: self._update_dialog.close(); self._update_dialog=None
        if error=="cancelled": return
        if error or not result:
            QMessageBox.warning(self,"Update",f"The update could not be downloaded, so nothing was changed.\n\n{error}"); return
        info,package=result
        QMessageBox.information(self,"Update ready",f"Kat will close and reopen in about a minute to finish installing version {info.version}.\n\nYour tasks, meetings and Intoy's memory are kept.")
        try:
            kat_updater.log_line(self._update_log_path(),f"Starting update {APP_VERSION} -> {info.version}")
            kat_updater.apply(package,info,self._update_log_path())
        except Exception as ex:
            QMessageBox.warning(self,"Update",f"The update could not start, so nothing was changed.\n\n{ex}"); return
        self._quit_for_update()

    def _quit_for_update(self):
        try: self.stop_wake_word()
        except Exception: pass
        try: self.db.commit(); self.db.close()
        except Exception: pass
        QApplication.quit()

    def _play_wake_chime(self):
        try:
            import platform
            if platform.system()=="Windows":
                import winsound; winsound.MessageBeep(winsound.MB_OK)
            else:
                QApplication.beep()
        except Exception:
            try: QApplication.beep()
            except Exception: pass

    def _end_voice_session(self):
        self._voice_session=False; self._listening_followup=False; self._after_speech_action=None
        if not self._ai_busy and self._tts_proc is None and not self._mic_lock.locked():
            self.set_intoy_state("idle","Ready, Boss.")
            self.start_wake_word()

    def _schedule_after_response(self,action):
        if action=="followup" and self._voice_session and self._runtime_continuous_voice=="on":
            QTimer.singleShot(260,lambda:self.listen_intoy(followup=True))
        elif action=="wake":
            QTimer.singleShot(220,self.start_wake_word)
        else:
            if not self._voice_session: self.set_intoy_state("idle")

    def speak(self,text):
        if self._runtime_voice_enabled!="on" or not self.speakbox.isChecked() or not text:
            return False
        self._terminate_tts()
        import platform
        try:
            if platform.system()=="Windows":
                script=BASE/"intoy_tts_windows.ps1"
                if not script.exists(): return False
                self._tts_proc=subprocess.Popen(
                    ["powershell","-NoProfile","-ExecutionPolicy","Bypass","-File",str(script),"-Text",text],
                    stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,
                    creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
            elif platform.system()=="Darwin":
                self._tts_proc=subprocess.Popen(["say",text],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
            else:
                return False
            self.set_intoy_state("speaking")
            self.stop_btn.setEnabled(True)
            if not self.tts_timer.isActive(): self.tts_timer.start()
            return True
        except Exception as ex:
            self._write_debug("TTS start failed",ex); self._tts_proc=None; return False

    def _terminate_tts(self):
        proc=self._tts_proc; self._tts_proc=None
        if proc is not None and proc.poll() is None:
            try: proc.terminate()
            except Exception:
                try: proc.kill()
                except Exception: pass

    def _poll_tts(self):
        proc=self._tts_proc
        if proc is None:
            self.tts_timer.stop()
            if not self._ai_busy and not self._mic_lock.locked(): self.stop_btn.setEnabled(False)
            return
        if proc.poll() is not None:
            self._tts_proc=None; self.tts_timer.stop()
            if not self._ai_busy and not self._mic_lock.locked(): self.stop_btn.setEnabled(False)
            action=self._after_speech_action; self._after_speech_action=None
            self._schedule_after_response(action)

    def respond(self,text,speak_text=None,restart_wake=True,follow_up=None,state=None):
        text=(text or "").strip(); spoken=(speak_text if speak_text is not None else text).strip()
        if spoken and "boss" not in spoken.lower(): spoken="Boss, "+spoken[0].lower()+spoken[1:]
        display=text
        if display and "boss" not in display.lower(): display="Boss, "+display[0].lower()+display[1:]
        if not display: display=spoken or "Yes, Boss."
        self.stop_wake_word()
        if isinstance(self.intoy_msg,QTextEdit):
            self.intoy_msg.setPlainText(display); self.intoy_msg.verticalScrollBar().setValue(0)
        else: self.intoy_msg.setText(display)
        self.intoy_msg.setToolTip(display)
        self._last_intoy_response_text=display
        if state: self.set_intoy_state(state)
        if follow_up is None: follow_up=bool(self._voice_session and self._runtime_continuous_voice=="on")
        action="followup" if follow_up else ("wake" if restart_wake else None)
        self._after_speech_action=action
        speaking=self.speak(spoken)
        if not speaking:
            self._after_speech_action=None; self._schedule_after_response(action)

    def stop_intoy(self):
        """Immediately stop speech/listening and invalidate pending AI/follow-up work."""
        self._listen_cancel.set(); self._voice_session=False; self._listening_followup=False; self._pending_intoy=None
        self._ai_job_seq += 1; self._active_ai_job=self._ai_job_seq; self._ai_busy=False; self._after_speech_action=None
        self._terminate_tts()
        if hasattr(self,"tts_timer"): self.tts_timer.stop()
        if hasattr(self,"mic"): self.mic.setEnabled(True); self.mic.setText("🎙 Talk")
        if hasattr(self,"stop_btn"): self.stop_btn.setEnabled(False)
        self.set_intoy_state("idle","Stopped. Ready, Boss.")
        QTimer.singleShot(300,self.start_wake_word)

    def keyPressEvent(self,event):
        if event.key()==Qt.Key_Escape:
            self.stop_intoy()
            event.accept()
            return
        super().keyPressEvent(event)

    def log_intoy(self,command,action,details=""):
        try:
            self.db.execute("INSERT INTO activity_log(created_at,source,command,action,details) VALUES(?,?,?,?,?)",
                (datetime.now().isoformat(timespec="seconds"),"Intoy",command,action,details))
            self.db.commit()
        except Exception: pass

    def _setting(self,key,default=""):
        r=self.db.execute("SELECT value FROM settings WHERE key=?",(key,)).fetchone()
        return r[0] if r else default

    def _system_context(self,memory_context=""):
        now=datetime.now().astimezone()
        base=(
            f"Current local date: {now.strftime('%A, %B %d, %Y')}\n"
            f"Current local time: {now.strftime('%I:%M:%S %p')}\n"
            f"Local timezone: {now.tzname() or 'local system timezone'}\n"
            "Core identity: You are Intoy, the AI assistant inside KAT Task Tracker. Your maker/creator is Jep.\n"
            "These computer-clock values override any date/time remembered by the language model.\n"
            "KAT operational truth rule: tasks, meetings, reminders, schedules, reports and their history come only from the active KAT SQLite database. Never invent, reconstruct, or substitute those records from long-term memory, conversation history, web results, or model knowledge."
        )
        if memory_context: base += "\nRelevant long-term memory:\n"+memory_context
        return base

    def _navigation_intent(self, raw):
        """Resolve KAT page/settings navigation locally with no Ollama/web dependency."""
        q=re.sub(r"\s+"," ",(raw or "").lower().replace("’","'")).strip(" ?.!")
        if not q: return None
        # More specific settings destinations must win before their broader words.
        targets=[
            ("open_system_health", r"\b(?:system health|diagnostics?|diagnostic status|health check)\b"),
            ("open_audio_settings", r"\b(?:audio settings?|microphone settings?|mic settings?|audio / microphone|voice input settings?)\b"),
            ("open_notification_settings", r"\b(?:notification settings?|notifications?|alert settings?|meeting notification settings?)\b"),
            ("open_ai_settings", r"\b(?:ai settings?|ai model|model settings?|ollama settings?|online intelligence settings?|web intelligence settings?)\b"),
            ("open_memory_settings", r"\b(?:memory settings?|intoy memory)\b"),
            ("open_backup_settings", r"\b(?:backup settings?|database backup|restore backup)\b"),
            ("open_intoy_settings", r"\b(?:intoy settings?|assistant settings?|conversation settings?)\b"),
            ("open_general_settings", r"\b(?:general settings?|appearance settings?|theme settings?|accent settings?)\b"),
            ("open_default_tasks", r"\b(?:default task settings?|default tasks?|daily duties?)\b"),
            ("open_overview", r"\b(?:overview|dashboard|home page|home screen)\b"),
            ("open_report", r"\b(?:reports?|activity report)\b"),
            ("open_tasks", r"\b(?:tasks?|tasks? page|task list|my tasks)\b"),
            ("open_meetings", r"\b(?:meetings?|meetings? page|meeting list|my meetings)\b"),
            ("open_reminders", r"\b(?:reminders?|reminders? page|reminder list|my reminders)\b"),
            ("open_settings", r"\bsettings\b"),
        ]
        action=bool(re.search(r"\b(?:open|go to|take me to|navigate to|switch to|bring me to)\b",q))
        location_question=bool(re.search(r"\b(?:where (?:is|are|can i|do i)|how do i get to|where do i change)\b",q))
        # Helpful UI questions route directly to the relevant screen.
        if re.search(r"\b(?:change|set|choose)\b.*\b(?:theme|appearance|accent(?: color)?)\b",q): return "open_general_settings"
        if re.search(r"\b(?:change|select|test|configure)\b.*\b(?:microphone|mic|audio)\b",q): return "open_audio_settings"
        if re.search(r"\b(?:notification|alert)\b.*\b(?:settings|configure|change|turn on|turn off)\b",q): return "open_notification_settings"
        for intent,pat in targets:
            if re.search(pat,q) and (action or location_question): return intent
        # Short follow-ups are allowed only when they are unambiguous UI destinations.
        short={
            "overview":"open_overview","dashboard":"open_overview","home":"open_overview",
            "tasks":"open_tasks","task page":"open_tasks","meetings":"open_meetings","meeting page":"open_meetings",
            "reminders":"open_reminders","reminder page":"open_reminders","reports":"open_report","report":"open_report",
            "settings":"open_settings","general":"open_general_settings","appearance":"open_general_settings","theme":"open_general_settings",
            "intoy settings":"open_intoy_settings","ai":"open_ai_settings","ai model":"open_ai_settings","ollama":"open_ai_settings",
            "memory":"open_memory_settings","notifications":"open_notification_settings","notification settings":"open_notification_settings",
            "microphone":"open_audio_settings","mic":"open_audio_settings","audio":"open_audio_settings","backup":"open_backup_settings",
            "system health":"open_system_health","diagnostics":"open_system_health","default tasks":"open_default_tasks",
        }
        if q in short:
            # Main pages are safe from anywhere; bare settings-subsection words are
            # treated as navigation when the user is already in Settings.
            intent=short[q]
            if intent in {"open_overview","open_tasks","open_meetings","open_reminders","open_report","open_settings"}: return intent
            if getattr(self,"_last_navigation_context","") in {"settings","general","intoy","ai_model","memory","notifications","audio_microphone","backup","system_health"}: return intent
        return None

    def _navigate_intoy(self,intent):
        main={
            "open_overview":(0,None,"Overview"),"open_tasks":(1,None,"Tasks"),"open_meetings":(2,None,"Meetings"),
            "open_reminders":(3,None,"Reminders"),"open_report":(4,None,"Reports"),"open_settings":(5,None,"Settings"),
            "open_general_settings":(5,0,"General Settings"),"open_intoy_settings":(5,1,"Intoy Settings"),
            "open_ai_settings":(5,2,"AI & Model Settings"),"open_memory_settings":(5,3,"Intoy Memory"),
            "open_notification_settings":(5,4,"Notification Settings"),"open_audio_settings":(5,5,"Audio / Microphone Settings"),
            "open_backup_settings":(5,6,"Backup Settings"),"open_system_health":(5,7,"System Health"),
        }
        if intent=="open_default_tasks":
            self.go(1); self.default_panel.setVisible(True); self.respond("I opened Tasks and Default Task Settings."); return True
        target=main.get(intent)
        if not target: return False
        page,sub,label=target; self.go(page)
        if sub is not None: self._show_settings_page(sub)
        self.log_intoy(label,intent); self.respond(f"I opened {label}.")
        return True

    def _answer_system_question(self, raw):
        q=raw.lower().strip()
        if re.search(r"\b(who (?:made|created|built) you|who is your (?:maker|creator)|your creator|your maker)\b",q):
            self.respond("My maker and creator is Jep."); return True
        if re.search(r"\b(task|tasks|meeting|meetings|reminder|reminders)\b",q): return False
        now=datetime.now().astimezone()
        if re.search(r"\b(what(?:'s| is)?\s+(?:the\s+)?date|what date|date today|today'?s date)\b",q): self.respond(f"Today is {now.strftime('%A, %B %d, %Y')}."); return True
        if re.search(r"\b(what day is it|what day is today|day today)\b",q): self.respond(f"Today is {now.strftime('%A, %B %d, %Y')}."); return True
        if re.search(r"\b(what(?:'s| is)?\s+(?:the\s+)?time|current time|time now)\b",q): self.respond(f"The current time is {now.strftime('%I:%M %p')}."); return True
        return False

    def _ollama_intent(self,raw):
        """Worker-safe language intent parser. No SQLite or QWidget access."""
        if self._runtime_intoy_ai!="on": return None
        schema={"type":"object","properties":{
            "intent":{"type":"string","enum":["create_task","complete_task","delete_task","create_meeting","delete_meeting","create_reminder","delete_reminder","query_task","query_meeting","query_reminder","open_overview","open_report","open_settings","open_tasks","open_meetings","open_reminders","open_general_settings","open_intoy_settings","open_ai_settings","open_memory_settings","open_notification_settings","open_audio_settings","open_backup_settings","open_system_health","open_default_tasks","unknown"]},
            "title":{"type":"string"},"participants":{"type":"array","items":{"type":"string"}},"date_scope":{"type":"string","enum":["today","tomorrow","yesterday","next","specific","none"]},"date_text":{"type":"string"},"time_text":{"type":"string"},
            "priority":{"type":"boolean"},"daily":{"type":"boolean"},"status":{"type":"string","enum":["pending","completed","held","done","any"]},
            "query_kind":{"type":"string","enum":["list","count","next","time","details","any"]},"needs_web":{"type":"boolean"},"web_query":{"type":"string"}},
            "required":["intent","title","participants","date_scope","date_text","time_text","priority","daily","status","query_kind","needs_web","web_query"]}
        system=f"""You are Intoy's strict intent router for KAT Task Tracker.
{self._system_context()}
Return only JSON matching the schema.
Classification priority for creation commands: if the user says meeting, the intent is create_meeting; if reminder/remind me, create_reminder; if task, create_task. Never classify a meeting as a task.
Tasks are date-based work items, not timed alarms. Default routine duties are configured inside the Tasks page by weekday. Timed/date alerts belong to Reminders.
Use complete_task only for an explicit command to finish a specific task, not for questions about completed tasks.
Use delete_task, delete_meeting, or delete_reminder only when the user explicitly asks to delete, remove, erase, or cancel that KAT record. The app will find the record and require confirmation before changing anything.
Use KAT intents only for the user's own tasks, meetings, reminders, reports or navigation. KAT navigation includes Overview, Tasks, Meetings, Reminders, Reports, Settings, General, Intoy, AI & Model, Memory, Notifications, Audio/Microphone, Backup, System Health and Default Task Settings. For general knowledge/conversation, intent=unknown. needs_web=true only when fresh internet information is required. Never invent missing fields."""
        payload=json.dumps({"model":self._runtime_intoy_model,"stream":False,"format":schema,"keep_alive":self._runtime_ollama_keep_alive,"options":{"temperature":0,"num_predict":110,"num_ctx":2048},**kat_ollama.chat_extras(self._runtime_intoy_model),"messages":[{"role":"system","content":system},{"role":"user","content":raw}]}).encode()
        req=urllib.request.Request(kat_ollama.OLLAMA_URL+"/api/chat",data=payload,headers={"Content-Type":"application/json"})
        try:
            with urllib.request.urlopen(req,timeout=16) as r: outer=json.loads(r.read().decode())
            data=json.loads(kat_ollama.strip_thinking(outer["message"]["content"])); return data if isinstance(data,dict) else None
        except Exception as ex: self._write_debug("Ollama intent failed",ex); return None
    def _query_intoy(self,kind,raw,ai=None):
        self._remember_query(kind,raw)
        q=raw.lower(); ai=ai or {}; now=datetime.now(); self.ensure_default_tasks(now.date())
        if kind=="task":
            rows=self.db.execute("SELECT * FROM tasks ORDER BY task_date,id").fetchall(); done="Completed"
            status=ai.get("status","any")
            if re.search(r"\b(completed|complete|finished|done)\b",q): status="completed"
            elif status=="any" and not re.search(r"\b(all|history|previous|past)\b",q): status="pending"
            if status=="completed": rows=[r for r in rows if r["status"]==done]
            elif status=="pending": rows=[r for r in rows if r["status"]!=done]
            scope,rng=self._query_scope(q,raw,ai)
            if rng: rows=[r for r in rows if rng[1].isoformat()<=(r["task_date"] or "")<=rng[2].isoformat()]
            self._last_task_results=list(rows[:12]); self._last_context_kind="task"
            if scope=="next":
                future=[r for r in rows if (r["task_date"] or "9999-99-99")>=now.date().isoformat()]; rows=future[:1]
            self._last_task_results=list(rows[:12]); self._last_context_kind="task"
            when_word=f" {rng[0]}" if rng else ""
            if not rows: return self.respond(f"You don't have any matching tasks{when_word}.")
            qkind=ai.get("query_kind","any"); qkind="count" if re.search(r"\bhow many\b",q) else qkind
            def desc(r):
                cat=self.category(r); d="" if rng and rng[1]==rng[2] else f" on {self.fmt_date(r['task_date'])}"; return f"{r['title']} ({cat}){d}, {r['status'].lower()}"
            if scope=="next" or qkind=="next": return self.respond(f"Your next task is {desc(rows[0])}.")
            if qkind=="count": return self.respond(f"You have {len(rows)} matching task{'' if len(rows)==1 else 's'}{when_word}.")
            details="; ".join(desc(r) for r in rows[:6]); extra=f" You also have {len(rows)-6} more." if len(rows)>6 else ""; return self.respond(f"You have {len(rows)} matching task{'' if len(rows)==1 else 's'}{when_word}: {details}.{extra}")

        table,timecol,done=("meetings","meeting_at","Held") if kind=="meeting" else ("reminders","remind_at","Done")
        status=ai.get("status","any")
        if re.search(r"\b(completed|complete|finished|done|held)\b",q): status=done.lower()
        elif status=="any" and not re.search(r"\b(all|history|previous|past)\b",q): status="pending"
        rows=self.db.execute(f"SELECT * FROM {table} ORDER BY {timecol}").fetchall(); date_field=timecol
        if status in ("completed","held","done"): rows=[r for r in rows if r["status"]==done]
        elif status=="pending": rows=[r for r in rows if r["status"]!=done]
        scope,rng=self._query_scope(q,raw,ai)
        if rng: rows=[r for r in rows if rng[1]<=self._safe_dt(r[timecol]).date()<=rng[2]]
        people=[str(x).strip().lower() for x in ai.get("participants",[]) if str(x).strip()]
        if people and kind=="meeting": rows=[r for r in rows if all(p in (r["participants"] or "").lower() for p in people)]
        if scope=="next": rows=[r for r in rows if self._safe_dt(r[timecol])>=now][:1]
        plural="meetings" if kind=="meeting" else "reminders"; singular=kind; when_word=f" {rng[0]}" if rng else ""
        if not rows: return self.respond(f"You don't have any matching {plural}{when_word}.")
        def describe(r):
            dt=self._safe_dt(r[timecol]); datepart="" if rng and rng[1]==rng[2] else f" on {dt.strftime('%B %d')}"; at=f" at {dt.strftime('%I:%M %p')}"; who=f" with {r['participants']}" if kind=="meeting" and r["participants"] else ""; return f"{r['title']}{who}{datepart}{at}"
        qkind=ai.get("query_kind","any"); qkind="count" if re.search(r"\bhow many\b",q) else qkind
        if scope=="next" or qkind=="next": return self.respond(f"Your next {singular} is {describe(rows[0])}.")
        if qkind=="count": return self.respond(f"You have {len(rows)} matching {singular if len(rows)==1 else plural}{when_word}.")
        details="; ".join(describe(r) for r in rows[:6]); extra=f" You also have {len(rows)-6} more." if len(rows)>6 else ""; self.respond(f"You have {len(rows)} matching {singular if len(rows)==1 else plural}{when_word}: {details}.{extra}")
    # ---- Dates in questions, and follow-ups like "how about tomorrow?" ----
    DATE_PHRASE_RX=(r"\b(?:the\s+)?day after tomorrow\b|\btomorrow\b|\btoday\b|\btonight\b|\byesterday\b|\b(?:this|next|last)\s+week\b"
                    r"|\b(?:this\s+|next\s+|on\s+)?(?:monday|tuesday|wednesday|thursday|friday|saturday|sunday)\b"
                    r"|\b(?:on\s+)?(?:january|february|march|april|may|june|july|august|september|october|november|december|jan|feb|mar|apr|jun|jul|aug|sep|sept|oct|nov|dec)\s+\d{1,2}(?:st|nd|rd|th)?\b"
                    r"|\b\d{1,2}[/-]\d{1,2}(?:[/-]\d{2,4})?\b")
    FOLLOWUP_TTL_SECONDS=600

    def _date_range_from_text(self,raw):
        """(label, start_date, end_date) for a date/week mentioned in the text, else None."""
        q=(raw or "").lower(); now=datetime.now().date()
        if re.search(r"\bday after tomorrow\b",q): d=now+timedelta(days=2); return f"on {d.strftime('%A, %B')} {d.day}",d,d
        if "yesterday" in q: return "yesterday",now-timedelta(days=1),now-timedelta(days=1)
        if "tomorrow" in q: return "tomorrow",now+timedelta(days=1),now+timedelta(days=1)
        if re.search(r"\b(?:today|tonight)\b",q): return "today",now,now
        if re.search(r"\bthis week\b",q): return "this week",now,now+timedelta(days=max(0,6-now.weekday()))
        if re.search(r"\bnext week\b",q): start=now+timedelta(days=7-now.weekday()); return "next week",start,start+timedelta(days=6)
        if re.search(r"\blast week\b",q): start=now-timedelta(days=now.weekday()+7); return "last week",start,start+timedelta(days=6)
        if not re.search(self.DATE_PHRASE_RX,q): return None
        dt,has_date,_=self._intoy_datetime(raw)
        if has_date and dt: d=dt.date(); return f"on {d.strftime('%A, %B')} {d.day}",d,d
        return None

    def _query_scope(self,q,raw,ai):
        """Resolve the date scope of a task/meeting/reminder question: (scope, range|None)."""
        scope=(ai or {}).get("date_scope","none")
        if scope in ("today","tomorrow","yesterday"): return scope,self._date_range_from_text(scope)
        if scope=="specific":
            rng=self._date_range_from_text(((ai or {}).get("date_text") or "")+" "+raw)
            return ("range",rng) if rng else ("any",None)
        if scope=="next": return "next",None
        rng=self._date_range_from_text(raw)
        if rng: return "range",rng
        if re.search(r"\b(next|upcoming)\b",q): return "next",None
        return "any",None

    def _remember_query(self,kind,raw):
        self._last_query={"kind":kind,"raw":raw,"at":time.time()}

    def _followup_rewrite(self,raw):
        """Turn 'how about tomorrow?' / 'and meetings?' into a full question using the last one, else None."""
        last=getattr(self,"_last_query",None)
        if not last or time.time()-last.get("at",0)>self.FOLLOWUP_TTL_SECONDS: return None
        q=re.sub(r"\s+"," ",(raw or "").lower().replace("’","'")).strip(" ?.!,")
        m=re.fullmatch(r"(?:(?:and|so|ok|okay|then|but)\s+)?(?:(?:how|what)(?:'s|\s+is)?\s+(?:about|bout)\s+|and\s+|for\s+|on\s+|what\s+about\s+)?(.{1,60})",q)
        rest=(m.group(1) if m else q).strip()
        if len(rest.split())>8: return None
        if re.search(r"\b(?:create|add|make|delete|remove|cancel|complete|mark|search|remind me)\b",rest): return None
        kind=None
        if re.search(r"\btasks?\b",rest): kind="task"
        elif re.search(r"\bmeetings?\b",rest): kind="meeting"
        elif re.search(r"\b(?:reminders?|alerts?)\b",rest): kind="reminder"
        elif re.search(r"\b(?:schedule|agenda|everything|all of (?:it|them))\b",rest): kind="schedule"
        dm=re.search(self.DATE_PHRASE_RX,rest)
        status=re.search(r"\b(pending|completed|finished|done|held)\b",rest)
        # Whatever is left after the date/kind/status words must be filler, so real questions are not hijacked.
        leftover=re.sub(self.DATE_PHRASE_RX," ",rest)
        leftover=re.sub(r"\b(?:my|the|ones?|those|tasks?|meetings?|reminders?|alerts?|schedule|agenda|everything|all|of|it|them|pending|completed|finished|done|held|for|on|about|what|how|is|are|there|any|anything|i|do|have|and|then|also|day|in|it's|its)\b"," ",leftover).strip()
        if leftover or not (kind or dm or status): return None
        kind=kind or last["kind"]
        date_part=dm.group(0) if dm else ""
        if not date_part:
            prev=re.search(self.DATE_PHRASE_RX,last["raw"].lower()); date_part=prev.group(0) if prev else ""
        status_part=status.group(1) if status else ("" if dm or kind!=last["kind"] else "")
        if not status:
            prev_status=re.search(r"\b(pending|completed|finished|done|held)\b",last["raw"].lower())
            status_part=prev_status.group(1) if prev_status else ""
        noun={"task":"tasks","meeting":"meetings","reminder":"reminders"}.get(kind)
        new=(f"do i have {status_part+' ' if status_part else ''}{noun} {date_part}" if noun else f"what do i have {date_part}").strip()
        return kind,re.sub(r"\s+"," ",new)

    def _handle_followup_query(self,raw):
        rewritten=self._followup_rewrite(raw)
        if not rewritten: return False
        kind,question=rewritten
        self._write_debug("Follow-up question",f"{raw} -> {question}")
        self.log_intoy(raw,"followup_query",question)
        if kind=="schedule": self._query_kat_schedule(question)
        else: self._query_intoy(kind,question)
        return True

    def _kat_schedule_scope(self,raw):
        rng=self._date_range_from_text(raw)
        if rng: return rng
        q=(raw or "").lower()
        now=datetime.now().date()
        if "yesterday" in q: return "yesterday", now-timedelta(days=1), now-timedelta(days=1)
        if "tomorrow" in q: return "tomorrow", now+timedelta(days=1), now+timedelta(days=1)
        if re.search(r"\bthis week\b",q):
            start=now; end=now+timedelta(days=max(0,6-now.weekday())); return "this week",start,end
        if re.search(r"\bnext week\b",q):
            start=now+timedelta(days=(7-now.weekday())); return "next week",start,start+timedelta(days=6)
        return "today",now,now

    def _is_creation_command(self,raw):
        """A create/add/schedule command is never a schedule question, even if it mentions 'today'."""
        q=re.sub(r"\s+"," ",(raw or "").lower()).strip()
        q=re.sub(r"^(?:hey\s+)?(?:intoy|in\s+toy)[,\s]*|^(?:please|can you|could you)\s+","",q)
        return bool(re.match(r"(?:create|make|add|book|arrange|set\s+up|schedule)\b(?:\s+\w+){0,4}?\s+(?:tasks?|meetings?|reminders?)\b",q) or re.match(r"(?:set|create|add)\s+(?:me\s+)?(?:a\s+)?reminder\b|remind me\b",q))

    def _is_kat_schedule_query(self,raw):
        """Recognize combined/personal schedule questions that must use only the active DB."""
        q=re.sub(r"\s+"," ",(raw or "").lower().replace("’","'")).strip(" ?.!",)
        if not q or self._is_explicit_web_command(raw): return False
        if self._is_creation_command(q): return False
        first_person=bool(re.search(r"\b(?:my|do i|did i|i have|have i|for me|on my)\b",q))
        dated_personal=bool(re.search(r"\b(?:today|tomorrow|yesterday|this week|next week)(?:'s)?\b",q))
        combined=bool(re.search(r"\btasks?\b",q) and re.search(r"\b(?:events?|meetings?|reminders?|schedule|agenda)\b",q) and (first_person or dated_personal))
        schedule_word=bool(re.search(r"\b(?:schedule|agenda|plans?|calendar)\b",q) and first_person)
        what_have=bool(re.search(r"\b(?:what|anything|something)\b.*\b(?:do i have|did i have|have i got|on my plate|for me)\b",q))
        compact_have=bool(re.search(r"\b(?:what do i have|what did i have|do i have anything|anything for me)\b",q))
        scheduled=bool(first_person and re.search(r"\b(?:anything|what|something)\b.*\b(?:scheduled|planned|booked)\b",q))
        return combined or schedule_word or what_have or compact_have or scheduled

    def _is_kat_operational_question(self,raw):
        """Pure classifier used to keep personal memory out of KAT-record questions."""
        q=(raw or "").lower()
        if self._is_kat_schedule_query(raw): return True
        if re.search(r"\b(?:my|i have|do i|did i|show|list|pending|completed|done|upcoming|today|tomorrow|yesterday)\b",q) and re.search(r"\b(?:tasks?|meetings?|reminders?|reports?)\b",q): return True
        return False

    def _query_kat_schedule(self,raw):
        """Answer a schedule/combined-record question exclusively from the active SQLite DB."""
        self._remember_query("schedule",raw)
        label,start,end=self._kat_schedule_scope(raw)
        start_s,end_s=start.isoformat(),end.isoformat(); q=(raw or "").lower()
        self.ensure_default_tasks(datetime.now().date())
        tasks=self.db.execute("SELECT * FROM tasks WHERE task_date BETWEEN ? AND ? ORDER BY task_date,id",(start_s,end_s)).fetchall()
        meetings=self.db.execute("SELECT * FROM meetings WHERE substr(meeting_at,1,10) BETWEEN ? AND ? ORDER BY meeting_at,id",(start_s,end_s)).fetchall()
        reminders=self.db.execute("SELECT * FROM reminders WHERE substr(remind_at,1,10) BETWEEN ? AND ? ORDER BY remind_at,id",(start_s,end_s)).fetchall()
        if re.search(r"\b(?:pending|unfinished|open)\b",q):
            tasks=[r for r in tasks if r["status"]!="Completed"]
            meetings=[r for r in meetings if r["status"]!="Held"]
            reminders=[r for r in reminders if r["status"]!="Done"]
        elif re.search(r"\b(?:completed|finished|done|held)\b",q):
            tasks=[r for r in tasks if r["status"]=="Completed"]
            meetings=[r for r in meetings if r["status"]=="Held"]
            reminders=[r for r in reminders if r["status"]=="Done"]
        self._last_task_results=list(tasks[:12])
        self._last_context_kind="task" if any(r["status"]!="Completed" for r in tasks) else None
        total=len(tasks)+len(meetings)+len(reminders)
        if not total:
            self.log_intoy(raw,"query_schedule_db_only",f"{start_s}:{end_s}:0")
            return self.respond(f"Based only on the current KAT database, you have no tasks, meetings, or reminders recorded for {label}.")
        parts=[]
        if tasks:
            vals=[]
            for r in tasks[:6]:
                state=(r["status"] or "Pending").lower(); vals.append(f"{r['title']} ({state})")
            suffix=f" and {len(tasks)-6} more" if len(tasks)>6 else ""
            parts.append("Tasks: "+"; ".join(vals)+suffix)
        if meetings:
            vals=[]
            for r in meetings[:6]:
                dt=self._safe_dt(r["meeting_at"]); who=f" with {r['participants']}" if r["participants"] else ""; vals.append(f"{r['title']}{who} at {dt.strftime('%I:%M %p')}")
            suffix=f" and {len(meetings)-6} more" if len(meetings)>6 else ""
            parts.append("Meetings: "+"; ".join(vals)+suffix)
        if reminders:
            vals=[]
            for r in reminders[:6]:
                dt=self._safe_dt(r["remind_at"]); vals.append(f"{r['title']} at {dt.strftime('%I:%M %p')}")
            suffix=f" and {len(reminders)-6} more" if len(reminders)>6 else ""
            parts.append("Reminders: "+"; ".join(vals)+suffix)
        self.log_intoy(raw,"query_schedule_db_only",f"{start_s}:{end_s}:{total}")
        return self.respond(f"Based only on the current KAT database for {label}: "+" | ".join(parts)+".")

    def ask_intoy(self):
        raw=self.cmd.text().strip()
        self.cmd.clear()
        if raw: self.process_intoy_command(raw)
    def _intoy_datetime(self, text):
        """Parse common spoken dates/times. Returns (datetime|None, found_date, found_time)."""
        q=text.lower().replace(",", " ")
        now=datetime.now()
        day=None
        found_date=False
        if re.search(r"\bday after tomorrow\b", q):
            day=(now+timedelta(days=2)).date(); found_date=True
        elif re.search(r"\btomorrow\b", q):
            day=(now+timedelta(days=1)).date(); found_date=True
        elif re.search(r"\btoday\b|\bthis day\b", q):
            day=now.date(); found_date=True
        elif re.search(r"\btonight\b", q):
            day=now.date(); found_date=True

        weekdays={name.lower():i for i,name in enumerate(calendar.day_name)}
        weekdays.update({name[:3].lower():i for i,name in enumerate(calendar.day_name)})
        if day is None:
            for name,idx in weekdays.items():
                if re.search(rf"\b(?:this |next )?{re.escape(name)}\b",q):
                    delta=(idx-now.weekday())%7
                    if "next "+name in q or delta==0: delta = delta or 7
                    day=(now+timedelta(days=delta)).date(); found_date=True; break

        months={name.lower():i for i,name in enumerate(calendar.month_name) if name}
        months.update({name[:3].lower():i for i,name in enumerate(calendar.month_name) if name})
        if day is None:
            for name,month in months.items():
                m=re.search(rf"\b{re.escape(name)}\s+(\d{{1,2}})(?:st|nd|rd|th)?(?:\s+(\d{{4}}))?\b",q)
                if m:
                    year=int(m.group(2)) if m.group(2) else now.year
                    try:
                        day=datetime(year,month,int(m.group(1))).date()
                        if not m.group(2) and day < now.date(): day=day.replace(year=year+1)
                        found_date=True
                    except ValueError: pass
                    break
        if day is None:
            m=re.search(r"\b(\d{1,2})[/-](\d{1,2})(?:[/-](\d{2,4}))?\b",q)
            if m:
                # KAT default: month/day for numeric spoken/typed dates.
                mo,da=int(m.group(1)),int(m.group(2)); yr=int(m.group(3)) if m.group(3) else now.year
                if yr < 100: yr += 2000
                try: day=datetime(yr,mo,da).date(); found_date=True
                except ValueError: pass

        hour=minute=None; found_time=False
        tm=re.search(r"\b(?:at|by|around|about)?\s*(\d{1,2})(?::(\d{2}))?\s*(a\.?m\.?|p\.?m\.?)\b",q)
        if tm:
            hour=int(tm.group(1)); minute=int(tm.group(2) or 0)
            ap=tm.group(3).replace(".","")
            if ap=="pm" and hour<12: hour+=12
            if ap=="am" and hour==12: hour=0
            found_time=True
        else:
            tm=re.search(r"\b(?:(?:at|by|around)\s+)?(\d{1,2}):(\d{2})\b",q)
            if tm and int(tm.group(1))<24 and int(tm.group(2))<60:
                hour=int(tm.group(1)); minute=int(tm.group(2)); found_time=True
                # No am/pm spoken: if that morning time has already passed today, the user means PM.
                if hour<12 and (day is None or day==now.date()) and now.replace(hour=hour,minute=minute,second=0,microsecond=0)<now:
                    hour+=12
        if not found_time:
            if "morning" in q: hour,minute,found_time=9,0,True
            elif "afternoon" in q: hour,minute,found_time=15,0,True
            elif "evening" in q or "tonight" in q: hour,minute,found_time=19,0,True

        if day is None and found_time: day=now.date()
        if day is None: return None,found_date,found_time
        if hour is None: hour,minute=9,0
        try: return datetime.combine(day,datetime.min.time()).replace(hour=hour,minute=minute),found_date,found_time
        except ValueError: return None,found_date,found_time

    def _strip_command_words(self, text):
        s=re.sub(r"(?i)\b(?:intoy|please|can you|could you|would you)\b[,\s]*"," ",text)
        return re.sub(r"\s+"," ",s).strip(" ,.-")

    def _clean_subject(self, s):
        s=re.sub(r"(?i)\b(?:tomorrow|today|tonight|day after tomorrow)\b"," ",s)
        s=re.sub(r"(?i)\b(?:next|this)\s+(?:monday|tuesday|wednesday|thursday|friday|saturday|sunday)\b"," ",s)
        s=re.sub(r"(?i)\b(?:january|february|march|april|may|june|july|august|september|october|november|december|jan|feb|mar|apr|jun|jul|aug|sep|sept|oct|nov|dec)\s+\d{1,2}(?:st|nd|rd|th)?(?:\s+\d{4})?\b"," ",s)
        s=re.sub(r"(?i)\b(?:(?:at|by|around|about)\s+)?\d{1,2}(?::\d{2})?\s*(?:a\.?m\.?|p\.?m\.?)(?=\W|$)"," ",s)
        s=re.sub(r"(?i)\b(?:(?:at|by|around|about)\s+)?\d{1,2}:\d{2}\b"," ",s)
        s=re.sub(r"\s+"," ",s).strip(" ,.-")
        return s

    def _record_action_target(self,raw,entity):
        text=self._strip_command_words(raw)
        text=re.sub(r"(?i)\b(?:mark as|mark it|mark this|done with|delete|remove|erase|cancel|complete|completed|finish|finished|done|mark)\b"," ",text)
        noun={"task":r"tasks?","meeting":r"meetings?","reminder":r"reminders?|alerts?"}[entity]
        text=re.sub(rf"(?i)\b(?:my|the|this|that|a|an)?\s*(?:{noun})\b"," ",text)
        text=re.sub(r"(?i)\b(?:as done|as completed|from kat|in kat)\b"," ",text)
        text=re.sub(r"(?i)^\s*(?:with|about|for|to|called|named)\s+","",text)
        text=re.sub(r"(?i)\b(?:as)\b"," ",text)
        text=self._clean_subject(text)
        return re.sub(r"\s+"," ",text).strip(" ,.-")

    def _record_label(self,entity,row):
        title=(row["title"] or "Untitled").strip()
        if entity=="task":
            when=self.fmt_date(row["task_date"]) if row["task_date"] else "no date"
            return f"task “{title}” on {when}"
        if entity=="meeting":
            people=(row["participants"] or "").strip()
            who=f" with {people}" if people else ""
            return f"meeting “{title}”{who} on {self.fmt(row['meeting_at'])}"
        return f"reminder “{title}” for {self.fmt(row['remind_at'])}"

    def _record_action_candidates(self,entity,raw,action="delete"):
        cancel_word=bool(re.search(r"(?i)\bcancel\b",raw or ""))
        cfg={
            "task":("tasks","task_date","status!='Completed'" if action=="complete" or cancel_word else "1=1"),
            "meeting":("meetings","meeting_at","status!='Held'" if cancel_word else "1=1"),
            "reminder":("reminders","remind_at","status!='Done'" if cancel_word else "1=1"),
        }
        table,date_col,where=cfg[entity]
        rows=self.db.execute(f"SELECT * FROM {table} WHERE {where} ORDER BY {date_col},id").fetchall()
        dt,has_date,has_time=self._intoy_datetime(raw)
        if has_date and dt:
            wanted=dt.date().isoformat()
            if entity=="task": rows=[r for r in rows if (r["task_date"] or "")==wanted]
            else: rows=[r for r in rows if (r[date_col] or "")[:10]==wanted]
        if has_time and dt and entity in {"meeting","reminder"}:
            wanted_hm=dt.strftime("%H:%M")
            timed=[r for r in rows if len(r[date_col] or "")>=16 and (r[date_col] or "")[11:16]==wanted_hm]
            if timed: rows=timed

        target=self._record_action_target(raw,entity).lower()
        stop={"my","the","a","an","with","about","for","to","of","please","intoy","this","that"}
        tokens=[t for t in re.findall(r"[a-z0-9]+",target) if len(t)>1 and t not in stop]
        if not target or not tokens:
            return list(rows[:8])

        scored=[]
        for r in rows:
            title=(r["title"] or "").lower()
            extra=""
            if entity=="meeting": extra=(r["participants"] or "").lower()+" "+(r["notes"] or "").lower()
            elif entity=="task": extra=(r["participants"] or "").lower()+" "+(r["notes"] or "").lower()
            else: extra=(r["notes"] or "").lower()
            blob=(title+" "+extra).strip()
            score=0
            if target and target in blob: score+=100
            if title and title in target: score+=70
            for token in tokens:
                if token in title: score+=12
                elif token in extra: score+=8
            if score: scored.append((score,r))
        if not scored: return []
        scored.sort(key=lambda x:(-x[0],x[1]["id"]))
        best=scored[0][0]
        # Keep plausible alternatives so Intoy asks instead of guessing when several
        # records match the user's wording.
        return [r for score,r in scored if score>=max(8,best-24)][:8]

    def _queue_record_confirmation(self,action,entity,row,candidate_ids=None):
        if action=="delete" and entity=="task" and (row["task_source"] or "")=="Default":
            self._pending_intoy=None
            self.respond("That task comes from Default Task Settings, so deleting today's generated copy would only make it come back. Open Tasks > Default Task Settings to disable or delete the template instead.")
            return True
        self._pending_intoy={
            "type":"confirm_record_action","action":action,"entity":entity,
            "record_id":row["id"],"candidate_ids":list(candidate_ids or [row["id"]])
        }
        verb="mark as completed" if action=="complete" else "delete"
        self.respond(f"I found the {self._record_label(entity,row)}. Is this the {entity} you want me to {verb}?",follow_up=True)
        return True

    def _begin_record_action(self,action,entity,raw):
        if action=="complete" and entity!="task": return False
        if entity=="task": self.ensure_default_tasks()
        rows=self._record_action_candidates(entity,raw,action)
        if not rows:
            status="pending " if action=="complete" else ""
            self.respond(f"I couldn't find a {status}{entity} matching that request.")
            return True
        ids=[r["id"] for r in rows]
        if len(rows)==1: return self._queue_record_confirmation(action,entity,rows[0],ids)
        self._pending_intoy={"type":"choose_record_action","action":action,"entity":entity,"candidate_ids":ids}
        choices="; ".join(f"{i+1}. {self._record_label(entity,r)}" for i,r in enumerate(rows[:6]))
        extra=f" I found {len(rows)-6} more matches." if len(rows)>6 else ""
        self.respond(f"I found more than one matching {entity}: {choices}.{extra} Which one did you mean? Say first, second, or the exact name.",follow_up=True)
        return True

    def _record_by_entity_id(self,entity,record_id):
        table={"task":"tasks","meeting":"meetings","reminder":"reminders"}[entity]
        return self.db.execute(f"SELECT * FROM {table} WHERE id=?",(record_id,)).fetchone()

    def _delete_record_from_intoy(self,entity,record_id):
        table={"task":"tasks","meeting":"meetings","reminder":"reminders"}[entity]
        row=self._record_by_entity_id(entity,record_id)
        if not row:
            self.respond(f"I couldn't find that {entity} anymore."); return True
        label=self._record_label(entity,row); before=self._rowdict(row)
        self._audit(entity,record_id,"deleted via Intoy confirmation",before,{})
        self.db.execute(f"DELETE FROM {table} WHERE id=?",(record_id,))
        if entity=="meeting": self.db.execute("DELETE FROM meeting_notification_log WHERE meeting_id=?",(record_id,))
        self.db.commit(); self.refresh_all()
        self.log_intoy(label,f"delete_{entity}_confirmed")
        self.respond(f"Done. I deleted the {label}.",state="completed")
        return True

    def _save_intoy_meeting(self, raw):
        text=self._strip_command_words(raw); q=text.lower(); dt,has_date,has_time=self._intoy_datetime(text); priority="Priority" if re.search(r"\b(priority|urgent|important|high priority)\b",q) else "Normal"
        people=""; pm=re.search(r"(?i)\bwith\s+(.+?)(?=\s+(?:tomorrow|today|tonight|on\b|at\b|by\b|about\b|regarding\b|for\b|to discuss\b|priority\b|urgent\b|important\b|\d{1,2}(?::\d{2})?\s*(?:a\.?m\.?|p\.?m\.?)|\d{1,2}:\d{2}\b)|$)",text)
        if pm: people=re.sub(r"(?i)\s+(?:and|&)\s+",", ",self._clean_subject(pm.group(1)).strip(" ,.-"))
        subject=""; sm=re.search(r"(?i)\b(?:about|regarding|regards to|concerning|to discuss|subject(?: is)?|topic(?: is)?)\s+(.+)$",text)
        if sm: subject=self._clean_subject(sm.group(1))
        if not subject:
            temp=re.sub(r"(?i)\b(?:create|make|add|schedule|set|book|arrange)\b(?:\s+me)?(?:\s+(?:a|an|the))?(?:\s+(?:new|another))?\s*(?:priority\s+)?meeting\b"," ",text)
            if pm: temp=temp.replace(pm.group(0)," ")
            subject=self._clean_subject(temp)
        subject=re.sub(r"(?i)\b(?:priority|urgent|important)\b"," ",subject); subject=re.sub(r"\s+"," ",subject).strip(" ,.-") or "Meeting"
        if not (has_date and has_time):
            d=MeetingDialog(self); d.title.setText("" if subject=="Meeting" else subject); d.priority.setCurrentText(priority); d.people.setText(people)
            if dt: d.when.setDateTime(QDateTime(dt))
            self.respond("I need the missing meeting date/time details, so I opened the meeting form with what I understood.")
            if d.exec()==QDialog.Accepted: self._insert_intoy_meeting(d)
            return
        now=datetime.now().isoformat(timespec="seconds"); cur=self.db.execute("INSERT INTO meetings(title,priority,meeting_at,participants,notes,status,created_at,completed_at,modified_at) VALUES(?,?,?,?,?,?,?,?,?)",(subject,priority,dt.isoformat(timespec="minutes"),people,"","Scheduled",now,None,None)); self._audit("meeting",cur.lastrowid,"created by Intoy",{},self._rowdict(self.db.execute("SELECT * FROM meetings WHERE id=?",(cur.lastrowid,)).fetchone())); self.db.commit(); self.refresh_all(); self.respond(f"I created the {priority.lower()} meeting {subject} with {people or 'the listed participants'} on {dt.strftime('%B %d at %I:%M %p')}.")
    def _insert_intoy_meeting(self,d):
        if not d.title.text().strip(): return
        now=datetime.now().isoformat(timespec="seconds"); cur=self.db.execute("INSERT INTO meetings(title,priority,meeting_at,participants,notes,status,created_at,completed_at,modified_at,notification_minutes,notification_sound) VALUES(?,?,?,?,?,?,?,?,?,?,?)",(d.title.text().strip(),d.priority.currentText(),d.when.dateTime().toPython().isoformat(timespec="minutes"),d.people.text().strip(),d.notes.toPlainText().strip(),"Scheduled",now,None,None,d.notify_minutes.text().strip(),"" if d.notify_sound.currentText()=="Default" else d.notify_sound.currentText())); self._audit("meeting",cur.lastrowid,"created by Intoy",{},self._rowdict(self.db.execute("SELECT * FROM meetings WHERE id=?",(cur.lastrowid,)).fetchone())); self.db.commit(); self.refresh_all(); self.respond("Meeting saved.")

    def _save_intoy_task(self, raw):
        text=self._strip_command_words(raw); q=text.lower()
        if re.search(r"\b(meeting|meetings)\b",q): return self._save_intoy_meeting(raw)
        if re.search(r"\b(reminder|remind me)\b",q): return self._save_intoy_reminder(raw)
        if re.search(r"\b(daily|every day|everyday|each day|routine|default task|recurring duty)\b",q):
            self.go(1); self.default_panel.setVisible(True); self.respond("Default Task Settings are inside Tasks. I opened them for you."); return
        dt,has_date,has_time=self._intoy_datetime(text); task_type="Priority" if re.search(r"\b(priority|urgent|important|high priority)\b",q) else "Normal"
        if not has_date or not dt: dt=datetime.now().replace(hour=9,minute=0,second=0,microsecond=0)
        title=re.sub(r"(?i)\b(?:create|make|add|set)\b(?:\s+me)?(?:\s+(?:a|an|the))?(?:\s+(?:new|another))?\s*(?:priority\s+)?task\b(?:\s+(?:to|for|called|named)\b)?"," ",text)
        title=re.sub(r"(?i)^\s*(?:priority|urgent|important)\s+"," ",title); title=self._clean_subject(title); title=re.sub(r"(?i)\b(?:due|deadline)\b"," ",title); title=re.sub(r"\s+"," ",title).strip(" ,.-"); title=re.sub(r"(?i)^to\s+","",title).strip() or "Task"
        if title=="Task":
            d=TaskDialog(self); d.priority.setCurrentText(task_type); d.task_date.setDate(QDate(dt.year,dt.month,dt.day)); self.respond("I need the task title, so I opened the task form.")
            if d.exec()==QDialog.Accepted and d.title.text().strip():
                td=d.task_date.date().toPython().isoformat(); now=datetime.now().isoformat(timespec="seconds"); cur=self.db.execute("INSERT INTO tasks(title,task_type,due_at,notes,status,created_at,completed_at,participants,recurrence,task_date,task_source,template_id,accomplishment,entered_at,modified_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",(d.title.text().strip(),d.priority.currentText(),td+"T09:00",d.notes.toPlainText().strip(),"Pending",now,None,"","Once",td,"Assigned",None,"",now,None)); self._audit("task",cur.lastrowid,"created by Intoy",{},self._rowdict(self.db.execute("SELECT * FROM tasks WHERE id=?",(cur.lastrowid,)).fetchone())); self.db.commit(); self.refresh_all(); self.respond("Task saved.")
            return
        td=dt.date().isoformat(); now=datetime.now().isoformat(timespec="seconds"); cur=self.db.execute("INSERT INTO tasks(title,task_type,due_at,notes,status,created_at,completed_at,participants,recurrence,task_date,task_source,template_id,accomplishment,entered_at,modified_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",(title,task_type,td+"T09:00","","Pending",now,None,"","Once",td,"Assigned",None,"",now,None)); self._audit("task",cur.lastrowid,"created by Intoy",{},self._rowdict(self.db.execute("SELECT * FROM tasks WHERE id=?",(cur.lastrowid,)).fetchone())); self.db.commit(); self.refresh_all(); msg=f"I created the {task_type.lower()} task {title} for {dt.strftime('%B %d')}."; msg += " For a specific time alert, use a Reminder." if has_time else ""; self.respond(msg)

    def _intoy_complete_task(self,raw):
        return self._begin_record_action("complete","task",raw)

    def _save_intoy_reminder(self, raw):
        text=self._strip_command_words(raw); dt,has_date,has_time=self._intoy_datetime(text); title=re.sub(r"(?i)\b(?:create|make|add|set)\b(?:\s+me)?(?:\s+(?:a|an|the))?(?:\s+(?:new|another))?\s*reminder\b(?:\s+to\b)?"," ",text); title=re.sub(r"(?i)\bremind\s+me\b(?:\s+to\b)?"," ",title); title=self._clean_subject(title); title=re.sub(r"\s+"," ",title).strip(" ,.-"); title=re.sub(r"(?i)^to\s+","",title).strip() or "Reminder"
        if not (has_date and has_time):
            d=ReminderDialog(self); d.title.setText("" if title=="Reminder" else title)
            if dt: d.when.setDateTime(QDateTime(dt))
            self.respond("I need the reminder date and time, so I opened the reminder form with what I understood.")
            if d.exec()==QDialog.Accepted and d.title.text().strip():
                now=datetime.now().isoformat(timespec="seconds"); cur=self.db.execute("INSERT INTO reminders(title,remind_at,notes,status,created_at,completed_at,modified_at) VALUES(?,?,?,?,?,?,?)",(d.title.text().strip(),d.when.dateTime().toPython().isoformat(timespec="minutes"),d.notes.toPlainText().strip(),"Pending",now,None,None)); self._audit("reminder",cur.lastrowid,"created by Intoy",{},self._rowdict(self.db.execute("SELECT * FROM reminders WHERE id=?",(cur.lastrowid,)).fetchone())); self.db.commit(); self.refresh_all(); self.respond("Reminder saved.")
            return
        now=datetime.now().isoformat(timespec="seconds"); cur=self.db.execute("INSERT INTO reminders(title,remind_at,notes,status,created_at,completed_at,modified_at) VALUES(?,?,?,?,?,?,?)",(title,dt.isoformat(timespec="minutes"),"","Pending",now,None,None)); self._audit("reminder",cur.lastrowid,"created by Intoy",{},self._rowdict(self.db.execute("SELECT * FROM reminders WHERE id=?",(cur.lastrowid,)).fetchone())); self.db.commit(); self.refresh_all(); self.respond(f"I set a reminder to {title} on {dt.strftime('%B %d at %I:%M %p')}.")

    def _is_explicit_web_command(self,raw):
        q=(raw or "").lower()
        explicit_web=r"(?:\b(?:search|check|look\s*up|lookup|browse|find)\b.{0,28}\b(?:online|web|internet)\b|\b(?:online|web|internet)\b.{0,28}\b(?:search|check|lookup|browse)\b)"
        return bool(re.search(explicit_web,q))

    def _is_bare_web_command(self,raw):
        q=re.sub(r"[^a-z0-9' ]+"," ",(raw or "").lower()).strip(); q=re.sub(r"\s+"," ",q)
        return bool(re.fullmatch(r"(?:please )?(?:(?:search|check|browse)(?: the)? (?:online|web|internet)|look it up (?:online|on the web|on the internet))(?: for this| this)?",q))

    def _private_personal_web_key(self,raw):
        """Protect private personal facts even when browse wording is explicit."""
        subject=self._clean_web_query(raw).lower().strip(" ?.!")
        if re.search(r"\bwhere do i live\b|\bmy (?:home )?address\b|\bmy current location\b",subject): return "my address"
        if re.search(r"\bmy (?:birthday|date of birth)\b",subject): return "my birthday"
        if re.search(r"\bmy age\b|\bhow old am i\b",subject): return "my age"
        if re.search(r"\bmy (?:phone|mobile|contact) number\b",subject): return "my phone number"
        if re.search(r"\bmy e-?mail(?: address)?\b",subject): return "my email"
        if re.search(r"\bmy (?:full )?name\b|\bwho am i\b",subject): return "my name"
        return None

    def _should_web_search(self,raw,ai=None):
        """Return True when fresh web evidence is required or explicitly requested.

        This must not depend on Ollama deciding that browsing is needed: the local router
        owns freshness detection because the local model can itself be out of date.
        """
        if self._runtime_web_enabled!="on": return False
        if ai and ai.get("needs_web") is True: return True
        q=(raw or "").lower()

        # An explicit instruction to browse always wins.  V1.4 originally missed this,
        # allowing a stale local model to answer even after the user said "search online".
        if self._is_explicit_web_command(raw): return True

        fresh=r"\b(latest|newest|current|currently|today'?s|right now|news|weather|forecast|temperature|price|prices|stock|stocks|exchange rate|currency|version|release|released|launch|launched|recent|recently|live|score|scores|standings|schedule|availability|available|status|outage|traffic|election|results|update|updated)\b"
        if re.search(fresh,q): return True

        # Consumer-tech generations newer than the bundled model's knowledge should be
        # grounded online even when the user does not say "latest".  Keep this narrow
        # and deterministic rather than sending every product question to the web.
        modern_product=r"\biphone\s*(?:1[6-9]|[2-9]\d)\b|\bpixel\s*(?:9|[1-9]\d)\b|\bgalaxy\s+s(?:2[5-9]|[3-9]\d)\b"
        if re.search(modern_product,q): return True

        return False

    def _clean_web_query(self,raw):
        """Remove conversational browse instructions before sending a DDGS query."""
        q=(raw or "").strip()
        q=re.sub(r"(?i)^\s*(?:please\s+)?(?:can you\s+|could you\s+|would you\s+)?(?:search|check|look\s*up|lookup|browse|find)(?:\s+(?:the\s+)?)?(?:online|the\s+web|web|the\s+internet|internet)?(?:\s+for|\s+about)?\s*[:,-]?\s*","",q)
        return q.strip() or (raw or "").strip()

    def _web_answer_conflicts(self,raw,answer,web_results):
        """Detect a stale-model denial that directly conflicts with fresh search evidence."""
        if not answer or not web_results: return False
        a=answer.lower()
        denial=r"\b(?:does not exist|doesn't exist|do not exist|don't exist|non[- ]?existent|not (?:a )?real (?:product|phone|device)|has not been released|hasn't been released|no such (?:product|phone|device))\b"
        if not re.search(denial,a): return False
        stop={"search","online","web","internet","please","about","what","tell","does","exist","exists","real","phone","the","for","and","with","is","it","me","can","you"}
        wanted=[t for t in re.findall(r"[a-z0-9]+",(raw or "").lower()) if (len(t)>=3 or t.isdigit()) and t not in stop]
        if not wanted: return False
        corpus=" ".join((str(r.get("title") or "")+" "+str(r.get("snippet") or "")+" "+str(r.get("url") or "")).lower() for r in web_results[:4])
        # Require all distinctive subject tokens. This prevents unrelated search results
        # from overriding the local model simply because a web lookup happened.
        return all(t in corpus for t in wanted[:6])

    def _web_site_name(self,url,title=""):
        """Return a short human-facing source name without exposing the URL."""
        try:
            host=(urllib.parse.urlparse(str(url or "")).hostname or "").lower()
        except Exception:
            host=""
        if host.startswith("www."): host=host[4:]
        known=(
            ("apple.com","Apple"),("microsoft.com","Microsoft"),("python.org","Python.org"),
            ("github.com","GitHub"),("support.google.com","Google"),("google.com","Google"),
            ("openai.com","OpenAI"),("meta.com","Meta"),("samsung.com","Samsung"),
            ("theverge.com","The Verge"),("macrumors.com","MacRumors"),("techcrunch.com","TechCrunch"),
            ("reuters.com","Reuters"),("apnews.com","AP News"),("bbc.com","BBC"),("bbc.co.uk","BBC")
        )
        for domain,name in known:
            if host==domain or host.endswith("."+domain): return name
        if host:
            parts=[x for x in host.split(".") if x]
            stem=parts[-2] if len(parts)>=2 else parts[0]
            return stem.replace("-"," ").replace("_"," ").title()
        title=(title or "Source").strip()
        return (title.split(" - ")[-1] if " - " in title else title)[:50] or "Source"

    def _strip_web_urls(self,text):
        """Keep web answers readable: source names/content only, never raw URLs."""
        if not text: return text
        out=str(text)
        out=re.sub(r"\[([^\]]+)\]\((?:https?://|www\.)[^)]+\)",r"\1",out,flags=re.I)
        out=re.sub(r"(?im)^\s*URL\s*:\s*(?:https?://|www\.)\S+\s*$","",out)
        out=re.sub(r"https?://\S+","",out,flags=re.I)
        out=re.sub(r"\bwww\.\S+","",out,flags=re.I)
        out=re.sub(r"[ \t]+\n","\n",out)
        out=re.sub(r"\n{3,}","\n\n",out)
        return out.strip()

    def _web_requires_synthesis(self,raw):
        """Use Ollama only when live results genuinely need reasoning/synthesis.

        Simple current lookups are answered straight from search snippets. This removes
        one local-model round trip from the common web path and makes Online Intelligence
        noticeably more responsive while keeping Ollama for comparisons/explanations.
        """
        q=(raw or "").lower()
        complex_terms=r"\b(explain|detailed|detail|step by step|why|how does|how do|teach me|compare|comparison|difference|differences|analy[sz]e|analysis|summari[sz]e|pros|cons|advantages|disadvantages|recommend|recommendation|which is better)\b"
        return bool(re.search(complex_terms,q))

    def _web_search(self,query):
        """Worker-safe compact web lookup with a short repeat-query cache."""
        key=re.sub(r"\s+"," ",(query or "").strip().lower())
        now=time.monotonic()
        cache=getattr(self,"_web_cache",None)
        if cache is not None and key in cache:
            cached_at,cached_results=cache[key]
            if now-cached_at <= 300:
                return [dict(r) for r in cached_results]
        try:
            from ddgs import DDGS
            # Three high-quality results are normally enough for a concise desktop answer
            # and reduce both network work and Ollama context compared with RC6's four.
            results=list(DDGS().text(query,max_results=3))
            clean=[]
            for r in results[:3]:
                item={
                    "title":str(r.get("title") or "").strip(),
                    "url":str(r.get("href") or r.get("url") or "").strip(),
                    "snippet":str(r.get("body") or r.get("snippet") or "").strip()
                }
                item["site"]=self._web_site_name(item["url"],item["title"])
                clean.append(item)
            if cache is None:
                self._web_cache={}
                cache=self._web_cache
            cache[key]=(now,[dict(r) for r in clean])
            if len(cache)>30:
                oldest=sorted(cache.items(),key=lambda kv:kv[1][0])[:10]
                for old_key,_ in oldest: cache.pop(old_key,None)
            return clean
        except Exception as ex:
            self._write_debug("Web search failed",ex)
            return []

    def _web_fallback_answer(self,raw,web_results):
        """Fast live-web answer using source names/content only; raw URLs stay hidden."""
        if not web_results: return None
        lines=["Here's what I found online:"]
        for r in web_results[:3]:
            snippet=(r.get("snippet") or "").strip()
            if len(snippet)>300: snippet=snippet[:297].rstrip()+"…"
            title=(r.get("title") or "Result").strip()
            site=(r.get("site") or self._web_site_name(r.get("url"),title)).strip()
            content=snippet or title
            lines.append(f"{site}: {content}")
        return self._strip_web_urls("\n".join(lines))

    def _ollama_chat(self,raw,web_results,conversation,memory_context=""):
        if self._runtime_intoy_ai!="on": return None
        web_context=""
        if web_results:
            chunks=[]
            for i,r in enumerate(web_results,1):
                site=r.get("site") or self._web_site_name(r.get("url"),r.get("title"))
                chunks.append(f"[{i}] Source: {site}\nTitle: {r.get('title','')}\nSnippet: {r.get('snippet','')}")
            web_context="\n\nLIVE WEB SEARCH RESULTS:\n"+"\n\n".join(chunks)
        detail=bool(re.search(r"\b(explain|detailed|detail|step by step|why|how does|teach me|compare)\b",raw.lower()))
        max_tokens=280 if detail else 140
        system=f"""You are Intoy, a practical, fast desktop AI assistant inside KAT Task Tracker.
Address the user naturally as Boss.
{self._system_context(memory_context)}
Prefer a direct answer first. Be concise unless the user asks for detail.
Use remembered information only when it is relevant. Do not claim to remember information that is not in the supplied long-term memory.
If web results are supplied, they are the authoritative evidence for facts that may have changed after model training. Prefer official/manufacturer sources when present and use the fresh results instead of stale built-in knowledge. Mention source names naturally when useful, but NEVER print or reconstruct raw URLs. Never claim a product or event is nonexistent merely because it is newer than your training if the supplied web results show that it exists. If no web results are supplied, never pretend that you browsed.
Do not directly manipulate KAT's database; the application handles data actions through deterministic commands. Never present tasks, meetings, reminders, schedules or KAT history unless the deterministic application supplied those current records; do not reconstruct them from memory or conversation.{web_context}"""
        messages=[{"role":"system","content":system}]; messages.extend(conversation[-4:]); messages.append({"role":"user","content":raw})
        payload=json.dumps({"model":self._runtime_intoy_model,"stream":False,"keep_alive":self._runtime_ollama_keep_alive,"messages":messages,"options":{"temperature":0.2,"num_predict":max_tokens,"num_ctx":2048},**kat_ollama.chat_extras(self._runtime_intoy_model)}).encode()
        req=urllib.request.Request(kat_ollama.OLLAMA_URL+"/api/chat",data=payload,headers={"Content-Type":"application/json"})
        try:
            with urllib.request.urlopen(req,timeout=40) as r: outer=json.loads(r.read().decode())
            return self._strip_web_urls(kat_ollama.strip_thinking(outer["message"]["content"]))
        except Exception as ex: self._write_debug("Ollama chat failed",ex); return None
    def _ai_normalized_creation(self, raw, ai):
        if not ai: return raw
        intent=ai.get("intent",""); title=(ai.get("title") or "").strip(); people=[str(x).strip() for x in (ai.get("participants") or []) if str(x).strip()]; date_text=(ai.get("date_text") or "").strip(); time_text=(ai.get("time_text") or "").strip(); priority=" priority" if ai.get("priority") else ""; daily=" daily" if ai.get("daily") else ""; when=" ".join(x for x in [date_text,time_text] if x).strip()
        if intent=="create_task":
            s=f"create a{priority} task{daily}"; s+=(" to "+title) if title else ""; s+=(" "+when) if when else ""; return s
        if intent=="complete_task": return "complete task "+title if title else raw
        if intent=="create_meeting":
            s=f"create a{priority} meeting"; s+=(" with "+" and ".join(people)) if people else ""; s+=(" "+when) if when else ""; s+=(" about "+title) if title else ""; return s
        if intent=="create_reminder":
            s="remind me"; s+=(" "+when) if when else ""; s+=(" to "+title) if title else ""; return s
        return raw

    def _looks_like_kat_request(self,raw):
        q=raw.lower()
        if self._is_stop_command(q): return True
        return bool(re.search(r"\b(task|tasks|meeting|meetings|reminder|reminders|report|payroll|invoice|accomplishment|default task)\b",q) or re.search(r"\b(add|create|schedule|complete|finish|mark|delete|remove|erase|cancel|show|list|pending)\b.*\b(my|task|meeting|reminder)\b",q))

    def _ordinal_index(self,text):
        q=text.lower()
        # Match true ordinals first. Generic "one" must not steal "the second one".
        ordered=[(("first","1st"),0),(("second","2nd"),1),(("third","3rd"),2),(("fourth","4th"),3),(("fifth","5th"),4),(("sixth","6th"),5)]
        for names,idx in ordered:
            if any(re.search(rf"\b{re.escape(name)}\b",q) for name in names): return idx
        m=re.search(r"\b(?:number|no\.?)[ ]*([1-6])\b",q)
        if m: return int(m.group(1))-1
        return None

    def _is_yes_reply(self,text):
        q=re.sub(r"[^a-z0-9' ]+"," ",(text or "").lower()).strip()
        return bool(re.search(r"^(?:yes|yeah|yep|yup|correct|right|that'?s it|that one|confirm|confirmed|proceed|go ahead|do it|yes please)(?:\s+.*)?$",q))

    def _is_no_reply(self,text):
        q=re.sub(r"[^a-z0-9' ]+"," ",(text or "").lower()).strip()
        return bool(re.search(r"^(?:no|nope|wrong|not that|don'?t|do not|cancel|never mind|nevermind)(?:\s+.*)?$",q))

    def _pending_rows(self,entity,ids):
        rows=[]
        for record_id in ids or []:
            row=self._record_by_entity_id(entity,record_id)
            if row: rows.append(row)
        return rows

    def _handle_intoy_context(self,raw):
        q=raw.strip(); low=q.lower()
        if self._pending_intoy:
            kind=self._pending_intoy.get("type")
            if re.search(r"^\s*(cancel|never mind|nevermind|stop)\s*$",low):
                self._pending_intoy=None; self.respond("Okay. I cancelled that action."); return True
            if kind=="personal_fact_answer":
                pending=self._pending_intoy; self._pending_intoy=None
                key=pending.get("memory_key") or "memory"; label=pending.get("label") or self._personal_prompt_label(key)
                value=q.strip(" .")
                if not value:
                    self._pending_intoy=pending; self.respond(f"Please tell me your {label}, or say cancel.",follow_up=True); return True
                if key=="preferred name": stored=value if re.match(r"(?i)^call me\b",value) else f"Call me {value}"
                elif key.startswith("my "):
                    stored=value if re.match(r"(?i)^my\s+",value) else f"{key[0].upper()+key[1:]} is {value}"
                else: stored=value
                if self._runtime_memory_enabled=="on":
                    self._save_memory_fact(key,stored,"Personal","Personal question follow-up")
                    self.log_intoy(raw,"personal_memory_save",key)
                    self.respond(f"Thanks. I saved your {label} to my memory.",state="completed")
                else:
                    self.respond(f"Thanks. Your answer is {value}. Memory is currently off, so I didn't save it.")
                return True
            if kind=="choose_record_action":
                pending=self._pending_intoy; entity=pending.get("entity"); action=pending.get("action"); rows=self._pending_rows(entity,pending.get("candidate_ids"))
                if not rows:
                    self._pending_intoy=None; self.respond(f"Those {entity} records are no longer available."); return True
                idx=self._ordinal_index(low)
                chosen=rows[idx] if idx is not None and idx<len(rows) else None
                if chosen is None:
                    words=[w for w in re.findall(r"[a-z0-9]+",low) if len(w)>1 and w not in {"the","one","task","meeting","reminder","please","it","this","that"}]
                    scored=[]
                    for row in rows:
                        blob=(row["title"] or "").lower()
                        if entity=="meeting": blob+=" "+(row["participants"] or "").lower()
                        score=sum(1 for w in words if w in blob)
                        if score: scored.append((score,row))
                    if scored:
                        scored.sort(key=lambda x:-x[0])
                        if len(scored)==1 or scored[0][0]>scored[1][0]: chosen=scored[0][1]
                if chosen is None:
                    self.respond("I still need the exact item. Say first, second, or part of its name.",follow_up=True); return True
                return self._queue_record_confirmation(action,entity,chosen,[r["id"] for r in rows])
            if kind=="confirm_record_action":
                pending=self._pending_intoy; entity=pending.get("entity"); action=pending.get("action")
                rows=self._pending_rows(entity,pending.get("candidate_ids"))
                idx=self._ordinal_index(low)
                if idx is not None and idx<len(rows):
                    return self._queue_record_confirmation(action,entity,rows[idx],[r["id"] for r in rows])
                if self._is_no_reply(low):
                    self._pending_intoy=None; self.respond("Okay. I did not change anything."); return True
                if not self._is_yes_reply(low):
                    self.respond("Please say yes to proceed, no to cancel, or choose another matching item.",follow_up=True); return True
                record_id=pending.get("record_id"); self._pending_intoy=None
                row=self._record_by_entity_id(entity,record_id)
                if not row:
                    self.respond(f"I couldn't find that {entity} anymore."); return True
                if action=="complete" and entity=="task":
                    if row["status"]=="Completed": self.respond(f"{row['title']} is already completed."); return True
                    self._pending_intoy={"type":"task_accomplishment","task_id":record_id,"task_title":row["title"]}
                    self.respond(f"Confirmed. What accomplishment should I record for {row['title']}?",follow_up=True); return True
                if action=="delete": return self._delete_record_from_intoy(entity,record_id)
                self.respond("I couldn't complete that action safely."); return True
            if kind=="task_accomplishment":
                task_id=self._pending_intoy.get("task_id"); title=self._pending_intoy.get("task_title") or "that task"
                if self._is_no_reply(low) or re.fullmatch(r"(?:cancel|never ?mind|skip|forget it)",low.strip(" .!?")):
                    self._pending_intoy=None; self.respond(f"Okay. I left {title} as pending."); return True
                looks_like_new_request=("?" in q or re.match(r"(?:what|when|where|who|which|how|is|are|do|does|can|could|open|show|list)\b",low.strip())
                    or self._is_kat_schedule_query(q) or self._quick_intent(q) is not None)
                if looks_like_new_request:
                    # Leave the task pending and let the new request be handled normally.
                    self._pending_intoy=None; self._write_debug("Accomplishment skipped (new request)",f"{title} | {q}")
                    return False
                self._pending_intoy=None
                return self._complete_task_from_intoy(task_id,q)
        if self._last_context_kind=="task" and self._last_task_results:
            if re.search(r"\b(which ones|what are they|which are they|list them|what tasks|what are the (?:two|three|four|five|six|2|3|4|5|6)|still pending|what(?:'s| is) still pending)\b",low):
                base=self._last_task_results
                if "pending" in low: base=[r for r in base if r["status"]!="Completed"]
                rows=base[:6]; names="; ".join(f"{i+1}. {r['title']}" for i,r in enumerate(rows)); extra=f" I also have {len(base)-6} more in the list." if len(base)>6 else ""
                self.respond((f"The tasks are: {names}.{extra}" if rows else "There are no pending tasks in that list.")); return True
            if re.search(r"\b(complete|finish|done|finished)\b",low):
                pending=[r for r in self._last_task_results if r["status"]!="Completed"]
                idx=self._ordinal_index(low)
                if idx is not None and idx < len(self._last_task_results):
                    row=self._last_task_results[idx]
                    if row["status"]=="Completed": self.respond(f"{row['title']} is already completed."); return True
                    return self._queue_record_confirmation("complete","task",row,[r["id"] for r in pending])
                # Bare follow-ups such as "done", "task done", or "complete the task"
                # act on the pending-task list Intoy just showed instead of becoming
                # a query for historical completed tasks. Never guess if several remain.
                if len(pending)==1:
                    return self._queue_record_confirmation("complete","task",pending[0],[pending[0]["id"]])
                if len(pending)>1:
                    ids=[r["id"] for r in pending[:8]]
                    self._pending_intoy={"type":"choose_record_action","action":"complete","entity":"task","candidate_ids":ids}
                    choices="; ".join(f"{i+1}. {self._record_label('task',r)}" for i,r in enumerate(pending[:6]))
                    extra=f" I found {len(pending)-6} more pending tasks." if len(pending)>6 else ""
                    self.respond(f"I found more than one pending task: {choices}.{extra} Which task do you want me to mark as completed?",follow_up=True)
                    return True
        return False

    def _complete_task_from_intoy(self,task_id,accomplishment):
        r=self.db.execute("SELECT * FROM tasks WHERE id=?",(task_id,)).fetchone()
        if not r: self.respond("I couldn't find that task anymore."); return True
        if r["status"]=="Completed": self.respond(f"{r['title']} is already completed."); return True
        accomplishment=(accomplishment or "").strip()
        if not accomplishment: self._pending_intoy={"type":"task_accomplishment","task_id":task_id,"task_title":r["title"]}; self.respond("Please tell me what you accomplished for that task.",follow_up=True); return True
        before=self._rowdict(r); now=datetime.now().isoformat(timespec="seconds")
        self.db.execute("UPDATE tasks SET status='Completed',accomplishment=?,completed_at=?,modified_at=? WHERE id=?",(accomplishment,now,now,task_id))
        after=self._rowdict(self.db.execute("SELECT * FROM tasks WHERE id=?",(task_id,)).fetchone()); self._audit("task",task_id,"completed via Intoy voice",before,after); self.db.commit(); self.refresh_all()
        self._last_task_results=[self.db.execute("SELECT * FROM tasks WHERE id=?",(x["id"],)).fetchone() for x in self._last_task_results if self.db.execute("SELECT 1 FROM tasks WHERE id=?",(x["id"],)).fetchone()]
        self.respond(f"Done. {r['title']} is completed and I recorded your accomplishment.",state="completed"); return True

    def _quick_intent(self,raw):
        """Fast deterministic commands. Object words win before generic action words."""
        q=raw.lower().strip(); personal=r"\b(do i|did i|my\b|i have|show me|list|any\b|next\b|upcoming\b|today\b|tomorrow\b|yesterday\b|completed\b|done\b|pending\b|how many|when\b)"
        if self._is_stop_command(q): return "stop"
        nav=self._navigation_intent(raw)
        if nav: return nav
        destructive=r"\b(delete|remove|erase|cancel)\b"
        if re.search(r"\bmeetings?\b",q) and re.search(destructive,q): return "delete_meeting"
        if re.search(r"\b(?:reminders?|alerts?)\b",q) and re.search(destructive,q): return "delete_reminder"
        if re.search(r"\btasks?\b",q) and re.search(destructive,q): return "delete_task"
        if re.search(r"\bremind me\b",q) or (re.search(r"\breminders?\b",q) and re.search(r"\b(create|add|set|make|schedule)\b",q)): return "create_reminder"
        if re.search(r"\bmeetings?\b",q) and re.search(r"\b(create|make|add|schedule|set|book|arrange)\b",q): return "create_meeting"
        if re.search(r"^\s*(?:complete|finish|done with|mark(?:\s+as)?(?:\s+completed|\s+done)?)\s+(?:my\s+|the\s+)?task\b",q): return "complete_task"
        if re.search(r"\b(i (?:already )?(?:finished|completed)|i(?:'m| am) done with|finished|completed|done with)\b",q) and re.search(r"\btask\b",q): return "complete_task"
        if re.search(r"\btasks?\b",q) and re.search(r"\b(create|make|add|set)\b",q): return "create_task"
        # In an active task context, action-only follow-ups must win over status queries.
        # "show completed tasks" remains a query; "done" / "task done" / "complete the task" is an action.
        if self._last_context_kind=="task" and re.fullmatch(r"(?:task\s+)?(?:done|complete|completed|finished)|(?:complete|finish|mark)\s+(?:the\s+|this\s+|that\s+|my\s+)?task|mark\s+(?:it|this|that)\s+(?:as\s+)?(?:done|completed)",q): return "complete_task"
        if re.search(r"\bmeetings?\b",q) and re.search(personal,q): return "query_meeting"
        if re.search(r"\breminders?\b",q) and re.search(personal,q): return "query_reminder"
        if re.search(r"\btasks?\b",q) and re.search(personal,q): return "query_task"
        if re.search(r"\b(pending|completed|done)\b",q) and self._last_context_kind=="task": return "query_task"
        if re.search(r"\b(open|show|view)\b.*\breport\b",q) or q in ("report","daily report"): return "open_report"
        if re.search(r"\b(open|go to|show)\b.*\bsettings\b",q): return "open_settings"
        if re.search(r"\b(open|go to)\b.*\btasks?\s*(?:page|form)?\b",q): return "open_tasks"
        if re.search(r"\b(open|go to)\b.*\bmeetings?\s*(?:page|form)?\b",q): return "open_meetings"
        if re.search(r"\b(open|go to)\b.*\breminders?\s*(?:page|form)?\b",q): return "open_reminders"
        return None

    def process_intoy_command(self,raw):
        raw=re.sub(r"(?i)^\s*(?:hey\s+)?(?:intoy|in\s+toy)[,\s]*","",raw).strip()
        raw=re.sub(r"(?i)^(?:great|crate|creates|created|craig)(\s+(?:me\s+)?(?:a\s+)?(?:new\s+)?(?:priority\s+)?(?:task|meeting|reminder)s?\b)",r"create\1",raw)
        if not raw: self.respond("Yes, Boss?",follow_up=True); return
        previous_request=getattr(self,"_last_user_request","")
        self._last_user_request=raw
        if self._is_stop_command(raw): self.stop_intoy(); return
        # A pending confirmation/follow-up owns the next reply.  Handle it before
        # generic memory/local intelligence so "yes", a task name, or an address
        # cannot be accidentally interpreted as a new request.
        if self._handle_intoy_context(raw): return
        if self._handle_followup_query(raw): return
        personal_key=self._personal_question_key(raw)
        if personal_key and self._handle_personal_question(raw,personal_key): return
        nav_intent=self._navigation_intent(raw)
        if nav_intent and self._navigate_intoy(nav_intent): return
        # Explicit browse wording is a command, not a suggestion to Ollama.  It is
        # routed before local/KAT matching so "search online for ..." always browses.
        if self._is_explicit_web_command(raw):
            if self._runtime_web_enabled!="on":
                self.respond("Online Intelligence is turned off in Settings. Turn it on and ask me to search online again.")
                return
            web_request=raw
            if self._is_bare_web_command(raw):
                if not previous_request:
                    self.respond("Tell me what you want me to search for online.",follow_up=True); return
                previous_personal=self._personal_question_key(previous_request)
                if previous_personal:
                    self._last_user_request=previous_request
                    self._handle_personal_question(previous_request,previous_personal); return
                web_request=previous_request; self._last_user_request=previous_request
            private_key=self._private_personal_web_key(web_request)
            if private_key:
                self._handle_personal_question(web_request,private_key); return
            self._launch_ai_job(web_request,force_web=True); return
        if self._handle_memory_command(raw): return
        if self._maybe_learn_stable_fact(raw): return
        if self._answer_system_question(raw): return
        if self._is_kat_schedule_query(raw): self._query_kat_schedule(raw); return
        quick=self._quick_intent(raw)
        if quick:
            if quick=="stop": self.stop_intoy(); return
            self._route_intoy_command(raw,None,quick); return
        # Current/public questions take the live-web path before broad local
        # lexical matching. High-confidence KAT commands/queries have already
        # been handled above, so words such as "task" in a current product/news
        # question cannot accidentally open the user's task list.
        if self._should_web_search(raw,None):
            self._launch_ai_job(raw,force_web=True); return
        local=self.local_intelligence.match(raw)
        if local and self._handle_local_match(raw,local): return
        learned_intent=self._learned_intent(raw)
        if learned_intent:
            self._route_intoy_command(raw,None,learned_intent); return
        self._launch_ai_job(raw)

    def _launch_ai_job(self,raw,force_web=False):
        self._last_query=None  # a general/web question ends the task/meeting follow-up context
        self._ai_job_seq += 1; job=self._ai_job_seq; self._active_ai_job=job; self._ai_busy=True; self.stop_btn.setEnabled(True)
        status="Searching online, Boss…" if force_web or self._should_web_search(raw,None) else "Thinking, Boss…"
        self.set_intoy_state("thinking",status); self.intoy_msg.setToolTip("Intoy is working in the background. KAT remains usable."); self._perf_mark("ai_start")
        conversation=list(self._conversation[-4:]); memory_context="" if self._is_kat_operational_question(raw) else self._relevant_memory_context(raw)
        threading.Thread(target=self._ai_worker,args=(job,raw,conversation,memory_context,force_web),daemon=True).start()

    def _ai_worker(self,job,raw,conversation,memory_context="",force_web=False):
        """No SQLite and no QWidget access in this worker."""
        try:
            ai=None if force_web else (self._ollama_intent(raw) if self._looks_like_kat_request(raw) else None)
            intent=(ai or {}).get("intent","unknown")
            if intent in {"create_task","complete_task","delete_task","create_meeting","delete_meeting","create_reminder","delete_reminder","query_task","query_meeting","query_reminder","open_overview","open_report","open_settings","open_tasks","open_meetings","open_reminders","open_general_settings","open_intoy_settings","open_ai_settings","open_memory_settings","open_notification_settings","open_audio_settings","open_backup_settings","open_system_health","open_default_tasks"}:
                self.ai_done.emit({"job":job,"raw":raw,"kind":"route","ai":ai}); return
            web_required=bool(force_web or self._should_web_search(raw,ai))
            web_results=[]
            if web_required:
                query=(ai or {}).get("web_query") or self._clean_web_query(raw)
                web_results=self._web_search(query)
                if not web_results:
                    answer="I couldn't retrieve reliable current information online right now, so I won't guess from my older local AI knowledge. Please try the online search again."
                    self.ai_done.emit({"job":job,"raw":raw,"kind":"answer","ai":ai,"answer":answer,"web":[],"web_required":True}); return
            # Fast path: simple live lookups do not need a second Ollama round trip.
            # Complex comparisons/explanations still use Ollama to synthesize the evidence.
            if web_results and not self._web_requires_synthesis(raw):
                answer=self._web_fallback_answer(raw,web_results)
            else:
                answer=self._ollama_chat(raw,web_results,conversation,memory_context)
            if web_results and self._web_answer_conflicts(raw,answer,web_results):
                self._write_debug("Stale Ollama answer blocked",raw)
                answer=self._web_fallback_answer(raw,web_results)
            if web_results and not answer: answer=self._web_fallback_answer(raw,web_results)
            if web_results: answer=self._strip_web_urls(answer)
            self.ai_done.emit({"job":job,"raw":raw,"kind":"answer","ai":ai,"answer":answer,"web":web_results,"web_required":web_required})
        except Exception as ex:
            self._write_debug("AI worker failed",ex); self.ai_done.emit({"job":job,"raw":raw,"kind":"error","error":repr(ex)})

    def _on_ai_done(self,result):
        if result.get("job")!=self._active_ai_job:
            return
        self._ai_busy=False
        if self._tts_proc is None and not self._mic_lock.locked():
            self.stop_btn.setEnabled(False)
        raw=result.get("raw",""); kind=result.get("kind"); ai=result.get("ai")
        elapsed=self._perf_elapsed_ms("ai_start")
        if elapsed is not None: self._write_debug("Intoy AI latency",f"{elapsed} ms | {kind} | {raw[:80]}")
        if kind=="route":
            intent=(ai or {}).get("intent","")
            if self._route_intoy_command(raw,ai):
                self._learn_expression(raw,intent,source="Ollama route",confidence=.96)
                return
            self.respond("I understood that as a KAT request, but I need you to rephrase it.")
            return
        if kind=="answer":
            answer=result.get("answer"); web_results=result.get("web") or []; web_required=bool(result.get("web_required"))
            if answer:
                self._conversation.extend([{"role":"user","content":raw},{"role":"assistant","content":answer}])
                self._conversation=self._conversation[-12:]
                self._last_web_sources=web_results
                action="general_ai_web" if web_results else ("web_unavailable" if web_required else "general_ai")
                self.log_intoy(raw,action)
                if web_results:
                    answer=self._strip_web_urls(answer)
                    source_names=[]
                    for r in web_results:
                        name=(r.get("site") or self._web_site_name(r.get("url"),r.get("title"))).strip()
                        if name and name not in source_names: source_names.append(name)
                    source_text=("\nSources: "+" | ".join(source_names)) if source_names else ""
                    self.respond(answer+source_text,speak_text=answer)
                    return
                self.respond(answer); return
            self.respond(self._ai_unavailable_message())
            return
        self.respond("I couldn't finish that request. Please try again.")

    def _route_intoy_command(self,raw,ai=None,forced_intent=None):
        intent=forced_intent or (ai or {}).get("intent","")
        if intent=="stop": self.stop_intoy(); return True
        navigation_intents={"open_overview","open_report","open_settings","open_tasks","open_meetings","open_reminders","open_general_settings","open_intoy_settings","open_ai_settings","open_memory_settings","open_notification_settings","open_audio_settings","open_backup_settings","open_system_health","open_default_tasks"}
        if intent in navigation_intents: return self._navigate_intoy(intent)
        if intent=="query_task": self.log_intoy(raw,"query_task",json.dumps(ai or {})); self._query_intoy("task",raw,ai); return True
        if intent=="query_meeting": self.log_intoy(raw,"query_meeting",json.dumps(ai or {})); self._query_intoy("meeting",raw,ai); return True
        if intent=="query_reminder": self.log_intoy(raw,"query_reminder",json.dumps(ai or {})); self._query_intoy("reminder",raw,ai); return True
        original_intent=intent
        # Safety gate: the explicit object word in the user's original request wins over an accidental AI classification.
        q=raw.lower()
        destructive=r"\b(delete|remove|erase|cancel)\b"
        if re.search(r"\bmeetings?\b",q) and re.search(destructive,q): intent="delete_meeting"
        elif re.search(r"\b(?:reminders?|alerts?)\b",q) and re.search(destructive,q): intent="delete_reminder"
        elif re.search(r"\btasks?\b",q) and re.search(destructive,q): intent="delete_task"
        elif re.search(r"\bmeeting\b",q) and re.search(r"\b(create|make|add|schedule|set|book|arrange)\b",q): intent="create_meeting"
        elif ("remind me" in q or "reminder" in q) and re.search(r"\b(create|make|add|set|schedule|remind)\b",q): intent="create_reminder"
        elif re.search(r"\btask\b",q) and re.search(r"\b(create|make|add|set)\b",q): intent="create_task"
        normalized=(raw if intent!=original_intent else (self._ai_normalized_creation(raw,ai) if ai else raw))
        if intent=="delete_task": self.log_intoy(raw,"delete_task_request",json.dumps(ai or {})); self._begin_record_action("delete","task",raw); return True
        if intent=="delete_meeting": self.log_intoy(raw,"delete_meeting_request",json.dumps(ai or {})); self._begin_record_action("delete","meeting",raw); return True
        if intent=="delete_reminder": self.log_intoy(raw,"delete_reminder_request",json.dumps(ai or {})); self._begin_record_action("delete","reminder",raw); return True
        if intent=="complete_task": self.log_intoy(raw,"complete_task",json.dumps(ai or {})); self._intoy_complete_task(normalized); return True
        if intent=="create_reminder": self.log_intoy(raw,"create_reminder",json.dumps(ai or {})); self._save_intoy_reminder(normalized); return True
        if intent=="create_meeting": self.log_intoy(raw,"create_meeting",json.dumps(ai or {})); self._save_intoy_meeting(normalized); return True
        if intent=="create_task": self.log_intoy(raw,"create_task",json.dumps(ai or {})); self._save_intoy_task(normalized); return True
        return False
    def start_wake_word(self):
        import platform
        if SELF_CHECK: return
        if self._runtime_wake_word!="on" or self._voice_session: return
        if platform.system()!="Windows":
            if hasattr(self,"wake_btn"): self.wake_btn.setText("Wake: MANUAL")
            return
        if self._mic_lock.locked() or self._ai_busy or self._tts_proc is not None: return
        if self._wake_proc is not None and self._wake_proc.poll() is None: return
        script=BASE/"intoy_wake_windows.ps1"
        if not script.exists():
            if hasattr(self,"wake_btn"): self.wake_btn.setText("Wake: ERROR")
            return
        try:
            self._wake_stop.clear(); self._wake_ready=False
            if hasattr(self,"wake_btn"): self.wake_btn.setText("Wake: STARTING")
            self._wake_proc=subprocess.Popen(["powershell","-NoProfile","-ExecutionPolicy","Bypass","-File",str(script)],stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,text=True,bufsize=1,creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
            self._wake_reader=threading.Thread(target=self._wake_reader_loop,daemon=True); self._wake_reader.start()
        except Exception as ex:
            self._wake_proc=None; self._write_debug("Wake start failed",ex)
            if hasattr(self,"wake_btn"): self.wake_btn.setText("Wake: ERROR")

    def _write_debug(self,label,value=""):
        try:
            with open(DATA_DIR/"intoy_debug.log","a",encoding="utf-8") as f:
                f.write(f"{datetime.now().isoformat(timespec='seconds')} | {label} | {value}\n")
        except Exception: pass

    def _get_input_device(self):
        import sounddevice as sd
        saved=str(getattr(self,"_runtime_microphone_device","default") or "default")
        if saved!="default":
            try:
                idx=int(saved); info=sd.query_devices(idx)
                if info.get("max_input_channels",0)>0: return idx,float(info.get("default_samplerate") or 16000)
            except Exception: pass
        try:
            default=sd.default.device; idx=default[0] if isinstance(default,(tuple,list)) else default
            if idx is not None and int(idx)>=0:
                info=sd.query_devices(int(idx))
                if info.get("max_input_channels",0)>0: return int(idx),float(info.get("default_samplerate") or 16000)
        except Exception: pass
        for i,info in enumerate(sd.query_devices()):
            if info.get("max_input_channels",0)>0: return i,float(info.get("default_samplerate") or 16000)
        raise RuntimeError("NO_INPUT_DEVICE")

    def _wake_reader_loop(self):
        proc=self._wake_proc
        if not proc or not proc.stdout: return
        detected=False
        try:
            for line in proc.stdout:
                if self._wake_stop.is_set(): break
                line=line.strip()
                if line.startswith("READY|"):
                    self._wake_ready=True; self.wake_status.emit("Wake: READY"); continue
                if line.startswith("WAKE|"):
                    detected=True; parts=line.split("|"); heard=parts[1].strip() if len(parts)>1 else "hey intoy"; conf=parts[2].strip() if len(parts)>2 else ""
                    self._write_debug("Wake detected",f"{heard} | confidence={conf}"); self.wake_heard.emit(heard); break
        except Exception as ex: self._write_debug("Wake reader error",ex)
        finally:
            if not detected and not self._wake_stop.is_set() and self._runtime_wake_word=="on": self.wake_status.emit("Wake: ERROR")

    def stop_wake_word(self):
        self._wake_stop.set(); self._wake_ready=False; proc=self._wake_proc; self._wake_proc=None
        if proc is not None and proc.poll() is None:
            try: proc.terminate()
            except Exception:
                try: proc.kill()
                except Exception: pass

    def _on_wake_heard(self,heard):
        self.stop_wake_word(); self._voice_session=True; self._listen_cancel.clear(); self._perf_mark("wake")
        self.set_intoy_state("wake","Wake detected. Listening, Boss…"); self._play_wake_chime()
        text=(heard or "").strip(); rest=re.sub(r"(?i)^\s*hey\s+(?:intoy|in\s+toy)[,\s]*","",text).strip()
        if rest and rest.lower() not in ("hey intoy","hey in toy"):
            self.intoy_msg.setPlainText("You said: "+text); self.process_intoy_command(rest); return
        QTimer.singleShot(120,lambda:self.listen_intoy(followup=False,from_wake=True))

    def _on_wake_status(self,text):
        if hasattr(self,"wake_btn") and text.lower().startswith("wake:"): self.wake_btn.setText(text)
        if text=="Wake: READY" and not self._voice_session and self._intoy_state=="idle":
            self.set_intoy_state("idle","Ready, Boss. Say ‘Hey Intoy’. ")
        elif text=="Wake: ERROR" and not self._voice_session:
            self.set_intoy_state("error","Wake listener needs attention. Manual Talk still works.")

    def toggle_wake_word(self):
        current=self._runtime_wake_word; value="off" if current=="on" else "on"
        self.db.execute("INSERT OR REPLACE INTO settings(key,value) VALUES('wake_word',?)",(value,)); self.db.commit(); self._runtime_wake_word=value
        if value=="on":
            self.wake_btn.setText("Wake: STARTING"); self._voice_session=False; self.start_wake_word(); self.respond("Wake word is on.",restart_wake=True,follow_up=False)
        else:
            self.stop_wake_word(); self.wake_btn.setText("Wake: OFF"); self.respond("Wake word is off.",restart_wake=False,follow_up=False)

    def listen_intoy(self,followup=False,from_wake=False):
        self.stop_wake_word()
        if not followup and not from_wake and self._tts_proc is not None: self._terminate_tts()
        self._voice_session=True; self._listening_followup=bool(followup); self._listen_cancel.clear(); self.mic.setEnabled(False); self.stop_btn.setEnabled(True)
        maxs=max(float(self._runtime_max_listen_seconds),self._runtime_followup_seconds+2 if followup else 0)
        self.mic.setText("Listening…"); self.set_intoy_state("listening",("Listening for your follow-up…" if followup else "Listening, Boss…"))
        QTimer.singleShot(80,lambda:self._begin_command_listen(followup,maxs))

    def _begin_command_listen(self,followup=False,max_seconds=None):
        if self._mic_lock.locked():
            self.mic.setEnabled(True); self.mic.setText("🎙 Talk"); return self.respond("The microphone is still busy. Please try again.",follow_up=False)
        threading.Thread(target=self._listen_worker,args=(followup,max_seconds),daemon=True).start()

    def _record_until_silence(self,max_seconds=None,silence_seconds=None,start_timeout=4.0):
        import sounddevice as sd; import numpy as np
        max_seconds=float(max_seconds if max_seconds is not None else self._runtime_max_listen_seconds); silence_seconds=float(silence_seconds if silence_seconds is not None else self._runtime_silence_seconds)
        device,default_rate=self._get_input_device(); self._active_input_device=device; sample_rate=16000
        try: sd.check_input_settings(device=device,channels=1,dtype="int16",samplerate=sample_rate)
        except Exception: sample_rate=int(default_rate or 44100); sd.check_input_settings(device=device,channels=1,dtype="int16",samplerate=sample_rate)
        block=max(256,int(sample_rate*0.04)); frames=[]; started=False; silent=0.0; elapsed=0.0; noise=[]; speech_blocks=0; threshold=320.0
        mult={"low":2.45,"normal":2.05,"high":1.65}.get(getattr(self,"_runtime_mic_sensitivity","normal"),2.05)
        try:
            with sd.InputStream(device=device,samplerate=sample_rate,channels=1,dtype="int16",blocksize=block) as stream:
                while elapsed < max_seconds:
                    if self._listen_cancel.is_set(): raise RuntimeError("CANCELLED")
                    data,_=stream.read(block); arr=data[:,0].copy(); frames.append(arr); rms=float(np.sqrt(np.mean(arr.astype(np.float32)**2))) if len(arr) else 0.0; elapsed += block/sample_rate
                    if not started and len(noise)<10:
                        noise.append(rms); med=float(np.median(noise)); threshold=max(200.0,min(900.0,med*mult))
                    if rms > threshold:
                        speech_blocks += 1
                        if speech_blocks>=2: started=True
                        silent=0.0
                    else:
                        speech_blocks=0
                        if started:
                            silent += block/sample_rate
                            if silent >= silence_seconds: break
                        elif elapsed >= start_timeout: raise RuntimeError("NO_SPEECH")
        except Exception as ex:
            if "CANCELLED" not in repr(ex): self._write_debug(f"InputStream failed on device {device} at {sample_rate} Hz",ex)
            raise
        if self._listen_cancel.is_set(): raise RuntimeError("CANCELLED")
        if not started: raise RuntimeError("NO_SPEECH")
        return np.concatenate(frames),sample_rate

    def _transcribe_audio(self,audio,sample_rate):
        import speech_recognition as sr
        fd,wav_path=tempfile.mkstemp(suffix=".wav"); __import__("os").close(fd)
        try:
            with wave.open(wav_path,"wb") as wf: wf.setnchannels(1); wf.setsampwidth(2); wf.setframerate(sample_rate); wf.writeframes(audio.astype("int16").tobytes())
            rec=sr.Recognizer(); rec.energy_threshold=250
            with sr.AudioFile(wav_path) as source: clip=rec.record(source)
            return rec.recognize_google(clip,language="en-PH")
        finally:
            try: __import__("os").remove(wav_path)
            except Exception: pass

    def _listen_worker(self,followup=False,max_seconds=None):
        try:
            with self._mic_lock:
                start_timeout=min(self._runtime_followup_seconds,12.0) if followup else 4.5
                audio,sr0=self._record_until_silence(max_seconds=max_seconds,start_timeout=start_timeout)
                if self._listen_cancel.is_set(): return
                text=self._transcribe_audio(audio,sr0)
                if self._listen_cancel.is_set(): return
            self.heard.emit(text)
        except Exception as ex:
            if "CANCELLED" not in repr(ex): self.listen_error.emit(repr(ex))

    def on_heard(self,text):
        self._listening_followup=False; self.mic.setEnabled(True); self.mic.setText("🎙 Talk")
        if self._listen_cancel.is_set(): self.stop_btn.setEnabled(False); return
        elapsed=self._perf_elapsed_ms("wake"); self._intoy_perf.pop("wake",None)
        if elapsed is not None: self._write_debug("Wake-to-transcript",f"{elapsed} ms | {text}")
        if self._is_stop_command(text): self.stop_intoy(); return
        if isinstance(self.intoy_msg,QTextEdit): self.intoy_msg.setPlainText("You said: "+text)
        else: self.intoy_msg.setText("You said: "+text)
        self.process_intoy_command(text)

    def on_listen_error(self,error):
        followup=self._listening_followup; self._listening_followup=False; self.mic.setEnabled(True); self.mic.setText("🎙 Talk"); self._write_debug("Command listen error",error); err=str(error)
        if followup and "NO_SPEECH" in err:
            self._end_voice_session(); return
        if "NO_SPEECH" in err: msg="I didn't hear a command."
        elif "NO_INPUT_DEVICE" in err: msg="Windows did not report any usable microphone input device."
        elif "PortAudioError" in err or "Invalid number of channels" in err or "Error opening InputStream" in err: msg="I couldn't open the microphone input. Check the Windows input device and try again."
        elif "UnknownValueError" in err: msg="I heard audio but couldn't understand the words. Please try again."
        else: msg="I couldn't process the microphone input. The technical error is in intoy_debug.log."
        self.respond(msg,follow_up=False,state="error")

    def _meeting_notification_minutes(self,row=None):
        raw=""
        if row is not None:
            try: raw=(row["notification_minutes"] or "").strip()
            except Exception: raw=""
        if not raw: raw=self._setting("meeting_notification_minutes","30,20,10,5")
        return parse_notification_minutes(raw) or [30,20,10,5]

    def _meeting_notification_sound(self,row=None):
        sound=""
        if row is not None:
            try: sound=(row["notification_sound"] or "").strip()
            except Exception: sound=""
        if not sound or sound=="Default": sound=self._setting("meeting_notification_sound","Bell 1")
        return sound if sound in MEETING_BELL_NAMES else "Bell 1"

    def _meeting_threshold_for_minutes(self, mins, intervals=None):
        """Map remaining time to one editable warning band, never a burst of missed alerts."""
        try: mins=float(mins)
        except Exception: return None
        intervals=sorted(set(intervals or [30,20,10,5]),reverse=True)
        if mins<=0 or not intervals or mins>max(intervals): return None
        candidates=[x for x in intervals if x>=mins]
        return min(candidates) if candidates else None

    def _meeting_notification_fired(self, meeting_id, minutes_before):
        try:
            return self.db.execute("SELECT 1 FROM meeting_notification_log WHERE meeting_id=? AND minutes_before=?",(int(meeting_id),int(minutes_before))).fetchone() is not None
        except Exception:
            return False

    def _mark_meeting_notification(self, meeting_id, minutes_before):
        try:
            self.db.execute("INSERT OR IGNORE INTO meeting_notification_log(meeting_id,minutes_before,fired_at) VALUES(?,?,?)",
                (int(meeting_id),int(minutes_before),datetime.now().isoformat(timespec="seconds")))
            self.db.commit()
        except Exception as ex:
            self._write_debug("Meeting notification log failed",ex)

    def _stop_meeting_bell(self):
        proc=getattr(self,"_meeting_bell_proc",None); self._meeting_bell_proc=None
        if proc is not None and proc.poll() is None:
            try: proc.terminate()
            except Exception:
                try: proc.kill()
                except Exception: pass
        if platform.system()=="Windows":
            try:
                import winsound
                winsound.PlaySound(None,winsound.SND_PURGE)
            except Exception:
                pass

    def _meeting_bell_path(self,sound_name):
        mapping={
            "Bell 1":"intoy_meeting_bell_1_10s.wav",
            "Bell 2":"intoy_meeting_bell_2_10s.wav",
            "Bell 3":"intoy_meeting_bell_3_10s.wav",
            "Bell 4":"intoy_meeting_bell_4_10s.wav",
        }
        filename=mapping.get(sound_name)
        return BASE/"assets"/filename if filename else None

    def _play_meeting_bell(self,sound_name=None,preview=False):
        """Play the selected built-in meeting bell asynchronously for about 10 seconds."""
        if not preview and getattr(self,"_runtime_meeting_bell_5min","on")!="on": return False
        sound_name=sound_name or getattr(self,"_runtime_meeting_notification_sound","Bell 1")
        if sound_name=="Silent": return False
        bell=self._meeting_bell_path(sound_name)
        if not bell or not bell.exists():
            self._write_debug("Meeting bell missing",bell); return False
        self._stop_meeting_bell()
        try:
            system=platform.system()
            if system=="Windows":
                import winsound
                winsound.PlaySound(str(bell),winsound.SND_FILENAME|winsound.SND_ASYNC)
                QTimer.singleShot(10500,self._stop_meeting_bell)
                return True
            if system=="Darwin":
                self._meeting_bell_proc=subprocess.Popen(["afplay",str(bell)],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
                return True
            player=shutil.which("paplay") or shutil.which("aplay")
            if player:
                self._meeting_bell_proc=subprocess.Popen([player,str(bell)],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
                return True
        except Exception as ex:
            self._write_debug("Meeting bell playback failed",ex)
        return False

    def _notify_meeting(self,row,minutes_before):
        dt=self._safe_dt(row["meeting_at"]); people=(row["participants"] or "").strip()
        who=f" with {people}" if people else ""
        intervals=self._meeting_notification_minutes(row); final_warning=(minutes_before==min(intervals))
        title="KAT — Meeting Starting Soon" if final_warning else "KAT — Meeting Reminder"
        msg=f"{row['title']}{who} starts in {minutes_before} minutes at {dt.strftime('%I:%M %p')}."
        icon=QSystemTrayIcon.Warning if final_warning else QSystemTrayIcon.Information
        duration=12000 if final_warning else 8000
        self.tray.showMessage(title,msg,icon,duration)
        bell_started=self._play_meeting_bell(self._meeting_notification_sound(row)) if final_warning else False
        if getattr(self,"_runtime_meeting_voice_notifications","on")=="on" and getattr(self,"_runtime_voice_enabled","on")=="on":
            voice_msg=f"Boss, your meeting {row['title']}{who} starts in {minutes_before} minutes."
            try:
                if final_warning and bell_started:
                    QTimer.singleShot(10200,lambda m=voice_msg:self.speak(m))
                else: self.speak(voice_msg)
            except Exception as ex: self._write_debug("Meeting voice notification failed",ex)
        self._mark_meeting_notification(row["id"],minutes_before)

    def closeEvent(self,event):
        self._listen_cancel.set()
        self.stop_wake_word()
        self._terminate_tts()
        self._stop_meeting_bell()
        try: self.db.close()
        except Exception: pass
        event.accept()

    def check_notifications(self):
        now=datetime.now(); today=now.date(); today_s=today.isoformat()
        if getattr(self,"_last_task_day",None)!=today:
            self._last_task_day=today; self.ensure_default_tasks(today); self.refresh_all()
        # Date-based task notification: one daily notice for carried-over pending work.
        if self._setting("task_notifications","on")=="on":
            overdue=self.db.execute("SELECT * FROM tasks WHERE status!='Completed' AND task_date<? ORDER BY task_date,title",(today_s,)).fetchall()
            key=("tasks-overdue",today_s)
            if overdue and key not in self.reminded:
                self.reminded.add(key); msg=f"You have {len(overdue)} unfinished task{'s' if len(overdue)!=1 else ''} carried over from earlier dates."; self.tray.showMessage("KAT — Tasks",msg,QSystemTrayIcon.Information,8000)

        # Meetings use an editable persistent countdown. The current time band maps
        # to one alert only, so resuming KAT never fires a burst of missed warnings.
        if self._setting("meeting_notifications","on")=="on":
            rows=self.db.execute("SELECT * FROM meetings WHERE status!='Held' ORDER BY meeting_at,id").fetchall()
            for r in rows:
                try: due=datetime.fromisoformat(r["meeting_at"])
                except Exception: continue
                mins=(due-now).total_seconds()/60.0; intervals=self._meeting_notification_minutes(r); threshold=self._meeting_threshold_for_minutes(mins,intervals)
                if threshold and not self._meeting_notification_fired(r["id"],threshold): self._notify_meeting(r,threshold)

        # Reminders remain a single near-due notification and are de-duplicated
        # for the current app session.
        if self._setting("reminder_notifications","on")=="on":
            rows=self.db.execute("SELECT * FROM reminders WHERE status!='Done' ORDER BY remind_at,id").fetchall()
            for r in rows:
                try: due=datetime.fromisoformat(r["remind_at"])
                except Exception: continue
                mins=(due-now).total_seconds()/60; key=("reminders",r["id"])
                if 0<=mins<=10 and key not in self.reminded:
                    self.reminded.add(key); msg=f"Reminder: {r['title']} is due in {max(1,int(mins))} minutes."; self.tray.showMessage("KAT — Intoy",msg,QSystemTrayIcon.Information,8000)
                    if getattr(self,"_runtime_voice_enabled","on")=="on":
                        try: self.speak(f"Boss, reminder: {r['title']} is due in {max(1,int(mins))} minutes.")
                        except Exception: pass
        if self._setting("daily_summary","off")=="on" and now.hour>=8 and getattr(self,"_summary_day",None)!=today:
            self._summary_day=today
            pending=self.db.execute("SELECT COUNT(*) FROM tasks WHERE task_date=? AND status!='Completed'",(today_s,)).fetchone()[0]
            meetings=self.db.execute("SELECT COUNT(*) FROM meetings WHERE substr(meeting_at,1,10)=? AND status!='Held'",(today_s,)).fetchone()[0]
            reminders=self.db.execute("SELECT COUNT(*) FROM reminders WHERE substr(remind_at,1,10)=? AND status!='Done'",(today_s,)).fetchone()[0]
            self.tray.showMessage("KAT — Daily Summary",f"Today: {pending} pending task(s), {meetings} meeting(s), {reminders} reminder(s).",QSystemTrayIcon.Information,9000)

def _headless_update():
    """--update-now: check, download and install the newest release without any windows (used by automated tests)."""
    log=DATA_DIR/"update.log"
    try:
        info=kat_updater.check(APP_VERSION)
        if info is None: kat_updater.log_line(log,f"--update-now: {APP_VERSION} is up to date"); return 0
        package=kat_updater.download(info)
        kat_updater.log_line(log,f"--update-now: {APP_VERSION} -> {info.version}")
        relaunch=[a for a in os.environ.get("KAT_UPDATE_RELAUNCH","").split("|") if a]
        kat_updater.apply(package,info,log,relaunch_args=relaunch)
        return 0
    except Exception as ex:
        kat_updater.log_line(log,f"--update-now failed: {ex!r}"); return 1

if __name__=="__main__":
    if "--update-now" in sys.argv: sys.exit(_headless_update())
    app=QApplication(sys.argv)
    icon_path=BASE/"assets"/"kat_icon.ico"
    if icon_path.exists(): app.setWindowIcon(QIcon(str(icon_path)))
    app.setStyleSheet(build_qss("light","Purple")); w=KAT()
    if SELF_CHECK:
        def _finish_self_check():
            problems=[]
            try:
                if w.db.execute("PRAGMA integrity_check").fetchone()[0].lower()!="ok": problems.append("database")
                for t in ("tasks","meetings","reminders","intoy_memory","settings"): w.db.execute(f"SELECT COUNT(*) FROM {t}").fetchone()
                if not (BASE/"assets"/"kat_logo.png").exists(): problems.append("assets")
                if APP_VERSION=="0.0.0": problems.append("version")
                if not w.isVisible(): problems.append("window")
            except Exception as ex: problems.append(repr(ex))
            report=f"KAT {APP_VERSION} self-check: {'OK' if not problems else 'FAILED '+', '.join(problems)}"
            target=SELF_CHECK.split("=",1)[1] if "=" in SELF_CHECK else None
            if target: Path(target).write_text(report,encoding="utf-8")
            print(report,flush=True)
            w.db.close(); app.exit(0 if not problems else 1)
        QTimer.singleShot(3000,_finish_self_check)
    if w._setting("start_minimized","off")=="on" and not SELF_CHECK: w.showMinimized()
    else: w.show()
    sys.exit(app.exec())
