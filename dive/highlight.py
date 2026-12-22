"""Managed Wayland presentation, with a private, ephemeral local connection."""

import json
import os
import socket
import subprocess
import tempfile
import time
from pathlib import Path

from dive import desktop


class Highlight:
    def __init__(self):
        self.process = None
        self.connection = None
        self.bounds = None
        self.key = None
        self.sequence = 0
        self.expires = 0
        self.bar = None
        self.annotations = None
        self.avoid = None

    def close(self):
        if self.connection:
            self.connection.close()
            self.connection = None
        if self.process is not None:
            if self.process.poll() is None:
                self.process.terminate()
                try:
                    self.process.wait(timeout=1)
                except subprocess.TimeoutExpired:
                    self.process.kill()
                    self.process.wait()
            self.process = None
        self.bounds = self.key = None
        self.bar = None

    def start(self):
        self.close()
        with tempfile.TemporaryDirectory(prefix="dive-ui-", dir=os.environ.get("XDG_RUNTIME_DIR")) as directory:
            path = str(Path(directory) / "presentation.sock")
            with socket.socket(socket.AF_UNIX) as server:
                server.bind(path)
                server.listen(1)
                server.settimeout(1.5)
                self.process = subprocess.Popen(
                    ["quickshell", "-p", str(Path(__file__).parent / "overlay/highlight.qml")],
                    env=dict(os.environ, DIVE_PRESENTATION_SOCKET=path),
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
                try:
                    self.connection, _ = server.accept()
                    self.connection.settimeout(.3)
                except OSError:
                    self.close()
                    raise

    def publish(self, state, *, start=True):
        if not self.connection or self.process.poll() is not None:
            if not start:
                self.close()
                return
            self.start()
        self.sequence += 1
        try:
            self.connection.sendall(json.dumps(dict(state, sequence=self.sequence)).encode() + b"\n")
            # Acknowledgment means QML applied the snapshot. The existing
            # capture-settlement interval allows the compositor to repaint.
            if self.connection.recv(1) != b"1":
                raise OSError("Presentation disconnected")
        except OSError:
            self.close()
            if start:
                raise

    def show_bar(self, state):
        if self.bar == state and self.connection and self.process.poll() is None:
            return
        if not state and not self.connection:
            return
        self.publish({"bar": state}, start=bool(state))
        self.bar = state

    def clear(self):
        self.bounds = self.key = None
        self.annotations = None
        self.avoid = None
        self.expires = 0
        if self.connection:
            self.publish({"annotations": [], "text": ""}, start=False)

    def show(self, x, y, duration=6, color="#7dd3fc", instruction="", background="#20242c", foreground="#f2f4f8", marker=True, header="DIVE  ·  YOUR TURN", *, annotations=None, avoid=None):
        key = (x, y, duration, color, instruction, background, foreground, marker, header)
        if annotations == self.annotations and avoid == self.avoid and self.key == key and self.process and self.process.poll() is None and time.monotonic() < self.expires:
            return
        for monitor in desktop.hypr("monitors"):
            _, _, logical_width, logical_height = desktop.monitor_geometry(monitor)
            if monitor["x"] <= x < monitor["x"] + logical_width and monitor["y"] <= y < monitor["y"] + logical_height:
                break
        else:
            self.clear()
            return
        px, py = x - monitor["x"], y - monitor["y"]
        marks = annotations if annotations is not None else ([{"kind": "ring", "x": x, "y": y}] if marker else [])
        localized = []
        for annotation in marks[:8]:
            kind = annotation.get("kind")
            ax, ay = annotation["x"] - monitor["x"], annotation["y"] - monitor["y"]
            if kind not in {"point", "ring", "rectangle", "region", "arrow", "label", "number", "pointer"} or not (0 <= ax < logical_width and 0 <= ay < logical_height):
                continue
            localized.append({"kind": kind, "x": ax, "y": ay,
                              "w": max(1, min(logical_width - ax, annotation.get("w", 1))),
                              "h": max(1, min(logical_height - ay, annotation.get("h", 1))),
                              "label": str(annotation.get("label", ""))[:80]})
        avoidance = None if avoid is None else [avoid[0] - monitor["x"], avoid[1] - monitor["y"], avoid[2], avoid[3]]
        self.publish({"monitor": monitor["name"], "x": px, "y": py, "avoid": avoidance,
                      "duration": int(max(1, min(90, duration)) * 1000),
                      "annotations": localized, "text": instruction[:4000],
                      "color": color, "background": background, "foreground": foreground,
                      "header": header, "targeted": marker})
        self.key = key
        self.annotations = annotations
        self.avoid = avoid
        self.expires = time.monotonic() + duration
        self.bounds = None

    def show_response(self, text, duration=20, color="#7dd3fc", background="#20242c", foreground="#f2f4f8", header="DIVE"):
        monitor = next((m for m in desktop.hypr("monitors") if m["focused"]), None)
        if monitor is not None:
            self.show(monitor["x"], monitor["y"], duration, color, text,
                      background, foreground, marker=False, header=header)

    def show_marked_reply(self, text):
        if not self.key or not self.process or self.process.poll() is not None or (self.expires and time.monotonic() >= self.expires):
            return False
        x, y, duration, color, prior, background, foreground, marker, header = self.key
        if not marker:
            return False
        if header == "DIVE · TARGETS" and prior:
            # Keep the association between each numbered marker and its observed label.
            labels = prior.split("\n\n", 1)[0]
            text = labels + "\n\n" + text
        if self.annotations is None and self.avoid is None:
            self.show(x, y, duration, color, text, background, foreground, marker=True, header=header)
        else:
            self.show(x, y, duration, color, text, background, foreground, marker=True, header=header, annotations=self.annotations, avoid=self.avoid)
        return True
