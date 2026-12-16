# PyInstaller recipe for KAT Task Tracker (Windows .exe folder and macOS .app).
# Build from the repo root:  pyinstaller packaging/kat.spec --noconfirm
import sys
from pathlib import Path
from PyInstaller.utils.hooks import collect_data_files, collect_submodules, collect_dynamic_libs

ROOT = Path(SPECPATH).parent
VERSION = (ROOT / "VERSION").read_text().strip()
APP = "KAT Task Tracker"

datas = [
    (str(ROOT / "assets"), "assets"),
    (str(ROOT / "starter_db" / "kat_tracker.db"), "."),  # empty database for first launch
    (str(ROOT / "VERSION"), "."),
]
if sys.platform == "win32":
    datas += [(str(ROOT / "intoy_tts_windows.ps1"), "."), (str(ROOT / "intoy_wake_windows.ps1"), ".")]
datas += collect_data_files("speech_recognition")          # includes the flac converter it needs
binaries = []
try:  # PortAudio, the sound library behind sounddevice, ships in this helper package
    binaries += collect_dynamic_libs("_sounddevice_data"); datas += collect_data_files("_sounddevice_data")
except Exception:
    pass
hidden = ["kat_ollama", "kat_welcome", "kat_updater", "kat_qt_bootstrap", "intoy_local_intelligence",
          "sounddevice", "numpy", "speech_recognition"] + collect_submodules("ddgs")

a = Analysis(
    [str(ROOT / "kat_task_tracker.py")],
    pathex=[str(ROOT)],
    binaries=binaries,
    datas=datas,
    hiddenimports=hidden,
    excludes=["tkinter", "PySide6.QtWebEngineCore", "PySide6.QtWebEngineWidgets", "PySide6.QtQuick",
              "PySide6.QtQml", "PySide6.Qt3DCore", "PySide6.QtCharts", "PySide6.QtMultimedia", "PySide6.QtPdf"],
    noarchive=False,
)
pyz = PYZ(a.pure)

icon = str(ROOT / "assets" / "kat_icon.ico") if sys.platform == "win32" else str(ROOT / "packaging" / "KAT.icns")
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name=APP, console=False, icon=icon,
          version=str(ROOT / "packaging" / "win_version.txt") if sys.platform == "win32" else None)
coll = COLLECT(exe, a.binaries, a.datas, name=APP)

if sys.platform == "darwin":
    app = BUNDLE(
        coll,
        name=f"{APP}.app",
        icon=icon,
        bundle_identifier="com.jepa4tech.kat",
        version=VERSION,
        info_plist={
            "CFBundleName": APP,
            "CFBundleDisplayName": APP,
            "CFBundleShortVersionString": VERSION,
            "CFBundleVersion": VERSION,
            "LSMinimumSystemVersion": "12.0",
            "NSHighResolutionCapable": True,
            "NSMicrophoneUsageDescription": "Intoy listens to your voice so you can manage tasks, meetings and reminders by talking.",
            "LSApplicationCategoryType": "public.app-category.productivity",
        },
    )
