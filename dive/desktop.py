"""Native Hyprland capture and narrow structured operations."""

import io
import json
import re
import subprocess
from dataclasses import dataclass
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]


def run(*args, timeout=8):
    return subprocess.run(
        args,
        check=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        timeout=timeout,
    ).stdout


def hypr(query):
    return json.loads(run("hyprctl", "-j", query))


@dataclass(frozen=True)
class Capture:
    image: Image.Image
    origin: tuple[int, int]
    logical_size: tuple[int, int]
    window: dict | None = None

    def to_desktop(self, x, y):
        width, height = self.image.size
        if not (0 <= x < width and 0 <= y < height):
            raise ValueError("Target outside screenshot")
        return (
            self.origin[0] + int(x * self.logical_size[0] / width),
            self.origin[1] + int(y * self.logical_size[1] / height),
        )


def capture(max_side=1280):
    monitor = next(m for m in hypr("monitors") if m["focused"])
    width, height = monitor["width"], monitor["height"]
    if monitor["transform"] % 2:
        width, height = height, width
    logical = (round(width / monitor["scale"]), round(height / monitor["scale"]))
    image = Image.open(io.BytesIO(run("grim", "-o", monitor["name"], "-"))).convert(
        "RGB"
    )
    image.thumbnail((max_side, max_side))
    active = hypr("activewindow")
    if active.get("class") == "omarchy-dive":
        active = None
    return Capture(image, (monitor["x"], monitor["y"]), logical, active)


def windows():
    return [
        {k: w.get(k) for k in ("address", "class", "title", "workspace", "at", "size")}
        for w in hypr("clients")
        if w.get("mapped")
    ]


def workspace(number):
    if type(number) is not int or not 1 <= number <= 99:
        raise ValueError("Workspace must be an integer from 1 to 99")
    run("hyprctl", "eval", f'hl.dispatch(hl.dsp.focus({{workspace="{number}"}}))')
    return "Workspace selected"


def focus(address):
    if not isinstance(address, str) or not re.fullmatch(r"0x[0-9a-fA-F]+", address):
        raise ValueError("Invalid window address")
    if not any(w["address"] == address for w in windows()):
        raise ValueError("Window no longer exists")
    run("hyprctl", "eval", f'hl.dispatch(hl.dsp.focus({{window="address:{address}"}}))')
    return "Window focused"


def pointer(*args):
    run(str(ROOT / "build/wlrctl/wlrctl"), "pointer", *map(str, args))


def move(x, y):
    if type(x) is not int or type(y) is not int:
        raise ValueError("Logical coordinates must be integers")
    for monitor in hypr("monitors"):
        width, height = monitor["width"], monitor["height"]
        if monitor["transform"] % 2:
            width, height = height, width
        if (
            monitor["x"] <= x < monitor["x"] + width / monitor["scale"]
            and monitor["y"] <= y < monitor["y"] + height / monitor["scale"]
        ):
            break
    else:
        raise ValueError("Coordinates outside desktop")
    position = hypr("cursorpos")
    pointer("move", x - position["x"], y - position["y"])
    actual = hypr("cursorpos")
    if abs(actual["x"] - x) > 3 or abs(actual["y"] - y) > 3:
        raise RuntimeError("Pointer did not reach target")


def click(x, y):
    move(x, y)
    pointer("click", "left")
    return "Clicked target"


def move_window(address, number):
    if type(number) is not int or not 1 <= number <= 99:
        raise ValueError("Invalid workspace")
    focus(address)
    run(
        "hyprctl",
        "eval",
        f'hl.dispatch(hl.dsp.window.move({{workspace="{number}",follow=false}}))',
    )
    return "Window moved"


def launch(desktop_id):
    if not isinstance(desktop_id, str) or not re.fullmatch(
        r"[A-Za-z0-9._-]+\.desktop", desktop_id
    ):
        raise ValueError("Expected an installed desktop file ID")
    paths = [Path.home() / ".local/share/applications", Path("/usr/share/applications")]
    if not any((path / desktop_id).is_file() for path in paths):
        raise ValueError("Application not installed")
    run("gtk-launch", desktop_id.removesuffix(".desktop"))
    return "Application launched"


def write_text(text):
    if not isinstance(text, str) or len(text) > 4000 or "\x00" in text:
        raise ValueError("Invalid text")
    run("wtype", "--", text)
    return "Text entered"


def shortcut(keys):
    if not isinstance(keys, str) or not re.fullmatch(r"[A-Za-z0-9_+-]{1,60}", keys):
        raise ValueError("Invalid shortcut")
    parts = keys.split("+")
    modifiers = {"CTRL": "ctrl", "ALT": "alt", "SHIFT": "shift", "SUPER": "logo"}
    selected = [modifiers[part.upper()] for part in parts[:-1]]
    args = [argument for mod in selected for argument in ("-M", mod)]
    args += ["-k", parts[-1]]
    args += [argument for mod in reversed(selected) for argument in ("-m", mod)]
    run("wtype", *args)
    return "Shortcut sent"


def scroll(direction, amount=3):
    if (
        direction not in ("up", "down")
        or type(amount) is not int
        or not 1 <= amount <= 20
    ):
        raise ValueError("Invalid scroll")
    pointer("scroll", amount * (-15 if direction == "up" else 15))
    return "Scrolled"


def drag(x, y, end_x, end_y):
    # Validate both endpoints, then return to the start before holding a button.
    move(end_x, end_y)
    move(x, y)
    pointer("drag", end_x - x, end_y - y)
    return "Dragged pointer"


def capture_window(address, max_side=1920):
    if not isinstance(address, str) or not re.fullmatch(r"0x[0-9a-fA-F]+", address):
        raise ValueError("Invalid window address")
    window = next((w for w in windows() if w["address"] == address), None)
    if window is None:
        raise ValueError("Window no longer exists")
    x, y = window["at"]
    width, height = window["size"]
    if width <= 0 or height <= 0:
        raise ValueError("Window is not visible")
    image = Image.open(
        io.BytesIO(run("grim", "-g", f"{x},{y} {width}x{height}", "-"))
    ).convert("RGB")
    image.thumbnail((max_side, max_side))
    return Capture(image, (x, y), (width, height), window)
