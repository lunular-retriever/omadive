"""Disposable rendered M20 states, resource and capture checks on Wayland."""
import os
from pathlib import Path
import subprocess
import time

from PySide6.QtCore import QTimer, Qt
from PIL import Image, ImageChops
from PySide6.QtWidgets import QApplication, QLabel, QPushButton, QVBoxLayout, QWidget

from dive import desktop
from dive.highlight import Highlight

app = QApplication([])
window = QWidget()
window.setWindowTitle("Dive presentation fixture")
window.setStyleSheet("background: #25303a; color: #e7edf5; font-size: 24px")
layout = QVBoxLayout(window)
layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
layout.setSpacing(28)
layout.addWidget(QLabel("Display preferences"))
for name in ("Night light", "Automatic brightness", "Text size"):
    button = QPushButton(name)
    button.setFixedSize(460, 64)
    layout.addWidget(button)
window.showFullScreen()
overlay = Highlight()
original_cursor = desktop.hypr("cursorpos")
app.aboutToQuit.connect(lambda: desktop.move(original_cursor["x"], original_cursor["y"]))
app.aboutToQuit.connect(overlay.close)
output = Path("artifacts/screenshots/m20")
output.mkdir(parents=True, exist_ok=True)
states = []


def bar(status, query="", **controls):
    overlay.show_bar(dict(monitor=monitor["name"], status=status, query=query,
                          wave="◈", accent="#89dceb", background="#20242c",
                          foreground="#f2f4f8", **controls))


def gpu_used():
    try:
        return subprocess.check_output(["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"], text=True, timeout=2).strip()
    except (OSError, subprocess.SubprocessError):
        return "unavailable"


def resources():
    stat = Path(f"/proc/{pid}/stat").read_text().split(")", 1)[1].split()
    rss = int(Path(f"/proc/{pid}/statm").read_text().split()[1]) * os.sysconf("SC_PAGE_SIZE") // 1024
    cpu = (int(stat[11]) + int(stat[12])) / os.sysconf("SC_CLK_TCK")
    return time.monotonic(), cpu, rss


def screenshot(name):
    subprocess.run(["grim", "-o", monitor["name"], str(output / (name + ".png"))], check=True)


def next_state():
    if not states:
        active_end = resources()
        print("Active average CPU %", round(100 * (active_end[1]-active_start[1])/(active_end[0]-active_start[0]), 2), "RSS KiB", active_end[2], "GPU total MiB", gpu_used(), flush=True)
        overlay.clear()
        overlay.show_bar(None)
        QTimer.singleShot(150, verify_capture)
        QTimer.singleShot(2500, idle_measure)
        return
    name, callback = states.pop(0)
    callback()
    QTimer.singleShot(400, lambda: record(name))


def verify_capture():
    screenshot("clear")
    with Image.open(output / "baseline.png") as baseline, Image.open(output / "clear.png") as cleared:
        # Exclude an unrelated compositor notification in the upper-right.
        area = (0, 100, baseline.width, baseline.height)
        if ImageChops.difference(baseline.crop(area), cleared.crop(area)).getbbox() is not None:
            print("Capture differs from baseline", flush=True)
            app.exit(1)
            return
    print("Capture pixels match unobstructed baseline", flush=True)


def idle_measure():
    before = resources()
    def settle():
        after = resources()
        print("Idle CPU %", round(100 * (after[1]-before[1])/(after[0]-before[0]), 2), "RSS KiB", after[2], "GPU total MiB", gpu_used(), flush=True)
        overlay.process.terminate()
        overlay.process.wait(timeout=2)
        bar("Recovered")
        assert overlay.process.pid != pid
        overlay.connection.close()
        overlay.process.wait(timeout=2)
        print("Disconnected overlay exits; next snapshot recovers a terminated process", flush=True)
        app.quit()
    QTimer.singleShot(2000, settle)


def record(name):
    screenshot(name)
    assert overlay.process.pid == pid
    QTimer.singleShot(200, next_state)


def setup():
    global monitor, pid, active_start
    assert desktop.hypr("activewindow").get("title") == window.windowTitle()
    monitor = next(m for m in desktop.hypr("monitors") if m["focused"])
    x, y = monitor["x"], monitor["y"]
    first, second = [layout.itemAt(i).widget().geometry() for i in (1, 2)]
    tx, ty = x + first.center().x(), y + first.center().y()
    sx, sy = x + second.x(), y + second.y()
    desktop.move(monitor["x"]+50, monitor["y"]+150)
    app.processEvents()
    time.sleep(.2)
    app.processEvents()
    screenshot("baseline")
    print("Baseline GPU total MiB", gpu_used(), flush=True)
    bar("Listening", "Microphone on")
    pid = overlay.process.pid
    active_start = resources()
    print("active", subprocess.check_output(["ps", "-p", str(pid), "-o", "pid,rss,%cpu,etimes"], text=True).strip(), flush=True)
    states.extend([
        ("listening", lambda: None),
        ("short-response", lambda: (bar("Completed"), overlay.show_response("Night light reduces blue light in the evening."))),
        ("multiline-response", lambda: overlay.show_response("Automatic brightness adjusts the display as ambient lighting changes.\n\nYou can still set a manual brightness level when automatic adjustment is disabled.")),
        ("guidance", lambda: (bar("Waiting for your action", "Enable Night light", repeat=True, pause=True), overlay.show(tx, ty, 20, instruction="Select Night light to enable a warmer display in the evening."))),
        ("multiple", lambda: overlay.show(tx, ty, 20, instruction="Compare Night light with automatic brightness.", annotations=[{"kind":"number","x":tx,"y":ty,"label":"1"},{"kind":"rectangle","x":sx,"y":sy,"w":second.width(),"h":second.height()},{"kind":"number","x":sx-30,"y":sy+32,"label":"2"}])),
        ("action", lambda: (bar("Verifying change", "Enable Night light", pause=True, takeover=True), overlay.show(tx,ty,20,annotations=[{"kind":"pointer","x":tx,"y":ty}]))),
        ("takeover", lambda: (overlay.clear(), bar("Your control", "Enable Night light", pause=True, resume=True))),
        ("edge", lambda: overlay.show(x+20,y+monitor["height"]-65,20,instruction="The target remains accessible near the edge of the display.")),
    ])
    next_state()


QTimer.singleShot(700, setup)
QTimer.singleShot(20000, lambda: app.exit(1))
raise SystemExit(app.exec())
