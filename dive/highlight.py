"""Layer-shell marker with an explicitly empty Wayland input region."""

import os
import subprocess
from pathlib import Path
from dive import desktop


class Highlight:
    def __init__(self):
        self.process = None

    def clear(self):
        if self.process is not None:
            if self.process.poll() is None:
                self.process.terminate()
                try:
                    self.process.wait(timeout=1)
                except subprocess.TimeoutExpired:
                    self.process.kill()
                    self.process.wait()
            self.process = None

    def show(self, x, y, duration=6, color="#7dd3fc"):
        self.clear()
        for monitor in desktop.hypr("monitors"):
            width, height = monitor["width"], monitor["height"]
            if monitor["transform"] % 2:
                width, height = height, width
            if (
                monitor["x"] <= x < monitor["x"] + width / monitor["scale"]
                and monitor["y"] <= y < monitor["y"] + height / monitor["scale"]
            ):
                break
        else:
            return
        self.process = subprocess.Popen(
            ["quickshell", "-p", str(Path(__file__).parent / "overlay/highlight.qml")],
            env=dict(
                os.environ,
                DIVE_HIGHLIGHT_X=str(x - monitor["x"]),
                DIVE_HIGHLIGHT_Y=str(y - monitor["y"]),
                DIVE_HIGHLIGHT_MONITOR=monitor["name"],
                DIVE_HIGHLIGHT_MS=str(int(max(1, min(30, duration)) * 1000)),
                DIVE_HIGHLIGHT_COLOR=color,
            ),
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
