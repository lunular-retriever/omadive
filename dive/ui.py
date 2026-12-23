"""Native Qt Wayland assistant window and local control socket."""

from copy import deepcopy
import os
import queue
import re
import sys
import threading
import time
import tomllib
from pathlib import Path

from PySide6.QtCore import QTimer, Qt, QRect
from PySide6.QtGui import QIcon, QTextCursor
from PySide6.QtNetwork import QLocalServer
from PySide6.QtWidgets import (
    QApplication,
    QWidget,
    QLabel,
    QLineEdit,
    QPushButton,
    QComboBox,
    QPlainTextEdit,
    QCheckBox,
    QHBoxLayout,
    QVBoxLayout,
    QSystemTrayIcon,
    QMenu,
    QStyle,
    QDialog,
    QFormLayout,
    QSpinBox,
)
from dive.highlight import Highlight
from dive import desktop
from dive.planner import respond, SYSTEM
from dive.memory import management_request
from dive.observation import ObservationManager, capture_toplevel, window_key
from dive.task import TaskState, history_window
from dive.guidance import GuidedSession, requested, sample, fingerprint
from dive.reasoning import StrataBrain, ensure_strata
from dive.voice import Voice
from dive.settings import load_settings, save_settings
from dive.conversation import guided_followup, session_command, spoken_sentences
from dive.session import Interaction, command as steering_command, correction, delegation, question

CONFIG = (
    Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config"))
    / "omarchy-dive/settings.json"
)
SOCKET = str(
    Path(os.environ.get("XDG_RUNTIME_DIR", "/tmp")) / "omarchy-dive/control.sock"
)


def global_hold_marker():
    runtime = os.environ.get("XDG_RUNTIME_DIR")
    signature = os.environ.get("HYPRLAND_INSTANCE_SIGNATURE")
    if runtime and signature:
        chord = re.sub(r"[^a-zA-Z0-9]", "_", "SUPER + CTRL + ALT + V")
        return Path(runtime) / "hypr" / signature / ("omarchy-held-" + chord)
    return None


class Assistant(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("omadive")
        self.setWindowFlags(Qt.WindowType.Tool | Qt.WindowType.WindowStaysOnTopHint)
        self.resize(600, 480)
        self.setObjectName("assistant")
        self.settings = {
            "language": "en",
            "microphone": None,
            "output": None,
            "speak": False,
            "highlight_seconds": 6,
            "auto_submit": True,
            "conversation_timeout": 180,
            "conversation_speak": True,
            "endpoint_ms": 800,
            "assistant_pointer": True,
        }
        self.settings = load_settings(CONFIG, self.settings)
        self.voice = Voice(
            self.settings["language"],
            self.settings["microphone"],
            self.settings["output"],
        )
        # Workers hand plain Python data to this queue. Qt widgets and Qt
        # signal wrappers are touched only by the GUI thread.
        self.ui_events = queue.Queue()
        self.ready_events = []
        self.capture_hidden = False
        self.pending_confirmation = None
        self.cancelled = threading.Event()
        self.busy = False
        self.recording = False
        self.hold_marker = None
        self.record_started = 0.0
        self.pending_transcription = False
        self.pending_audio = []
        self.conversation = False
        self.conversation_muted = False
        self.conversation_capture = False
        self.conversation_speaking = False
        self.conversation_utterance = False
        self.conversation_reasoning = False
        self.voice_preparation = None
        self.conversation_last = 0.0
        self.conversation_resume = 0.0
        self.speech_disabled = threading.Event()
        self.conversation_timer = QTimer(self)
        self.conversation_timer.timeout.connect(self.poll_conversation)
        self.conversation_timer.start(32)
        self.record_limit = QTimer(self)
        self.record_limit.setSingleShot(True)
        self.record_limit.timeout.connect(lambda: self.end_ptt("watchdog"))
        self.brain = None
        self.history = [{"role": "system", "content": SYSTEM}]
        self.desktop_context = ObservationManager()
        self.task = TaskState()
        self.interaction = Interaction()
        self.guide_sampling = False
        self.guide_timer = QTimer(self)
        self.guide_timer.timeout.connect(self.observe_guidance)
        self.confirm_dialog = None
        self.pointer = Highlight()
        self.marker_revision = -1
        QApplication.instance().aboutToQuit.connect(self.pointer.close)
        self.status = QLabel("Ready · Local")
        self.mode = QComboBox()
        self.mode.addItems(["Guidance", "Action"])
        self.stop_button = QPushButton("■  Stop")
        self.stop_button.clicked.connect(self.cancel)
        self.settings_button = QPushButton("⚙")
        self.settings_button.setToolTip("Settings")
        self.settings_button.clicked.connect(self.edit_settings)
        self.hide_button = QPushButton("×")
        self.hide_button.setToolTip("Hide")
        self.hide_button.clicked.connect(self.hide_assistant)
        top = QHBoxLayout()
        title = QLabel("◈  omadive")
        title.setObjectName("brand")
        top.addWidget(title)
        top.addStretch()
        top.addWidget(self.mode)
        top.addWidget(self.settings_button)
        top.addWidget(self.hide_button)
        self.output = QPlainTextEdit()
        self.output.setReadOnly(True)
        self.output.setPlaceholderText("Ask about your desktop, or request a task.")
        self.input = QLineEdit()
        self.input.setPlaceholderText("Ask anything…")
        self.input.returnPressed.connect(self.submit)
        send = QPushButton("↑")
        send.setObjectName("primary")
        send.setToolTip("Send")
        send.clicked.connect(self.submit)
        self.ptt = QPushButton("◉  Hold")
        self.ptt.setToolTip("Hold to talk")
        self.ptt.pressed.connect(lambda: self.start_ptt(on_screen=True))
        self.ptt.released.connect(self.end_ptt)
        row = QHBoxLayout()
        row.addWidget(self.input, 1)
        row.addWidget(send)
        row.addWidget(self.ptt)
        self.speak = QCheckBox("Speak replies")
        self.speak.setChecked(self.settings["speak"])
        self.speak.toggled.connect(self.save_settings)
        self.speak.toggled.connect(self.speech_setting_changed)
        bottom = QHBoxLayout()
        self.conversation_button = QPushButton("Conversation")
        self.conversation_button.clicked.connect(self.toggle_conversation)
        self.mute_button = QPushButton("Mute mic")
        self.mute_button.clicked.connect(self.toggle_mute)
        self.mute_button.setEnabled(False)
        voice_controls = QHBoxLayout()
        voice_controls.addWidget(self.conversation_button)
        voice_controls.addWidget(self.mute_button)
        voice_controls.addStretch()
        bottom.addWidget(self.status, 1)
        bottom.addWidget(self.speak)
        bottom.addWidget(self.stop_button)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 16, 18, 14)
        layout.setSpacing(12)
        layout.addLayout(top)
        layout.addWidget(self.output, 1)
        layout.addLayout(row)
        layout.addLayout(bottom)
        layout.addLayout(voice_controls)
        self.guide_controls = QWidget()
        controls = QHBoxLayout(self.guide_controls)
        controls.setContentsMargins(0, 0, 0, 0)
        for label, command in (("Repeat", "repeat"), ("Pause", "pause"), ("Resume", "resume"), ("My control", "takeover"), ("End", "end")):
            button = QPushButton(label)
            button.clicked.connect(lambda checked=False, cmd=command: self.guidance_control(cmd))
            controls.addWidget(button)
        layout.addWidget(self.guide_controls)
        self.guide_controls.hide()
        self.mode.currentIndexChanged.connect(self.mode_changed)
        self.event_pump = QTimer(self)
        self.event_pump.timeout.connect(self.process_ui_events)
        self.event_pump.start(10)
        self.compact = QWidget(
            None,
            Qt.WindowType.Tool
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowDoesNotAcceptFocus
            | Qt.WindowType.WindowStaysOnTopHint,
        )
        self.compact.setWindowTitle("omadive Compact")
        self.compact.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen, QApplication.platformName() == "wayland")
        self.presentation_retry = 0.0
        self.bar_monitor = ""
        self.bar_revision = -1
        self.compact.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.compact.setObjectName("compact")
        self.compact.setFixedWidth(560)
        self.compact.setFixedHeight(90)
        compact_layout = QHBoxLayout(self.compact)
        compact_layout.setContentsMargins(14, 8, 10, 8)
        self.wave = QLabel("▂▃▅▃▂")
        self.wave.setObjectName("wave")
        self.compact_status = QLabel("Ready")
        self.compact_status.setWordWrap(False)
        self.compact_status.setObjectName("compactStatus")
        expand = QPushButton("↗")
        expand.setToolTip("Expand assistant")
        expand.clicked.connect(self.expand)
        stop = QPushButton("■")
        stop.setToolTip("Cancel")
        stop.clicked.connect(self.cancel)
        compact_layout.addWidget(self.wave)
        detail = QVBoxLayout()
        detail.setSpacing(2)
        self.compact_query = QLabel("")
        self.compact_query.setObjectName("compactQuery")
        self.compact_query.setWordWrap(False)
        self.compact_response = QLabel("")
        self.compact_response.setObjectName("compactResponse")
        self.compact_response.setWordWrap(True)
        self.compact_response.setTextFormat(Qt.TextFormat.PlainText)
        self.compact_response.setFixedWidth(320)
        self.compact_response.setFixedHeight(25)
        self.compact_response.hide()
        detail.addWidget(self.compact_status)
        detail.addWidget(self.compact_query)
        detail.addWidget(self.compact_response)
        compact_layout.addLayout(detail, 1)
        self.preview_text = ""
        self.preview_generation = None
        self.preview_timer = QTimer(self)
        self.preview_timer.setSingleShot(True)
        self.preview_timer.timeout.connect(self.flush_preview)
        self.compact_timeout = QTimer(self)
        self.compact_timeout.setSingleShot(True)
        self.compact_timeout.timeout.connect(lambda: self.compact.hide() if not self.conversation and not self.interaction.paused else None)
        self.compact_mute = QPushButton("Mic")
        self.compact_mute.setToolTip("Mute / unmute conversation microphone")
        self.compact_mute.clicked.connect(self.toggle_mute)
        self.compact_mute.hide()
        compact_layout.addWidget(self.compact_mute)
        self.compact_repeat = QPushButton("↻")
        self.compact_repeat.setToolTip("Repeat guided instruction")
        self.compact_repeat.clicked.connect(lambda: self.guidance_control("repeat"))
        self.compact_pause = QPushButton("Ⅱ")
        self.compact_pause.setToolTip("Pause or resume the current task")
        self.compact_pause.clicked.connect(lambda: self.guidance_control("resume" if self.interaction.paused or (self.task.guidance and self.task.guidance.status == "Paused") else "pause"))
        self.compact_takeover = QPushButton("My control")
        self.compact_takeover.clicked.connect(self.takeover)
        for button in (self.compact_repeat, self.compact_pause, self.compact_takeover):
            button.hide()
            compact_layout.addWidget(button)
        compact_layout.addWidget(expand)
        compact_layout.addWidget(stop)
        self.activity = QTimer(self)
        self.activity.timeout.connect(self.update_wave)
        self.activity.start(100)
        self.voice_idle_timer = QTimer(self)
        self.voice_idle_timer.timeout.connect(self.release_idle_voice)
        self.voice_idle_timer.start(30000)
        self.voice_request = False
        self.theme_timer = QTimer(self)
        self.theme_timer.timeout.connect(self.apply_theme)
        self.theme_timer.start(2500)
        self.apply_theme()
        self.server = QLocalServer(self)
        self.server.setSocketOptions(QLocalServer.SocketOption.UserAccessOption)
        if not self.server.listen(SOCKET):
            raise RuntimeError("Assistant control socket already in use")
        self.server.newConnection.connect(self.command)
        self.tray_idle_icon = self.style().standardIcon(QStyle.StandardPixmap.SP_ComputerIcon)
        self.tray_mic_icon = QIcon.fromTheme(
            "audio-input-microphone", self.style().standardIcon(QStyle.StandardPixmap.SP_MediaVolume)
        )
        self.tray = QSystemTrayIcon(self.tray_idle_icon, self)
        self.tray.setToolTip("omadive · microphone off")
        menu = QMenu()
        menu.addAction("Show / hide", self.toggle)
        menu.addAction("Start / end conversation", self.toggle_conversation)
        menu.addAction("Pause / my control", lambda: self.guidance_control("pause"))
        menu.addAction("Resume task", lambda: self.guidance_control("resume"))
        menu.addAction("Switch to guidance", self.takeover)
        menu.addAction("Stop", self.cancel)
        menu.addAction("Quit", QApplication.quit)
        self.tray.setContextMenu(menu)
        self.tray.activated.connect(
            lambda reason: (
                self.toggle()
                if reason == QSystemTrayIcon.ActivationReason.Trigger
                else None
            )
        )
        if QSystemTrayIcon.isSystemTrayAvailable():
            self.tray.show()

    def apply_theme(self):
        try:
            path = Path.home() / ".local/state/omarchy/current/theme/colors.toml"
            colors = tomllib.loads(path.read_text())
            bg, fg, accent, alt = [
                colors[k]
                for k in ("background", "foreground", "accent", "lighter_background")
            ]
            self.accent = accent
            self.bubble_background, self.bubble_foreground = bg, fg
            style = f"""
                QWidget {{ background: {bg}; color: {fg}; font-size: 13px; font-family: sans-serif; }}
                QWidget#assistant, QWidget#compact {{ background: {bg}; border-radius: 16px; }}
                QLabel#brand {{ font-size: 21px; font-weight: 700; color: {accent}; }}
                QLabel#wave {{ color: {accent}; font-size: 24px; font-weight: 700; min-width: 62px; }}
                QLabel#compactStatus {{ font-size: 13px; font-weight: 600; color: {accent}; }}
                QLabel#compactQuery {{ font-size: 12px; }}
                QLabel#compactResponse {{ font-size: 15px; padding-top: 5px; }}
                QPlainTextEdit {{ background: {alt}; border: 0; border-radius: 12px; padding: 14px; font-size: 14px; selection-background-color: {accent}; }}
                QLineEdit {{ background: {alt}; border: 0; border-radius: 10px; padding: 10px; font-size: 14px; }}
                QComboBox {{ background: {alt}; border: 0; border-radius: 9px; padding: 6px 12px; }}
                QPushButton {{ background: {alt}; border: 0; border-radius: 9px; padding: 8px 11px; font-weight: 600; }}
                QPushButton:hover {{ border: 1px solid {accent}; padding: 7px 10px; }}
                QPushButton#primary {{ background: {accent}; color: {bg}; font-size: 18px; padding: 6px 12px; }}
                QCheckBox {{ spacing: 6px; }}
                QScrollBar:vertical {{ background: transparent; width: 7px; margin: 4px 0; }}
                QScrollBar::handle:vertical {{ background: {accent}; border-radius: 3px; min-height: 20px; }}
                QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical {{ height: 0px; }}
                QScrollBar::add-page:vertical,QScrollBar::sub-page:vertical {{ background: transparent; }}
            """
            self.setStyleSheet(style)
            self.compact.setStyleSheet(style)
        except (OSError, KeyError, ValueError):
            pass

    def post_ui(self, name, *args, generation=None):
        self.ui_events.put((name, args, generation))

    def process_ui_events(self):
        # Never connect a Qt signal to a worker-owned Python bound method.
        # PySide attaches connection bookkeeping to its receiver, which may
        # otherwise be freed by the worker while Qt destroys the sender.
        now = time.monotonic()
        pending = self.ready_events
        self.ready_events = []
        for deadline, event in pending:
            if deadline <= now:
                event.set()
            else:
                self.ready_events.append((deadline, event))
        if self.conversation_capture and self.conversation_reasoning:
            self.poll_conversation()
        handlers = {
            "text": self.append_text,
            "status": self.set_status,
            "done": self.finish,
            "capture": self.hide_for_capture,
            "capture_done": self.capture_done,
            "restore": self.restore,
            "confirm": self.ask_confirmation,
            "point": self.show_point,
            "action_point": self.show_action_point,
            "annotations": self.show_related_points,
            "transcript": self.recognized,
            "guide_sample": self.guidance_sample,
            "speech_ready": self.speech_ready,
        }
        for _ in range(100):
            try:
                name, args, generation = self.ui_events.get_nowait()
            except queue.Empty:
                return
            if generation is not None and generation is not self.cancelled:
                # Settle handshakes even when the owning turn is obsolete.
                if name in {"capture", "speech_ready"}:
                    args[-1].set()
                elif name == "confirm":
                    args[0]["event"].set()
                continue
            if self.cancelled.is_set() and name in {"text", "status", "point", "action_point", "annotations", "restore"}:
                continue
            handler = handlers.get(name)
            if handler is not None:
                handler(*args)

    def speech_setting_changed(self, enabled):
        if not enabled:
            self.speech_disabled.set()
            if self.voice.speaker:
                self.voice.speaker.stop()

    def save_settings(self, *_):
        key = "conversation_speak" if self.conversation else "speak"
        self.settings[key] = self.speak.isChecked()
        try:
            save_settings(CONFIG, self.settings)
        except OSError as exc:
            self.set_status(f"Could not save settings: {type(exc).__name__}")

    def edit_settings(self):
        if self.busy or self.recording or self.conversation:
            return
        dialog = QDialog(self)
        dialog.setWindowTitle("omadive settings")
        form = QFormLayout(dialog)
        language = QComboBox()
        language.addItems(["en", "de"])
        language.setCurrentText(self.settings["language"])
        mic = QLineEdit(str(self.settings["microphone"] or ""))
        output = QLineEdit(str(self.settings["output"] or ""))
        assistant_pointer = QCheckBox("Show assistant pointer")
        assistant_pointer.setChecked(self.settings.get("assistant_pointer", True))
        form.addRow("Visual feedback", assistant_pointer)
        form.addRow("Speech language", language)
        form.addRow("Microphone (name or ID)", mic)
        form.addRow("Output device (name or ID)", output)
        auto_submit = QCheckBox("Send when released")
        auto_submit.setChecked(self.settings["auto_submit"])
        timeout = QSpinBox()
        timeout.setRange(1, 30)
        timeout.setValue(self.settings["highlight_seconds"])
        timeout.setSuffix(" s")
        form.addRow("Voice", auto_submit)
        form.addRow("Highlight duration", timeout)
        idle = QSpinBox()
        idle.setRange(15, 1800)
        idle.setValue(self.settings["conversation_timeout"])
        idle.setSuffix(" s")
        form.addRow("Conversation idle timeout", idle)
        endpoint = QSpinBox()
        endpoint.setRange(400, 1800)
        endpoint.setSingleStep(100)
        endpoint.setValue(self.settings["endpoint_ms"])
        endpoint.setSuffix(" ms")
        endpoint.setToolTip("Base silence duration; short utterances can end sooner and pauses in longer speech extend it.")
        form.addRow("End-of-speech silence", endpoint)
        save = QPushButton("Save")
        save.clicked.connect(dialog.accept)
        form.addRow(save)
        if dialog.exec():

            def value(field):
                text = field.text().strip()
                return int(text) if text.isdigit() else text or None

            self.settings.update(
                language=language.currentText(),
                microphone=value(mic),
                output=value(output),
                auto_submit=auto_submit.isChecked(),
                highlight_seconds=timeout.value(),
                conversation_timeout=idle.value(),
                endpoint_ms=endpoint.value(),
                assistant_pointer=assistant_pointer.isChecked(),
            )
            self.voice.stop()
            self.voice = Voice(
                self.settings["language"],
                self.settings["microphone"],
                self.settings["output"],
            )
            self.save_settings()

    def command(self):
        connection = self.server.nextPendingConnection()

        def handle():
            command = bytes(connection.readAll()).decode().strip()
            if command == "toggle":
                self.toggle()
            elif command == "cancel":
                self.cancel()
            elif command == "expand":
                self.expand()
            elif command in {"pause", "resume", "repeat"}:
                self.guidance_control(command)
            elif command == "takeover":
                self.takeover()
            elif command == "ptt-start":
                self.start_ptt(hold_marker=global_hold_marker())
            elif command == "ptt-stop":
                self.end_ptt("global release")
            elif command == "conversation-toggle":
                self.toggle_conversation()
            elif command == "conversation-mute":
                self.toggle_mute()
            elif command == "show":
                if not self.isVisible():
                    self.toggle()
            connection.disconnectFromServer()

        connection.readyRead.connect(handle)
        if connection.bytesAvailable():
            handle()

    def hide_assistant(self):
        if self.conversation:
            self.show_compact(self.status.text())
        elif self.task.guidance or self.busy:
            self.guidance_control("pause")
        else:
            self.hide()

    def toggle(self):
        if (self.task.guidance or self.conversation or self.busy or self.interaction.paused) and self.compact.isVisible():
            self.expand()
            return
        if self.compact.isVisible():
            self.compact.hide()
            self.pointer.clear()
            return
        if self.isVisible():
            self.hide_assistant()
        else:
            self.desktop_context.remember()
            self.restore()
            self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, False)
            self.input.setFocus()
            self.activateWindow()

    def restore(self):
        self.compact.hide()
        self.show()
        self.raise_()

    def hide_for_capture(self, event):
        if self.cancelled.is_set():
            event.set()
            return
        if not (self.isVisible() or self.compact.isVisible() or self.pointer.key or self.pointer.bar):
            event.set()
            return
        self.capture_hidden = True
        self.capture_compact_visible = self.compact.isVisible()
        self.pointer.clear()
        self.hide()
        self.compact.hide()
        self.sync_bar()
        self.ready_events.append((time.monotonic() + 0.15, event))

    def capture_done(self, generation):
        if generation is self.cancelled and self.capture_hidden:
            self.capture_hidden = False
            if (self.conversation_capture or getattr(self, "capture_compact_visible", False)) and not self.isVisible():
                self.compact.show()
            self.sync_bar()

    def capture_screen(self, window_address=None, monitor_name=None, *, sampling=False,
                       generation=None, force=False, report=None):
        generation = generation or self.cancelled
        with desktop.cancellable(generation):
            session = self.task.guidance
            scope = self.interaction.delegated
            snapshot = self.desktop_context.snapshot()
            active = snapshot.get("active_window")
            if session:
                if not session.relevant(active) or (scope and not scope.permits(active)):
                    raise RuntimeError("Guided application is not focused")
                window_address, monitor_name = active["address"], None
            window = next((w for w in snapshot.get("windows", []) if w["address"] == window_address), None) if window_address else active
            if window_address and window is None:
                raise RuntimeError("Observed window disappeared")
            focused = window is not None and (session or not window_address)
            if monitor_name is not None:
                window = None
                focused = False
            if window and window.get("address") == (active or {}).get("address"):
                if window_key(desktop.hypr("activewindow")) != window_key(active):
                    self.desktop_context.invalidate()
                    raise RuntimeError("Active window changed before capture")
            key = ("monitor", monitor_name) if not window else ("window", window["address"])

            def read():
                ready = threading.Event()
                self.post_ui("capture", ready, generation=generation)
                try:
                    deadline = time.monotonic() + 2
                    while not ready.wait(.025):
                        if generation.is_set() or time.monotonic() >= deadline:
                            raise RuntimeError("Capture cancelled")
                    desktop.check_cancelled()
                    if window:
                        shot = desktop.capture_window(window["address"])
                        if focused and window_key(desktop.hypr("activewindow")) != window_key(window):
                            raise RuntimeError("Focused window changed during capture")
                        return shot
                    shot = desktop.capture(monitor_name=None if monitor_name == "current" else monitor_name)
                    if monitor_name is not None:
                        return desktop.Capture(shot.image, shot.origin, shot.logical_size)
                    return shot
                finally:
                    self.post_ui("capture_done", generation, generation=generation)

            shot, reused = self.desktop_context.frame(generation, key, window, read, force=force)
            if report is not None:
                report(reused)
            if session and not sampling:
                self.guide_observation = fingerprint(shot, clean=True)
            return shot

    def native_guide_sample(self, session, generation):
        with desktop.cancellable(generation):
            active = desktop.hypr("activewindow")
            if not session.relevant(active):
                return None
            shot = capture_toplevel(active)
            if window_key(desktop.hypr("activewindow")) != window_key(active):
                return None
            return fingerprint(shot, clean=True)

    def show_point(self, point, label):
        if not self.cancelled.is_set():
            active = None
            if self.task.guidance:
                try:
                    active = desktop.hypr("activewindow")
                    if not self.task.guidance.relevant(active):
                        return
                except Exception:
                    return
                self.task.guidance.target = point
                self.task.guidance.last_highlighted_control = (point.label or label)[:200]
                self.task.guidance.last_target_window = active.get("address", "")
            elif self.mode.currentIndex() == 0 and not self.interaction.autonomous:
                # Store only a marker inside the active window. A targeted
                # marker in a different visible window needs a new guide.
                try:
                    active = desktop.hypr("activewindow")
                    x, y = active["at"]
                    w, h = active["size"]
                    if x <= point.x < x+w and y <= point.y < y+h:
                        candidate = GuidedSession.from_activation(self.task.root_objective, active, desktop.windows())
                        candidate.last_highlighted_control = (point.label or label)[:200]
                        candidate.last_target_window = active["address"]
                        candidate.target = point
                        candidate.instruction = "Use the highlighted control."
                        self.interaction.last_highlight = candidate
                except (KeyError, OSError, RuntimeError, ValueError, desktop.subprocess.SubprocessError):
                    pass
            update = self.task.guidance_update or {}
            instruction = (update.get("instruction") or self.task.guidance.instruction) if self.task.guidance else ""
            proposed = self.interaction.autonomous or self.interaction.delegated
            if proposed:
                instruction = "Review the proposed target."
            marks = None
            if point.bounds and point.source == "AT-SPI":
                left, top, width, height = point.bounds
                if 0 < width <= 400 and 0 < height <= 180:
                    marks = [{"kind": "rectangle", "x": left, "y": top, "w": width, "h": height}]
            avoid = (*active["at"], *active["size"]) if active and active.get("at") and active.get("size") else None
            try:
                self.pointer.show(
                    point.x, point.y,
                    75 if self.task.guidance else self.settings["highlight_seconds"],
                    getattr(self, "accent", "#7dd3fc"),
                    instruction=instruction,
                    background=getattr(self, "bubble_background", "#20242c"),
                    foreground=getattr(self, "bubble_foreground", "#f2f4f8"),
                    header="DIVE · PROPOSED" if proposed else "DIVE · YOUR TURN",
                    annotations=marks, avoid=avoid,
                )
                self.marker_revision = self.desktop_context.revision
            except (OSError, RuntimeError, ValueError, desktop.subprocess.SubprocessError):
                if instruction:
                    self.compact_response.setText(instruction)
                    self.compact_response.show()
                return
            if self.task.guidance:
                self.task.guidance.bubble_bounds = self.pointer.bounds
                self.elide_preview(self.compact_response, instruction)

    def show_related_points(self, points):
        if self.cancelled.is_set() or self.capture_hidden:
            return
        self.interaction.last_highlight = None
        first = points[0][0]
        markers = [{"kind": "number", "x": p.x, "y": p.y, "label": str(index)}
                   for index, (p, _) in enumerate(points, 1)]
        labels = "\n".join(f"{index}. {label[:80]}" for index, (_, label) in enumerate(points, 1))
        try:
            self.pointer.show(first.x, first.y, 20, getattr(self, "accent", "#7dd3fc"),
                              instruction=labels, background=getattr(self, "bubble_background", "#20242c"),
                              foreground=getattr(self, "bubble_foreground", "#f2f4f8"),
                              header="DIVE · TARGETS", annotations=markers)
            self.marker_revision = self.desktop_context.revision
        except (OSError, RuntimeError, ValueError, desktop.subprocess.SubprocessError):
            pass

    def show_action_point(self, point, phase):
        if self.capture_hidden or self.interaction.paused or self.cancelled.is_set():
            return
        if not self.settings.get("assistant_pointer", True):
            return
        try:
            self.pointer.show(point.x, point.y, 2, getattr(self, "accent", "#7dd3fc"),
                              background=getattr(self, "bubble_background", "#20242c"),
                              header="DIVE", annotations=[{"kind": "pointer", "x": point.x, "y": point.y}] +
                              ([{"kind": "ring", "x": point.x, "y": point.y}] if phase == "delivered" else []))
            self.marker_revision = self.desktop_context.revision
            self.set_status("Verifying change" if phase == "delivered" else "Preparing action")
        except (OSError, RuntimeError, ValueError, desktop.subprocess.SubprocessError):
            pass

    def confirm(self, name, args, *, generation=None):
        generation = generation or self.cancelled
        if generation is not self.cancelled or generation.is_set():
            return False
        event = threading.Event()
        request = {"name": name, "args": args, "event": event, "allowed": False,
                   "cancelled": generation}
        if name in ("write_text", "shortcut", "click_target", "drag_targets"):
            window = desktop.hypr("activewindow")
            if not window.get("address") or window.get("class") == "omarchy-dive":
                return False
            request["window_address"] = window["address"]
            request["args"] = dict(args, window=window.get("title", ""))
        self.post_ui("confirm", request, generation=request["cancelled"])
        while not event.wait(0.1):
            if generation.is_set():
                return False
        return request["allowed"] and generation is self.cancelled and not generation.is_set()

    def ask_confirmation(self, request):
        if request["cancelled"].is_set():
            request["event"].set()
            return
        if self.conversation_capture:
            self.set_status("Acting · awaiting authorization")
        else:
            self.compact.hide()
            self.status.setText("Acting · awaiting authorization")
        box = QDialog(self)
        box.setWindowTitle("Review desktop action")
        box.setFixedWidth(360)
        layout = QVBoxLayout(box)
        layout.setContentsMargins(18,18,18,16)
        layout.setSpacing(12)
        title=QLabel("Review desktop action")
        title.setObjectName("brand")
        layout.addWidget(title)
        summary=QLabel(request["name"].replace("_"," ").capitalize()+" requires approval.")
        reasons = {
            'consequential_request': 'The requested operation may have significant consequences.',
            'consequential_target': 'The control or nearby text indicates a consequential operation.',
            'sensitive_application': 'The active application handles sensitive operations.',
            'sensitive_field': 'The focused field may contain credentials or sensitive data.',
            'confirmation_control': 'This control may authorize an operation.',
            'potential_consequence': 'The observed control may have significant consequences.',
            'unsaved_work': 'Closing this window may discard unsaved work.',
            'unrecognized_shortcut': 'This shortcut may submit or change sensitive application state.',
            'sensitive_or_multiline_text': 'This text may contain sensitive data or executable input.',
            'unclassified_operation': 'The operation requires review.',
        }
        reason = request['args'].get('approval_reason')
        if reason in reasons:
            summary.setText(reasons[reason])
        summary.setWordWrap(True)
        layout.addWidget(summary)
        details=QPlainTextEdit()
        details.setReadOnly(True)
        details.setPlainText("\n".join(f"{key.replace('_',' ').capitalize()}: {value}" for key,value in request["args"].items() if key != "approval_reason"))
        details.setFixedHeight(110)
        layout.addWidget(details)
        buttons=QHBoxLayout()
        deny=QPushButton("Cancel")
        allow=QPushButton("Allow once")
        deny.setDefault(True)
        deny.clicked.connect(box.reject)
        allow.clicked.connect(box.accept)
        buttons.addStretch()
        buttons.addWidget(deny)
        buttons.addWidget(allow)
        layout.addLayout(buttons)
        self.confirm_dialog = box
        self.pending_confirmation = request
        box.finished.connect(self.finish_confirmation)
        box.setWindowModality(Qt.WindowModality.NonModal)
        box.show()

    def finish_confirmation(self, code):
        box, self.confirm_dialog = self.confirm_dialog, None
        request, self.pending_confirmation = self.pending_confirmation, None
        box.finished.disconnect(self.finish_confirmation)
        box.deleteLater()
        approved = (code == QDialog.DialogCode.Accepted
                    and request["cancelled"] is self.cancelled and not request["cancelled"].is_set())
        self.pointer.clear()
        if approved:
            self.hide()
            self.status.setText("Acting")
            # Refocus the previous desktop window when entering text or keys.
            if request.get("window_address"):
                try:
                    desktop.focus(request["window_address"])
                except Exception:
                    approved = False
        request["allowed"] = approved
        self.ready_events.append((time.monotonic() + 0.1, request["event"]))

    def append_text(self, text):
        if self.voice_request and self.busy:
            self.preview_text += text
            self.elide_preview(self.compact_response, self.preview_text)
            if not self.task.guidance or not self.task.guidance.target:
                self.preview_generation = self.cancelled
                if not self.preview_timer.isActive():
                    self.preview_timer.start(100)
        self.output.moveCursor(QTextCursor.MoveOperation.End)
        self.output.insertPlainText(text)
        self.output.ensureCursorVisible()

    def flush_preview(self):
        if self.preview_generation is self.cancelled and self.busy and not self.capture_hidden:
            self.show_reply(self.preview_text, waiting=bool(self.task.guidance))

    def submit(self):
        text = self.input.text().strip()
        if not text:
            return
        self.input.clear()
        self.voice_request = False
        self.start_request(text)

    def mode_changed(self, index):
        if self.busy:
            self.guidance_control("pause")
        elif self.task.guidance:
            self.guide_timer.stop()
            self.pointer.clear()
            self.task.guidance.status = "Paused"
            self.cancelled.set()
            self.desktop_context.end(self.cancelled)
            self.desktop_context.watch()
            self.interaction.paused = True
        if index == 0:
            self.interaction.autonomous = False
            self.interaction.takeover = self.interaction.paused
        else:
            # Selecting Action is the explicit broad-mode transition. Retain
            # the previous objective/results for Continue, release guide scope.
            self.task.guidance = None
            self.interaction.takeover = False

    def takeover(self):
        self.guidance_control("pause")
        self.interaction.autonomous = False
        self.interaction.takeover = True
        self.mode.blockSignals(True)
        self.mode.setCurrentIndex(0)
        self.mode.blockSignals(False)
        self.show_compact("Your control · continue for guidance")

    def guidance_control(self, command):
        if command == "takeover":
            self.takeover()
        elif command == "end":
            self.cancel(preserve_conversation=True)
        elif command == "pause":
            if not (self.busy or self.task.guidance or self.interaction.paused or self.task.status in {"blocked", "unverified", "running"}):
                self.set_status("No active task")
                return
            self.cancel(preserve_guidance=True, preserve_conversation=True)
            self.interaction.paused = True
            self.show_compact("Paused · your control")
        elif command in {"resume", "repeat"}:
            if self.task.guidance or self.interaction.paused:
                self.start_request("Show me again." if command == "repeat" else "Continue.")

    def observe_guidance(self):
        session = self.task.guidance
        revision = self.desktop_context.revision, self.desktop_context.access_revision
        now = time.monotonic()
        if (not session or session.status not in {"Waiting", "Away"} or self.busy
                or self.recording or self.conversation_speaking or self.guide_sampling
                or (now < session.next_sample and (session.revision == revision or
                                                    (session.candidate and session.revision[0] == revision[0])))):
            return
        self.guide_sampling = True
        generation = self.cancelled
        wake = session.revision != revision
        access_wake = session.revision[1] != revision[1] or bool(session.candidate and session.candidate.controls is not None)
        session.revision = revision

        def work():
            observation = None
            quiet = False
            composited = False
            try:
                with desktop.cancellable(generation), self.desktop_context.use(generation):
                    # Some popups are separate surfaces, outside toplevel captures.
                    # Probe the composed window sooner when the next step opens one.
                    popup_expected = re.search(
                        r"\b(menu|pop[ -]?up|drop[ -]?down|dialog|popover)\b",
                        " ".join((session.last_highlighted_control, session.instruction, session.expected)), re.I)
                    interval = (.6 if session.idle_samples < 5 else 2) if popup_expected else 6
                    if (session.native_baseline and not wake and not session.candidate
                            and now - session.last_composited < interval):
                        try:
                            native = self.native_guide_sample(session, generation)
                            quiet = native is not None and not native.differs(session.native_baseline)
                        except (OSError, RuntimeError, ValueError, desktop.subprocess.SubprocessError):
                            pass
                    if not quiet:
                        observation = sample(session, session.target if access_wake else None,
                                             lambda address: self.capture_screen(address, sampling=True,
                                                                                 generation=generation, force=True),
                                             baseline=session.baseline)
                        composited = observation is not None
            except (OSError, RuntimeError, ValueError, desktop.subprocess.SubprocessError):
                pass
            finally:
                self.post_ui("guide_sample", session, observation, generation, quiet, composited)
        threading.Thread(target=work, daemon=True).start()

    def guidance_sample(self, session, observation, generation, quiet=False, composited=False):
        self.guide_sampling = False
        if self.conversation_capture:
            self.poll_conversation()
        if generation.is_set() or generation is not self.cancelled or session is not self.task.guidance or self.busy or self.recording or self.conversation_speaking or session.status not in {"Waiting", "Away"}:
            return
        now = time.monotonic()
        session.idle_samples += 1
        session.next_sample = now + min(2, .4 + max(0, session.idle_samples - 3) * .2)
        if composited:
            session.last_composited = now
        if quiet:
            return
        if observation is None:
            session.candidate = None
            session.next_sample = now + 2
            if session.status != "Away":
                self.desktop_context.invalidate()
                self.desktop_context.watch()
                self.guide_observation = None
                session.baseline = None
                session.native_baseline = None
                session.target = None
                self.pointer.clear()
                session.status = "Away"
                print("Guidance paused: outside scope", flush=True)
                self.set_status("Guidance paused · return to app")
            return
        if session.status == "Away":
            session.status = "Waiting"
            self.start_request("Reassess the guided application after returning to it.", automatic=True)
            return
        changed = session.observe(observation)
        if session.candidate:
            session.next_sample = now + .18
        if session.candidate:
            self.pointer.clear()
        elif not changed and session.target:
            self.show_point(session.target, session.last_highlighted_control)
        elif not changed and session.instruction:
            self.show_reply(session.instruction, waiting=True)
        if changed:
            session.idle_samples = 0
            print("Guidance meaningful change", flush=True)
            self.pointer.clear()
            self.start_request("Observe the changed interface and verify progress toward the guided objective.", automatic=True)

    def start_request(self, text, automatic=False):
        # Intake runs on the GUI thread. Supersede immediately, then wait for
        # the previous worker (including speech synthesis) to settle asynchronously.
        if not automatic:
            control = steering_command(text)
            if self.conversation and session_command(text) == "end":
                self.stop_conversation("Conversation ended")
                return
            if control == "end":
                self.guidance_control("end")
                return
            if control == "pause":
                self.guidance_control("pause")
                return
            if control == "takeover":
                self.takeover()
                return
            if self.busy or self.recording or self.conversation_speaking or self.pending_transcription:
                self.cancel(preserve_guidance=True, preserve_conversation=True)
                self.interaction.pending = text
                self.interaction.paused = True
                self.set_status("Redirecting")
                if self.busy:
                    return
                self.interaction.pending = None
            if self.conversation:
                self.conversation_last = time.monotonic()
        elif self.busy or self.interaction.paused:
            return
        self.desktop_context.remember()
        session = self.task.guidance
        new_task = re.match(r"^(?:new task|different task)[,: ]+(.+)", text, re.I)
        if new_task and not automatic:
            self.guide_timer.stop()
            self.task.guidance = session = None
            self.interaction.last_highlight = None
            self.interaction.paused = False
            self.interaction.takeover = False
            text = new_task[1].strip()
        resumed = steering_command(text) == "resume"
        if resumed and not (self.interaction.paused or session):
            self.set_status("No paused task")
            return
        if self.interaction.takeover and not session and (resumed or question(text)):
            snapshot = self.desktop_context.snapshot(refresh=True)
            window = snapshot.get("active_window") or snapshot.get("activation_window")
            if window and self.task.root_objective:
                session = GuidedSession.from_activation(self.task.root_objective, window, snapshot.get("windows", []))
                self.task.guidance = session
                self.guide_controls.show()
        # A previous one-off read-only marker can also be explicitly delegated.
        if not session and self.interaction.last_highlight and not automatic:
            candidate = self.interaction.last_highlight
            if delegation(text, candidate) or question(text):
                session = candidate
                self.task.guidance = session
                self.guide_controls.show()
            self.interaction.last_highlight = None
        scope = delegation(text, session) if not automatic else None
        self.interaction.delegated = scope
        self.task.delegation = scope
        self.task.continuation = bool(self.task.objective and (correction(text) or resumed or (self.interaction.paused and question(text))))
        if not session and self.mode.currentIndex() == 0 and requested(text):
            snapshot = self.desktop_context.snapshot(refresh=True)
            window = snapshot.get("active_window") or snapshot.get("activation_window")
            if window:
                session = GuidedSession.from_activation(text, window, snapshot.get("windows", []))
                self.task.guidance = session
                self.guide_controls.show()
                print("Guidance started", flush=True)
        guided = session is not None and scope is None
        if session and not automatic and correction(text) and not question(text) and not scope:
            session.directives = (session.directives + [text])[-8:]
        if scope:
            self.task.guidance_update = None
            if scope.desired is not None:
                session.directives = (session.directives + [scope.objective(text)])[-8:]
            self.guide_timer.stop()
            session.status = "Paused"
            session.target = None
            session.baseline = None
            session.candidate = None
        previous_target = session.target if session else None
        if guided:
            self.guide_timer.start(125)
            self.guide_observation = None
            self.task.guidance_update = None
            session.status = "Observing"
            session.target = None
            self.voice_request = True
        self.busy = True
        self.cancelled.set()
        if not automatic:
            self.desktop_context.watch()
        self.cancelled = threading.Event()
        self.desktop_context.begin(self.cancelled, continuing=automatic and guided)
        self.conversation_reasoning = self.conversation
        self.pointer.clear()
        self.hide()
        self.output.clear()
        if not automatic:
            self.append_text("You  " + text + "\n\n")
        self.preview_text = ""
        self.elide_preview(self.compact_query, session.objective if automatic and guided else "You: " + text)
        self.elide_preview(self.compact_response, "")
        self.compact_response.hide()
        self.compact.setFixedHeight(90)
        action = bool(scope or (self.mode.currentIndex() == 1 and not session and not question(text) and not (self.interaction.takeover and resumed)))
        # A question during an interrupted action preserves its paused objective.
        paused_question = self.interaction.paused and question(text) and not guided
        if not paused_question:
            self.interaction.paused = False
            self.interaction.autonomous = action and not scope
        if action and not scope:
            self.interaction.takeover = False
            if not self.task.continuation and not management_request(text, []):
                # Bind the accepted objective before the inference thread can
                # be superseded. A correction at startup must not inherit an
                # unrelated previous workflow or its authorization.
                self.task.begin(text, True)
        self.show_compact("Acting · delegated step" if scope and not scope.remaining else "Acting" if action else "Guiding" if guided else "Thinking")
        request_history = history_window(self.history + [{"role": "user", "content": text[:12000]}])
        if not automatic:
            self.history = request_history
        speak = self.speak.isChecked()
        self.speech_disabled = threading.Event()
        speech_disabled = self.speech_disabled
        request_started = time.monotonic()
        generation = self.cancelled
        # Read-only side questions must leave the interrupted action's
        # objective, progress and workflow untouched.
        side_question = not guided and not scope and question(text) and self.task.mode == "Action"
        request_task = deepcopy(self.task) if side_question else self.task
        if side_question:
            request_task.continuation = True
        language = self.settings["language"]
        if self.conversation:
            self.voice_request = True

        def post(name, *args):
            self.post_ui(name, *args, generation=generation)

        def work():
            result = ""
            speech_queue = queue.Queue()
            speech_thread = None
            pending = ""
            guided_point = None
            verified_reply = ""
            speech_enqueued_at = None
            try:
                ensure_strata(generation)
                if generation.is_set():
                    return
                self.brain = StrataBrain()
                if speak:

                    def sentences():
                        while not generation.is_set() and not speech_disabled.is_set():
                            sentence = speech_queue.get()
                            if sentence is None or generation.is_set() or speech_disabled.is_set():
                                return
                            yield sentence

                    def say():
                        try:
                            def permitted():
                                return not generation.is_set() and not speech_disabled.is_set()

                            def before_play():
                                ready = threading.Event()
                                post("speech_ready", generation, speech_disabled, ready)
                                while permitted() and not ready.wait(.05):
                                    pass
                                return permitted() and ready.is_set()

                            self.voice.speak(sentences(), permitted=permitted, before_play=before_play)
                            if self.voice.first_audio:
                                print(f"Voice first audio after request: {self.voice.first_audio - request_started:.2f}s", flush=True)
                                player = self.voice.player
                                if speech_enqueued_at and player.ready_at and player.gate_at:
                                    print(
                                        f"Voice output stages: answer {speech_enqueued_at-request_started:.3f}s; "
                                        f"first synthesis {player.ready_at-speech_enqueued_at:.3f}s; "
                                        f"capture gate {player.gate_at-player.ready_at:.3f}s; "
                                        f"device audio {self.voice.first_audio-player.gate_at:.3f}s",
                                        flush=True,
                                    )
                        except Exception as exc:
                            post("status", "Speech error: " + str(exc)[:100])

                    speech_thread = threading.Thread(target=say, daemon=True)
                    speech_thread.start()

                def chunk(value):
                    nonlocal pending
                    if generation.is_set() or guided:
                        return
                    post("text", value)
                    if speak:
                        pending += value

                def mark(point, label):
                    nonlocal guided_point
                    if guided:
                        guided_point = (point, label)
                    else:
                        post("point", point, label)

                request_capture = lambda *args, **kwargs: self.capture_screen(*args, generation=generation, **kwargs)
                with self.desktop_context.use(generation):
                    for value in respond(
                        self.brain,
                        request_history,
                        action,
                        lambda name, args: self.confirm(name, args, generation=generation),
                        generation,
                        request_capture,
                        mark,
                        chunk,
                        lambda state: post("status", state),
                        context=self.desktop_context,
                        task=request_task,
                        user_request=not automatic,
                        on_action=lambda point, phase: post("action_point", point, phase),
                        on_annotations=lambda points: post("annotations", points),
                    ):
                        result += value
                if guided and not generation.is_set():
                    with desktop.cancellable(generation), self.desktop_context.use(generation):
                        current = sample(session, capture=lambda address: request_capture(address, sampling=True))
                        if current and guided_point:
                            point = guided_point[0]
                            if point.source == "AT-SPI" and (point.checked is not None or point.expanded is not None):
                                current.controls = point.checked, point.expanded
                        try:
                            native = self.native_guide_sample(session, generation)
                        except (OSError, RuntimeError, ValueError, desktop.subprocess.SubprocessError):
                            native = None
                    if not generation.is_set():
                        session.native_baseline = native
                        session.last_composited = time.monotonic()
                    baseline = self.guide_observation
                    update = self.task.guidance_update
                    if current is None or baseline is None or current.differs(baseline):
                        result = ""
                        self.task.guidance_update = None
                        if current is None:
                            session.status = "Away"
                    elif update and (update["status"] != "unchanged" or (not automatic and result)):
                        self.guide_observation = current
                        if guided_point and update["status"] == "waiting":
                            post("point", *guided_point)
                        repeated = automatic and update["status"] == "waiting" and result.strip().casefold() == session.instruction.strip().casefold()
                        if repeated:
                            update["status"] = "unchanged"
                            result = ""
                        else:
                            post("text", result)
                        pending = result if speak else ""
                    else:
                        result = ""
                        if update and update["status"] == "unchanged" and previous_target:
                            session.target = previous_target
                            post("point", previous_target, session.last_highlighted_control)
                if not generation.is_set():
                    verified_reply = result
                if speak and not generation.is_set() and not speech_disabled.is_set() and pending:
                    # The output worker gates the first synthesized audio on
                    # microphone closure. Until then speech can still redirect.
                    speech_enqueued_at = time.monotonic()
                    for sentence in spoken_sentences(pending, language, limit=520 if self.conversation and not guided else 800):
                        speech_queue.put(sentence)
            except Exception as exc:
                if not generation.is_set():
                    request_task.status = "error"
                    result = "Request failed: " + type(exc).__name__ + ". Check omadive diagnostics and try again."
                    post("text", "\n" + result)
            finally:
                if generation.is_set() and request_task.status == "running":
                    request_task.status = "cancelled"
                speech_queue.put(None)
                brain, self.brain = self.brain, None
                try:
                    if brain:
                        brain.close()
                finally:
                    if speech_thread:
                        speech_thread.join()
                    post("done", result, verified_reply)

        threading.Thread(target=work, daemon=True).start()

    def speech_ready(self, generation, speech_disabled, ready):
        if generation is self.cancelled and not generation.is_set() and not speech_disabled.is_set():
            if self.conversation_capture:
                self.poll_conversation()
            if not generation.is_set():
                self.conversation_reasoning = False
                if self.pause_conversation_capture():
                    self.set_status("Speaking")
        ready.set()

    def finish(self, text, verified_reply=""):
        self.preview_timer.stop()
        if not self.task.guidance or self.interaction.delegated:
            self.desktop_context.end(self.cancelled)
        self.conversation_reasoning = False
        scope = self.interaction.delegated
        self.interaction.delegated = None
        self.task.delegation = None
        if not self.conversation_capture:
            self.conversation_resume = time.monotonic() + 0.35
        if self.interaction.pending is not None:
            text, self.interaction.pending = self.interaction.pending, None
            self.busy = False
            if len(self.history) > 1 and self.history[-1]["role"] == "user":
                self.history.append({"role": "assistant", "content": verified_reply or "Task interrupted; reassess current state."})
            self.start_request(text)
            return
        if scope and not self.cancelled.is_set() and self.task.guidance:
            # Keep the original walkthrough and its last known control for
            # reversal or explanation. Resume guidance only on a fresh observation.
            self.task.guidance.status = "Paused"
            self.interaction.paused = True
            self.interaction.autonomous = False
            self.busy = False
            self.pointer.clear()
            if text:
                self.history.append({"role": "assistant", "content": text})
                self.show_reply(text)
            if self.task.status == "completed":
                state = "Guidance · objective completed" if scope.remaining else "Guidance · delegated step finished"
            else:
                state = "Guidance · action requires review"
            self.show_compact(state)
            return
        if self.cancelled.is_set():
            text = ""
        session = self.task.guidance
        if session and not self.cancelled.is_set() and not self.recording and not self.pending_transcription:
            update = getattr(self.task, "guidance_update", None)
            if update and update["status"] != "unchanged":
                session.instruction = update["instruction"]
                session.expected = update["expected"]
                session.completion = update["completion"]
                session.uncertainty = update["uncertainty"]
                if update["progress"]:
                    session.completed = (session.completed + [update["progress"]])[-8:]
                session.status = {"waiting": "Waiting", "completed": "Completed", "paused": "Paused"}[update["status"]]
            else:
                if session.status != "Away":
                    session.status = "Waiting" if self.guide_observation is not None else "Paused"
            if self.guide_observation is not None:
                session.baseline = self.guide_observation
            if not update and session.status != "Away" and not session.instruction and self.guide_observation is None:
                session.status = "Paused"
            session.candidate = None
            if update and update["status"] == "waiting":
                session.idle_samples = 0
            session.next_sample = time.monotonic() + (2 if update and update["status"] == "unchanged" else .4)
            session.revision = self.desktop_context.revision, self.desktop_context.access_revision
            if session.status == "Waiting":
                self.desktop_context.watch(session.window.get("pid"))
            else:
                self.desktop_context.watch()
                self.desktop_context.end(self.cancelled)
            if session.status == "Completed":
                self.guide_timer.stop()
                self.pointer.clear()
                self.task.guidance = None
                self.task.guidance_update = None
                self.guide_observation = None
                self.guide_controls.hide()
            self.busy = False
            print("Guidance status: " + session.status, flush=True)
            if text:
                if self.history[-1]["role"] == "assistant":
                    self.history.append({"role": "user", "content": "The interface changed during guidance."})
                self.history.append({"role": "assistant", "content": text})
                self.history = history_window(self.history)
            self.elide_preview(self.compact_response, text or session.instruction)
            if session.status in {"Waiting", "Completed"} and not session.target and (text or session.instruction):
                self.show_reply(text or session.instruction, waiting=session.status == "Waiting")
            elif session.status == "Completed" and text:
                self.show_reply(text)
            self.show_compact({"Waiting": "Waiting for your action", "Paused": "Paused", "Away": "Paused · return to app", "Completed": "Guidance finished"}[session.status])
            if session.status == "Paused":
                self.guide_timer.stop()
                self.pointer.clear()
            if session.status == "Completed":
                self.compact_timeout.start(20000)
            return
        if self.interaction.autonomous or self.interaction.delegated:
            self.pointer.clear()
        if text and not self.cancelled.is_set():
            self.history.append({"role": "assistant", "content": text})
        elif len(self.history) > 1 and self.history[-1]["role"] == "user":
            self.history.append({"role": "assistant", "content": verified_reply or "Task interrupted or cancelled."})
        self.history = history_window(self.history)
        self.busy = False
        if not session and not self.interaction.paused:
            self.guide_controls.hide()
            self.compact_pause.hide()
            self.compact_takeover.hide()
        if self.cancelled.is_set() and not session:
            self.guide_observation = None
            self.task.guidance_update = None
        if self.recording or self.conversation_speaking:
            return
        if self.pending_transcription:
            self.begin_transcription()
            return
        if self.interaction.paused or (session and session.status == "Paused"):
            if text:
                self.show_reply(text)
            self.show_compact("Paused · your control")
            return
        self.status.setText("Cancelled" if self.cancelled.is_set() else "Ready · Local")
        if self.cancelled.is_set() and not self.conversation:
            # A late worker settlement must not reopen an assistant the user stopped.
            return
        if self.voice_request or (text and len(text) <= 460):
            self.set_status(
                (self.task.status.capitalize())
                if not self.cancelled.is_set()
                else "Cancelled"
            )
            if text:
                self.elide_preview(self.compact_response, text)
                self.show_reply(text)
            if self.conversation_capture:
                self.set_status("Listening")
            self.compact.show()
            self.compact_timeout.start(20000)
        else:
            if self.conversation_capture:
                self.set_status("Listening")
            self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
            self.restore()

    def cancel(self, preserve_guidance=False, preserve_conversation=False):
        self.cancelled.set()
        self.stop_voice_preparation()
        if self.compact_query.toolTip().startswith("Partial:"):
            self.elide_preview(self.compact_query, "")
        self.desktop_context.end(self.cancelled)
        self.desktop_context.watch()
        if self.task.guidance:
            self.task.guidance.baseline = None
            self.task.guidance.native_baseline = None
            self.task.guidance.candidate = None
        self.guide_observation = None
        self.preview_timer.stop()
        self.interaction.pending = None
        self.interaction.paused = preserve_guidance
        if not preserve_guidance:
            self.interaction.autonomous = False
            self.interaction.takeover = False
            self.task.workflow = None
            self.interaction.last_highlight = None
        self.capture_hidden = False
        self.conversation_reasoning = False
        if not preserve_conversation:
            self.end_conversation()
        else:
            self.pause_conversation_capture()
            self.conversation_resume = time.monotonic() + 0.35
        if not preserve_guidance:
            if self.task.guidance:
                print("Guidance cancelled", flush=True)
            self.task.guidance = None
            self.task.guidance_update = None
            self.guide_observation = None
            self.guide_controls.hide()
        self.guide_timer.stop()
        if preserve_guidance and self.task.guidance:
            self.task.guidance.status = "Paused"
        self.record_limit.stop()
        self.compact_timeout.stop()
        self.pending_transcription = False
        self.pending_audio = []
        was_recording = self.recording
        self.recording = False
        self.hold_marker = None
        try:
            self.voice.stop()
        except Exception as exc:
            print(f"Voice stop error, exiting: {type(exc).__name__}", flush=True)
            QApplication.quit()
        if was_recording:
            print("PTT cancelled", flush=True)
        self.pointer.clear()
        if self.confirm_dialog:
            self.confirm_dialog.reject()
        # The request worker observes cancellation and closes its own transport.
        # Closing a synchronous HTTP connection from the GUI thread could leave
        # the worker blocked waiting for data until the full network timeout.
        self.set_status("Interrupted" if preserve_conversation else "Cancelled")
        if self.conversation:
            self.compact.show()
        else:
            self.compact.hide()
        self.sync_bar()

    def update_conversation_buttons(self):
        self.conversation_button.setText("End conversation" if self.conversation else "Conversation")
        self.mute_button.setEnabled(self.conversation)
        self.mute_button.setText("Unmute mic" if self.conversation_muted else "Mute mic")
        self.compact.setFixedWidth(560)
        self.compact_mute.setVisible(self.conversation)
        self.compact_mute.setText("Off" if self.conversation_muted else "Mic")

    def toggle_conversation(self):
        if self.conversation:
            self.stop_conversation("Conversation ended")
            return
        if self.busy or self.recording:
            return
        self.conversation = True
        self.speak.blockSignals(True)
        self.speak.setChecked(self.settings["conversation_speak"])
        self.speak.blockSignals(False)
        self.conversation_muted = False
        self.conversation_last = time.monotonic()
        self.conversation_resume = 0
        self.voice_request = True
        self.compact_query.clear()
        self.elide_preview(self.compact_response, "")
        self.update_conversation_buttons()
        self.show_compact("Starting conversation")
        print("Conversation started", flush=True)
        self.poll_conversation()

    def pause_conversation_capture(self):
        if self.conversation_capture:
            self.conversation_capture = False
            self.conversation_speaking = False
            try:
                self.voice.close_conversation()
            except Exception as exc:
                self.cancelled.set()
                self.conversation_reasoning = False
                print(f"Conversation close error, exiting: {type(exc).__name__}", flush=True)
                QApplication.quit()  # process exit releases the device even if close failed
                return False
            print("Conversation microphone closed", flush=True)
        return True

    def stop_voice_preparation(self, discard=True):
        if self.voice_preparation:
            self.voice_preparation.set()
            self.voice_preparation = None
            if discard:
                self.desktop_context.discard_metadata()

    def prepare_voice_context(self):
        self.stop_voice_preparation()
        preparation = self.voice_preparation = threading.Event()

        def prepare():
            started = time.monotonic()
            try:
                with desktop.cancellable(preparation):
                    self.desktop_context.snapshot(cancelled=preparation)
                if not preparation.is_set():
                    print(f"Voice context preparation: {time.monotonic() - started:.3f}s", flush=True)
            except RuntimeError:
                pass

        threading.Thread(target=prepare, daemon=True).start()

    def end_conversation(self):
        if not self.conversation:
            return
        self.conversation = False
        self.speak.blockSignals(True)
        self.speak.setChecked(self.settings["speak"])
        self.speak.blockSignals(False)
        self.conversation_muted = False
        self.pause_conversation_capture()
        self.update_conversation_buttons()
        print("Conversation ended", flush=True)

    def stop_conversation(self, state):
        self.cancel(preserve_guidance=True)
        self.set_status(state)
        if not self.isVisible():
            self.compact.show()
            self.compact_timeout.start(2500)

    def toggle_mute(self):
        if not self.conversation or self.recording:
            return
        self.conversation_muted = not self.conversation_muted
        if self.conversation_muted:
            self.pause_conversation_capture()
            self.stop_voice_preparation()
            self.elide_preview(self.compact_query, "")
        self.conversation_last = time.monotonic()
        self.update_conversation_buttons()
        self.set_status("Microphone muted" if self.conversation_muted else "Microphone resuming")

    def poll_conversation(self):
        if (not self.conversation or (self.busy and not self.conversation_reasoning)
                or self.recording or self.pending_transcription):
            return
        now = time.monotonic()
        if not self.conversation_speaking and now - self.conversation_last >= self.settings["conversation_timeout"]:
            self.stop_conversation("Conversation timed out")
            return
        if self.conversation_muted or (not self.conversation_capture and now < self.conversation_resume):
            return
        try:
            if not self.conversation_capture:
                self.voice.start_conversation(self.settings["endpoint_ms"] / 1000)
                self.conversation_capture = True
                self.compact_timeout.stop()
                session = self.task.guidance
                if self.busy:
                    self.set_status("Thinking · listening")
                else:
                    self.set_status("Listening · waiting for your action" if session and session.status == "Waiting" else "Listening")
                if not self.isVisible() and not self.capture_hidden:
                    self.compact.show()
                print("Conversation microphone opened", flush=True)
            if not self.isVisible() and not self.compact.isVisible() and not self.capture_hidden:
                self.compact.show()
            audio = self.voice.poll_conversation()
            speaking = self.voice.endpoint.speaking
            if (speaking or audio) and not self.conversation_speaking:
                self.conversation_speaking = True
                self.elide_preview(self.compact_query, "")
                if self.busy:
                    # Prevent the old planner from submitting any further input.
                    # Keep this microphone stream and its pre-roll until endpointing.
                    self.cancelled.set()
                    self.interaction.pending = None
                    self.desktop_context.end(self.cancelled)
                    self.interaction.paused = True
                    self.guide_timer.stop()
                    if self.task.guidance:
                        self.task.guidance.status = "Paused"
                    self.pointer.clear()
                    if self.confirm_dialog:
                        self.confirm_dialog.reject()
                    print("Conversation interrupted reasoning", flush=True)
                self.prepare_voice_context()
                self.set_status("Interrupted · user speaking" if self.busy else "User speaking")
            if speaking:
                partial = self.voice.partial_text()
                if partial:
                    self.elide_preview(self.compact_query, "Partial: " + partial)
            if audio is not None:
                self.conversation_speaking = False
                if audio:
                    self.conversation_last = now
                    if not self.pause_conversation_capture():
                        return
                    self.conversation_utterance = True
                    self.pending_audio = audio
                    self.conversation_reasoning = False
                    if self.busy:
                        self.pending_transcription = True
                        self.set_status("Waiting for interrupted task")
                    else:
                        self.begin_transcription()
                else:
                    self.stop_voice_preparation()
                    self.elide_preview(self.compact_query, "")
                    self.set_status("Listening")
        except Exception as exc:
            self.cancel(preserve_guidance=True)
            self.set_status("Conversation microphone error")
            self.compact.show()
            print(f"Conversation capture error: {type(exc).__name__}", flush=True)

    def start_ptt(self, on_screen=False, hold_marker=None):
        if self.recording or (hold_marker is not None and not hold_marker.exists()):
            return
        if not self.pause_conversation_capture():
            return
        self.desktop_context.remember()
        if self.task.guidance:
            self.task.guidance.status = "Paused"
            self.guide_timer.stop()
            self.desktop_context.end(self.cancelled)
            self.desktop_context.watch()
        if self.busy:
            self.cancel(preserve_guidance=True, preserve_conversation=True)
        else:
            self.cancelled.set()
            self.cancelled = threading.Event()
        try:
            self.conversation_utterance = False
            self.voice_request = True
            self.compact_timeout.stop()
            self.compact_query.clear()
            self.elide_preview(self.compact_response, "")
            self.preview_text = ""
            self.voice.start()
            self.recording = True
            self.prepare_voice_context()
            self.hold_marker = hold_marker
            self.record_started = time.monotonic()
            self.record_limit.start(30000)
            print(f"PTT started; prior task pending={self.busy}", flush=True)
            self.status.setText("Listening · microphone on")
            if on_screen:
                self.set_status("Listening · microphone on")
            else:
                self.show_compact("Listening")
        except Exception as exc:
            self.hold_marker = None
            self.set_status("Microphone unavailable: " + str(exc)[:100])
            print(f"PTT start error: {type(exc).__name__}", flush=True)

    def end_ptt(self, reason="button release"):
        if not self.recording:
            return
        self.record_limit.stop()
        self.recording = False
        self.hold_marker = None
        duration = time.monotonic() - self.record_started
        try:
            self.pending_audio = self.voice.take_audio()
        except Exception as exc:
            self.pending_audio = []
            self.pending_transcription = False
            self.set_status("Microphone capture failed")
            print(f"PTT capture error, exiting: {type(exc).__name__}", flush=True)
            self.cancelled.set()
            QApplication.quit()
            return
        self.pending_transcription = True
        print(f"PTT released ({reason}); {duration:.2f}s; prior task pending={self.busy}", flush=True)
        if self.busy:
            self.set_status("Microphone off · waiting for previous task")
        else:
            self.begin_transcription()

    def begin_transcription(self):
        self.conversation_reasoning = False
        self.pending_transcription = False
        audio, self.pending_audio = self.pending_audio, []
        self.cancelled = threading.Event()
        self.busy = True
        generation = self.cancelled
        self.show_compact("Transcribing")
        self.elide_preview(self.compact_query, "")
        started = time.monotonic()
        print("Voice transcription started", flush=True)

        def work():
            try:
                transcript = self.voice.transcribe(audio)
                print(f"Voice transcription latency: {time.monotonic() - started:.2f}s", flush=True)
                self.post_ui("transcript", transcript, generation=generation)
            except Exception as exc:
                self.post_ui("status", "Speech error: " + str(exc)[:100], generation=generation)
                self.post_ui("transcript", "", generation=generation)

        threading.Thread(target=work, daemon=True).start()

    def recognized(self, text):
        print(f"Voice transcription finished; speech detected={bool(text)}; cancelled={self.cancelled.is_set()}", flush=True)
        self.busy = False
        if self.interaction.pending is not None:
            pending, self.interaction.pending = self.interaction.pending, None
            self.start_request(pending)
            return
        if self.pending_transcription:
            self.begin_transcription()
            return
        if self.cancelled.is_set():
            return
        if self.recording:
            return
        self.stop_voice_preparation(discard=not bool(text))
        if text:
            self.elide_preview(self.compact_query, "You: " + text)
            if self.conversation:
                self.conversation_last = time.monotonic()
                if re.fullmatch(r"[\[(]\s*(?:music|noise|silence|musik|geräusch)\s*[\])]", text.strip(), re.I):
                    return
            if self.settings["auto_submit"] or self.conversation_utterance:
                interpreted = text
                if self.conversation_utterance and self.task.guidance:
                    interpreted = guided_followup(text, self.settings["language"], self.task.guidance.instruction)
                self.start_request(interpreted)
                if interpreted != text:
                    self.elide_preview(self.compact_query, f"Recognized: {text} · question: {interpreted}")
            else:
                self.restore()
                self.input.setText(text)
                self.status.setText("Review transcription")
                if self.conversation:
                    self.conversation_muted = True
                    self.update_conversation_buttons()
        else:
            self.set_status("Guidance paused · no speech" if self.task.guidance else "No speech recognized")
            self.compact.show()
            if not self.task.guidance:
                self.compact_timeout.start(6000)

    def show_reply(self, text, waiting=False):
        if not text.strip() or self.cancelled.is_set():
            return
        preview = text if waiting or len(text) <= 460 else text[:430].rsplit(" ", 1)[0] + "…\nExpand to read the full reply."
        try:
            if self.task.guidance or not self.pointer.show_marked_reply(preview):
                self.pointer.show_response(preview, 75 if waiting else 20,
                    getattr(self, "accent", "#7dd3fc"),
                    getattr(self, "bubble_background", "#20242c"),
                    getattr(self, "bubble_foreground", "#f2f4f8"),
                    "DIVE  ·  YOUR TURN" if waiting else "DIVE")
            self.compact_response.hide()
            self.compact.setFixedHeight(90)
            if waiting and self.task.guidance:
                self.task.guidance.bubble_bounds = self.pointer.bounds
        except (OSError, RuntimeError, ValueError, desktop.subprocess.SubprocessError):
            self.compact_response.setText(preview)
            self.compact_response.show()
            self.presentation_retry = time.monotonic() + 5
            self.compact.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen, False)
            height = self.compact_response.fontMetrics().boundingRect(
                QRect(0, 0, 312, 1000), int(Qt.TextFlag.TextWordWrap), preview
            ).height() + 16
            self.compact_response.setFixedHeight(max(25, height))
            self.compact.setFixedHeight(max(90, height + 66))

    def elide_preview(self, label, text):
        if label is self.compact_response:
            label.setText(text)
            return
        label.setToolTip(text)
        label.setText(
            label.fontMetrics().elidedText(
                " ".join(text.split()), Qt.TextElideMode.ElideRight, 225 if self.conversation else 245
            )
        )

    def set_status(self, state):
        self.status.setText("Delegated action · " + state if self.interaction.delegated and not state.startswith("Acting") else state)
        prefix = "Delegated action" if self.interaction.delegated else "Guided session" if self.task.guidance else self.mode.currentText()
        microphone_on = self.conversation_capture or self.recording
        mic = "Mic on · " if microphone_on else "Mic off · " if self.conversation else ""
        self.compact_status.setToolTip(f"{mic}{prefix} · {state}")
        if self.conversation or microphone_on:
            self.compact_status.setText(self.compact_status.fontMetrics().elidedText(
                f"{mic}{'Delegated' if self.interaction.delegated else 'Guide' if self.task.guidance else self.mode.currentText()} · {state[:45]}",
                Qt.TextElideMode.ElideRight, 235 if self.conversation else 245))
        else:
            self.compact_status.setText(f"{prefix} · {state[:55]}")
        self.tray.setToolTip("omadive · microphone on" if microphone_on else "omadive · microphone off")
        self.tray.setIcon(self.tray_mic_icon if microphone_on else self.tray_idle_icon)
        if self.conversation:
            self.status.setText(f"{mic}{prefix} · {state[:55]}")
        if self.busy and not self.isVisible() and not self.confirm_dialog and not self.capture_hidden:
            self.compact.show()

    def sync_bar(self):
        visible = self.compact.isVisible() and not self.capture_hidden
        if QApplication.platformName() != "wayland":
            return
        if visible and time.monotonic() < self.presentation_retry:
            return
        try:
            revision = self.desktop_context.revision
            if visible and (not self.bar_monitor or self.bar_revision != revision):
                monitor = next((m for m in desktop.hypr("monitors") if m["focused"]), None)
                self.bar_monitor = monitor["name"] if monitor else ""
                self.bar_revision = revision
            if not visible:
                self.bar_monitor = ""
            state = {
                "monitor": self.bar_monitor,
                "status": (self.compact_status.toolTip() or self.compact_status.text()) +
                          (" · Observing app" if self.task.guidance and self.task.guidance.status in {"Waiting", "Observing"}
                           else " · Observing on demand" if self.busy and self.interaction.autonomous and not self.cancelled.is_set() else ""),
                "query": (self.compact_query.toolTip() or self.compact_query.text()) if self.compact_query.text() else "",
                "wave": self.wave.text(),
                "repeat": not self.compact_repeat.isHidden(),
                "pause": not self.compact_pause.isHidden(),
                "resume": self.interaction.paused,
                "takeover": not self.compact_takeover.isHidden(),
                "mute": not self.compact_mute.isHidden(),
                "muted": self.conversation_muted,
                "accent": getattr(self, "accent", "#7dd3fc"),
                "background": getattr(self, "bubble_background", "#20242c"),
                "foreground": getattr(self, "bubble_foreground", "#f2f4f8"),
            } if visible else None
            self.pointer.show_bar(state)
            if not self.compact.testAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen):
                self.compact.hide()
                self.compact.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen, True)
                if visible:
                    self.compact.show()
        except (OSError, RuntimeError, ValueError, desktop.subprocess.SubprocessError):
            self.presentation_retry = time.monotonic() + 5
            self.compact.hide()
            self.compact.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen, False)
            if visible:
                self.compact.show()

    def update_wave(self):
        if self.recording and self.hold_marker is not None and not self.hold_marker.exists():
            # Omarchy removes the hold marker before invoking the release command.
            # Recover a lost socket message or a release racing microphone startup.
            self.end_ptt("hold marker released")
        if self.recording or self.conversation_capture:
            if self.recording:
                self.voice.poll_ptt_preview()
                if partial := self.voice.partial_text():
                    self.elide_preview(self.compact_query, "Partial: " + partial)
            height = min(7, int(self.voice.level * 70) + 1)
            glyphs = "▁▂▃▄▅▆▇█"
            self.wave.setText(
                "".join(
                    glyphs[min(7, max(0, height + delta))]
                    for delta in (-2, 0, 1, -1, -2)
                )
            )
        elif self.busy:
            self.wave.setText("◈")
        else:
            self.wave.setText("✓")
        if self.pointer.key and self.pointer.key[6] and self.marker_revision != self.desktop_context.revision:
            self.pointer.clear()
        self.sync_bar()

    def release_idle_voice(self):
        if (not self.busy and not self.recording and not self.conversation
                and not self.pending_transcription and not self.pending_audio):
            if self.voice.release_idle():
                print("Released idle speech models", flush=True)

    def expand(self):
        self.desktop_context.remember()
        if self.busy and (self.interaction.autonomous or self.interaction.delegated):
            self.guidance_control("pause")
        self.compact_timeout.stop()
        self.pointer.clear()
        self.voice_request = False
        self.restore()
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, False)
        self.activateWindow()
        self.input.setFocus()
        self.sync_bar()

    def show_compact(self, state):
        self.compact_timeout.stop()
        self.hide()
        self.set_status(state)
        self.compact_repeat.setVisible(bool(self.task.guidance))
        self.compact_pause.setVisible(bool(self.task.guidance or self.busy or self.interaction.paused))
        self.compact_takeover.setVisible(bool(self.busy and (self.interaction.autonomous or self.interaction.delegated)))
        self.compact_pause.setText("▶" if self.interaction.paused or (self.task.guidance and self.task.guidance.status == "Paused") else "Ⅱ")
        self.guide_controls.setVisible(bool(self.task.guidance or self.busy or self.interaction.paused))
        self.compact.show()
        self.sync_bar()

    def hideEvent(self, event):
        self.pointer.clear()
        super().hideEvent(event)

    def closeEvent(self, event):
        event.ignore()
        self.hide_assistant()


def main():
    os.environ.setdefault("QT_QPA_PLATFORM", "wayland")
    app = QApplication(sys.argv)
    app.setApplicationName("omarchy-dive")
    app.setDesktopFileName("omarchy-dive")
    app.setQuitOnLastWindowClosed(False)
    window = Assistant()
    app.aboutToQuit.connect(window.cancel)
    if "--show" in sys.argv:
        window.toggle()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
