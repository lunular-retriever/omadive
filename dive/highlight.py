"""Layer-shell marker with an explicitly empty Wayland input region."""

import os
import subprocess
from pathlib import Path
from dive import desktop


class Highlight:
    def __init__(self):
        self.process = None
        self.bounds = None
        self.key = None

    def clear(self):
        self.bounds = None
        self.key = None
        if self.process is not None:
            if self.process.poll() is None:
                self.process.terminate()
                try:
                    self.process.wait(timeout=1)
                except subprocess.TimeoutExpired:
                    self.process.kill()
                    self.process.wait()
            self.process = None

    def show(self, x, y, duration=6, color="#7dd3fc", instruction="", background="#20242c", foreground="#f2f4f8", marker=True, header="DIVE  ·  YOUR TURN"):
        key = (x, y, duration, color, instruction, background, foreground, marker, header)
        if self.key == key and self.process and self.process.poll() is None:
            return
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
        # Fixed width with enough height for a wrapped single-step instruction.
        logical_width, logical_height = round(width / monitor["scale"]), round(height / monitor["scale"])
        px, py = x - monitor["x"], y - monitor["y"]
        bubble_width = min(360 if marker else 440, logical_width - 32)
        bubble_height = min(200 if marker else 300, logical_height - 32)
        bx = max(16, min(logical_width - bubble_width - 16, px - bubble_width // 2))
        by = py + 46 if py + 46 + bubble_height <= logical_height - 16 else py - 46 - bubble_height
        by = max(16, min(logical_height - bubble_height - 16, by))
        if not marker:
            bx, by = logical_width - bubble_width - 24, 24
        if instruction:
            self.bounds = (monitor["x"] + bx, monitor["y"] + by, bubble_width, bubble_height)
        self.process = subprocess.Popen(
            ["quickshell", "-p", str(Path(__file__).parent / "overlay/highlight.qml")],
            env=dict(
                os.environ,
                DIVE_HIGHLIGHT_X=str(x - monitor["x"]),
                DIVE_HIGHLIGHT_Y=str(y - monitor["y"]),
                DIVE_HIGHLIGHT_MONITOR=monitor["name"],
                DIVE_HIGHLIGHT_MS=str(int(max(1, min(90, duration)) * 1000)),
                DIVE_GUIDE_TEXT=instruction,
                DIVE_GUIDE_MARKER="1" if marker else "0", DIVE_GUIDE_HEADER=header,
                DIVE_GUIDE_X=str(bx), DIVE_GUIDE_Y=str(by),
                DIVE_GUIDE_WIDTH=str(bubble_width), DIVE_GUIDE_HEIGHT=str(bubble_height),
                DIVE_GUIDE_BG=background, DIVE_GUIDE_FG=foreground,
                DIVE_HIGHLIGHT_COLOR=color,
            ),
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        self.key = key

    def show_response(self, text, duration=20, color="#7dd3fc", background="#20242c", foreground="#f2f4f8", header="DIVE"):
        monitor = next((m for m in desktop.hypr("monitors") if m["focused"]), None)
        if monitor is None:
            return
        self.show(monitor["x"], monitor["y"], duration, color, text,
                  background, foreground, marker=False, header=header)

    def show_marked_reply(self, text):
        """Keep a live one-off marker when its accompanying reply arrives."""
        if not self.key or not self.process or self.process.poll() is not None:
            return False
        x, y, duration, color, _, background, foreground, marker, header = self.key
        if not marker:
            return False
        instruction = text if len(text) <= 220 else text[:200].rsplit(" ", 1)[0] + "…"
        self.show(x, y, duration, color, instruction, background, foreground, marker=True, header=header)
        return True
