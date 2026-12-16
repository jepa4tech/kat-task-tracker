"""First-run welcome for KAT: introduces Intoy, learns the user's name, checks the
microphone and offers to set up the local AI. Shown once on a fresh install (or after
Reset all data) and can be run again from Settings > Backup."""
from datetime import date
from pathlib import Path

from PySide6.QtCore import Qt, QDate, QTimer
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDateEdit, QDialog, QFrame, QHBoxLayout, QLabel, QLineEdit,
    QProgressBar, QPushButton, QStackedWidget, QVBoxLayout, QWidget,
)

import kat_ollama


def first_name(full_name):
    return (full_name or "").strip().split(" ")[0] if (full_name or "").strip() else ""


def birthday_text(qdate):
    """Store birthdays the same way Intoy's memory does, e.g. 'January 15 1990'."""
    return qdate.toString("MMMM d yyyy")


class WelcomeDialog(QDialog):
    PAGES = ("welcome", "about", "microphone", "ai", "done")

    def __init__(self, owner):
        super().__init__(owner)
        self.owner = owner
        self.setWindowTitle("Welcome to KAT")
        self.setModal(True)
        self.setMinimumSize(560, 470)
        self.result_data = {}
        root = QVBoxLayout(self); root.setContentsMargins(26, 22, 26, 18); root.setSpacing(14)
        self.step_label = QLabel(); self.step_label.setObjectName("smallCaps"); root.addWidget(self.step_label)
        self.stack = QStackedWidget(); root.addWidget(self.stack, 1)
        for name in self.PAGES:
            self.stack.addWidget(getattr(self, f"_page_{name}")())
        nav = QHBoxLayout(); nav.setSpacing(10)
        self.skip_btn = QPushButton("Skip setup"); self.skip_btn.setObjectName("secondary"); self.skip_btn.clicked.connect(self._skip_all)
        self.back_btn = QPushButton("Back"); self.back_btn.setObjectName("secondary"); self.back_btn.clicked.connect(lambda: self._go(self.stack.currentIndex() - 1))
        self.next_btn = QPushButton("Next"); self.next_btn.setObjectName("primary"); self.next_btn.clicked.connect(self._next)
        nav.addWidget(self.skip_btn); nav.addStretch(); nav.addWidget(self.back_btn); nav.addWidget(self.next_btn)
        root.addLayout(nav)
        self._go(0)

    # ---------------------------------------------------------------- pages
    def _page(self, title, text=""):
        w = QWidget(); v = QVBoxLayout(w); v.setContentsMargins(0, 0, 0, 0); v.setSpacing(10)
        t = QLabel(title); t.setObjectName("pageTitle"); t.setWordWrap(True); v.addWidget(t)
        if text:
            s = QLabel(text); s.setObjectName("muted"); s.setWordWrap(True); v.addWidget(s)
        return w, v

    def _page_welcome(self):
        w, v = self._page("Hi, I'm Intoy.", "I'm the assistant inside KAT. I keep track of your tasks, meetings and reminders, "
                          "and you can talk to me or type to me. Let's get you set up — it takes about a minute.")
        logo = Path(__file__).resolve().parent / "assets" / "kat_logo.png"
        if logo.exists():
            img = QLabel(); pm = QPixmap(str(logo))
            if not pm.isNull():
                img.setPixmap(pm.scaledToHeight(150, Qt.SmoothTransformation)); img.setAlignment(Qt.AlignCenter); v.addWidget(img)
        note = QLabel("Everything you tell me stays on this computer.")
        note.setObjectName("muted"); note.setWordWrap(True); v.addWidget(note); v.addStretch()
        return w

    def _page_about(self):
        w, v = self._page("What should I call you?", "I'll remember this so I can greet you properly.")
        self.name_edit = QLineEdit(); self.name_edit.setPlaceholderText("Your name"); self.name_edit.setMaxLength(60)
        self.name_edit.textChanged.connect(lambda *_: self._update_nav()); v.addWidget(self.name_edit)
        self.bday_check = QCheckBox("Add my birthday (optional)"); v.addWidget(self.bday_check)
        self.bday_edit = QDateEdit(); self.bday_edit.setCalendarPopup(True); self.bday_edit.setDisplayFormat("MMMM d, yyyy")
        self.bday_edit.setDate(QDate(1990, 1, 1)); self.bday_edit.setMaximumDate(QDate.currentDate()); self.bday_edit.setEnabled(False)
        self.bday_check.toggled.connect(self.bday_edit.setEnabled); v.addWidget(self.bday_edit)
        existing = self.owner._memory_by_key("name")
        if existing: self.name_edit.setText(existing["memory_value"])
        v.addStretch()
        return w

    def _page_microphone(self):
        w, v = self._page("Let's check your microphone.",
                          "Choose the microphone Intoy should listen with, then press Test and say something. "
                          "On a Mac, allow microphone access if macOS asks.")
        self.mic_combo = QComboBox(); self.mic_combo.addItem("System Default", "default"); v.addWidget(self.mic_combo)
        try:
            import sounddevice as sd
            for i, info in enumerate(sd.query_devices()):
                if info.get("max_input_channels", 0) > 0:
                    self.mic_combo.addItem(f"{info.get('name', 'Microphone')}", str(i))
        except Exception as ex:
            self.owner._write_debug("Welcome microphone list", ex)
        saved = self.owner._setting("microphone_device", "default")
        idx = self.mic_combo.findData(str(saved)); self.mic_combo.setCurrentIndex(idx if idx >= 0 else 0)
        row = QHBoxLayout(); self.mic_test_btn = QPushButton("Test microphone"); self.mic_test_btn.setObjectName("secondary")
        self.mic_test_btn.clicked.connect(self._test_mic); row.addWidget(self.mic_test_btn)
        self.mic_bar = QProgressBar(); self.mic_bar.setRange(0, 100); self.mic_bar.setValue(0); row.addWidget(self.mic_bar, 1); v.addLayout(row)
        self.mic_result = QLabel(""); self.mic_result.setObjectName("muted"); self.mic_result.setWordWrap(True); v.addWidget(self.mic_result)
        v.addStretch()
        return w

    def _page_ai(self):
        model = self.owner._runtime_intoy_model
        w, v = self._page("Intoy's AI brain",
                          "Tasks, meetings and reminders work right away. To answer general questions and understand "
                          "unusual wording, Intoy uses a free AI that runs on this computer (Ollama).")
        self.ai_state = QLabel("Checking…"); self.ai_state.setWordWrap(True); v.addWidget(self.ai_state)
        self.ai_check = QCheckBox("Set up Intoy's AI now (recommended)"); v.addWidget(self.ai_check)
        self.ai_note = QLabel(""); self.ai_note.setObjectName("muted"); self.ai_note.setWordWrap(True); v.addWidget(self.ai_note)
        v.addStretch()
        QTimer.singleShot(50, lambda: self._refresh_ai(model))
        return w

    def _page_done(self):
        w, v = self._page("You're all set!")
        self.done_text = QLabel(""); self.done_text.setWordWrap(True); self.done_text.setTextFormat(Qt.RichText); v.addWidget(self.done_text)
        v.addStretch()
        return w

    # ---------------------------------------------------------------- behaviour
    def _refresh_ai(self, model):
        st = kat_ollama.status(model)
        self.result_data["ai_status"] = st
        if st == "ready":
            self.ai_state.setText(f"✓ Ready with {model}."); self.ai_check.setChecked(False); self.ai_check.setVisible(False); self.ai_note.setText("")
            return
        installed = st != "not_installed"
        size = kat_ollama.MODEL_SIZES_GB.get(model, 5) + (0 if installed else kat_ollama.INSTALLER_SIZE_GB.get(kat_ollama.system_name(), 1))
        need = kat_ollama.space_needed_gb(model, not installed)
        free = kat_ollama.free_disk_gb()
        self.ai_state.setText({"not_installed": "Not installed yet.", "model_missing": f"Ollama is here, but the {model} model isn't downloaded yet.",
                               "stopped": "Ollama is installed but not running."}.get(st, st))
        self.ai_check.setChecked(free >= need)
        self.ai_note.setText(f"One-time download of about {size:g} GB from Ollama's official site. Needs about {need:g} GB free; "
                             f"you have {free:.0f} GB. It downloads in the background while you use Kat.")

    def _test_mic(self):
        self.mic_bar.setValue(0); self.mic_result.setText("Listening… say something.")
        self.mic_test_btn.setEnabled(False); QTimer.singleShot(50, self._do_mic_test)

    def _do_mic_test(self):
        data = self.mic_combo.currentData()
        old = self.owner._runtime_microphone_device
        self.owner._runtime_microphone_device = "default" if data in (None, "default") else str(data)
        try:
            import numpy as np
            import sounddevice as sd
            idx, rate = self.owner._get_input_device(); sr = int(rate or 16000)
            audio = sd.rec(int(1.5 * sr), samplerate=sr, channels=1, dtype="float32", device=idx, blocking=True)
            level = max(1, min(100, int(float(np.sqrt(np.mean(audio ** 2))) * 650))) if audio.size else 0
            self.mic_bar.setValue(level)
            self.mic_result.setText("✓ I can hear you." if level >= 4 else "I picked up very little sound. Try speaking louder or choose another microphone.")
            self.result_data["mic_ok"] = level >= 4
        except Exception as ex:
            self.owner._write_debug("Welcome microphone test", ex)
            self.mic_result.setText("I couldn't read from that microphone. Check the device and the microphone permission. You can change it later in Settings.")
            self.result_data["mic_ok"] = False
        finally:
            self.owner._runtime_microphone_device = old
            self.mic_test_btn.setEnabled(True)

    def _update_nav(self):
        i = self.stack.currentIndex(); name = self.PAGES[i]
        self.step_label.setText(f"STEP {i + 1} OF {len(self.PAGES)}")
        self.back_btn.setVisible(0 < i < len(self.PAGES) - 1)
        self.skip_btn.setVisible(i < len(self.PAGES) - 1)
        self.next_btn.setText({"welcome": "Get started", "done": "Start using Kat"}.get(name, "Next"))
        self.next_btn.setEnabled(not (name == "about" and not self.name_edit.text().strip()))

    def _go(self, i):
        i = max(0, min(i, len(self.PAGES) - 1))
        self.stack.setCurrentIndex(i)
        if self.PAGES[i] == "done": self._fill_done()
        if self.PAGES[i] == "about": QTimer.singleShot(0, self.name_edit.setFocus)
        self._update_nav()

    def _fill_done(self):
        name = first_name(self.name_edit.text())
        ai = ("Intoy's AI will download in the background — you'll see the progress in Settings → AI &amp; Model."
              if self.ai_check.isChecked() else
              "Intoy's AI is ready." if self.result_data.get("ai_status") == "ready" else
              "You can set up Intoy's AI any time in Settings → AI &amp; Model.")
        self.done_text.setText(
            f"<p>Nice to meet you, <b>{name}</b>!</p>"
            "<p>Try saying or typing:</p><ul>"
            "<li><i>Create task prepare the weekly report tomorrow</i></li>"
            "<li><i>Schedule a meeting with the team at 3 pm today</i></li>"
            "<li><i>Remind me to call the bank at 10 am</i></li>"
            "<li><i>What do I have today?</i></li></ul>"
            f"<p>{ai}</p>")

    def _next(self):
        if self.PAGES[self.stack.currentIndex()] == "done":
            self._finish(); return
        self._go(self.stack.currentIndex() + 1)

    def _skip_all(self):
        self.result_data["skipped"] = True
        self.owner._set_setting("welcome_done", "1"); self.owner.db.commit()
        self.reject()

    def _finish(self):
        name = self.name_edit.text().strip()
        o = self.owner
        if name:
            o._save_memory_fact("name", name, "Personal", "First-run welcome")
        if self.bday_check.isChecked():
            o._save_memory_fact("birthday", birthday_text(self.bday_edit.date()), "Personal", "First-run welcome")
        mic = self.mic_combo.currentData() or "default"
        o._set_setting("microphone_device", mic)
        o._set_setting("welcome_done", "1")
        o.db.commit()
        o._reload_runtime_settings()
        self.result_data.update({"name": name, "setup_ai": self.ai_check.isChecked()})
        self.accept()
