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


def current_workspace():
    return next(m["activeWorkspace"]["id"] for m in hypr("monitors") if m["focused"])


def workspace_info():
    return {
        "current": current_workspace(),
        "occupied": [
            {"id": w["id"], "windows": w["windows"]}
            for w in hypr("workspaces")
            if w.get("windows")
        ],
    }


def resolve_window(name):
    if not isinstance(name, str) or not name.strip():
        raise ValueError("Specify an application or current")
    if name.casefold() in {"current", "active", "this window"}:
        w = hypr("activewindow")
        if w and w.get("class") != "omarchy-dive":
            return w["address"]
        raise ValueError("No active application window")
    items = [w for w in windows() if w["class"] != "omarchy-dive"]
    exact = [
        w
        for w in items
        if name.casefold()
        in {w["address"].casefold(), w["class"].casefold(), w["title"].casefold()}
    ]
    matches = exact or [
        w
        for w in items
        if name.casefold() in (w["class"] + " " + w["title"]).casefold()
    ]
    if len(matches) != 1:
        raise ValueError("Application window missing or ambiguous; list windows")
    return matches[0]["address"]


def dispatch(code):
    result = run("hyprctl", "eval", f"hl.dispatch({code})").decode().strip()
    if "error" in result.lower():
        raise RuntimeError(result[:200])


def wait_state(check, description):
    import time

    for _ in range(20):
        if check():
            return
        time.sleep(0.05)
    raise RuntimeError(description + " was not observed")


def workspace(number):
    if number in ("next", "previous"):
        number = current_workspace() + (1 if number == "next" else -1)
    if isinstance(number, str) and number.isdecimal():
        number = int(number)
    if type(number) is not int or not 1 <= number <= 99:
        raise ValueError("Workspace number must be 1–99, next or previous")
    dispatch(f'hl.dsp.focus({{workspace="{number}"}})')
    wait_state(lambda: current_workspace() == number, "Workspace switch")
    return {"workspace": number}


def focus(address):
    address = resolve_window(address)
    dispatch(f'hl.dsp.focus({{window="address:{address}"}})')
    wait_state(lambda: hypr("activewindow").get("address") == address, "Window focus")
    return {"focused": address}


def move_window(address, number):
    address = resolve_window(address)
    if type(number) is not int or not 1 <= number <= 99:
        raise ValueError("Invalid workspace")
    dispatch(
        f'hl.dsp.window.move({{workspace="{number}",follow=false,window="address:{address}"}})'
    )
    wait_state(
        lambda: any(
            w["address"] == address and w["workspace"]["id"] == number
            for w in windows()
        ),
        "Window move",
    )
    return {"window": address, "workspace": number}


def applications():
    import configparser

    result = {}
    for folder in (
        Path("/usr/share/applications"),
        Path.home() / ".local/share/applications",
    ):
        for path in folder.glob("*.desktop"):
            parser = configparser.ConfigParser(interpolation=None, strict=False)
            try:
                parser.read(path, encoding="utf-8")
                entry = parser["Desktop Entry"]
                if (
                    entry.get("Type") == "Application"
                    and entry.get("NoDisplay", "false") != "true"
                    and entry.get("Hidden", "false") != "true"
                ):
                    result[path.name] = entry.get("Name", path.stem)
            except (configparser.Error, KeyError, UnicodeError):
                continue
    return result


def launch(desktop_id):
    if not isinstance(desktop_id, str):
        raise ValueError("Application name required")
    apps = applications()
    query = desktop_id.casefold()
    exact = [
        key
        for key, name in apps.items()
        if query in (
            key.casefold(),
            key.removesuffix(".desktop").casefold(),
            name.casefold(),
        )
    ]
    matches = exact
    if not matches:
        matches = [key for key, name in apps.items() if query in name.casefold()]
    if len(matches) != 1:
        raise ValueError("Application missing or ambiguous; list applications")
    import time

    key = matches[0]
    app_name = apps[key]
    identifier = key.removesuffix(".desktop")
    try:
        # Desktop applications are long-lived; never wait for their process to
        # exit as if it were a short-lived IPC command.
        subprocess.Popen(
            ["gtk-launch", identifier],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        )
    except OSError as exc:
        raise RuntimeError(f"Could not launch {app_name}: {exc}") from exc
    for _ in range(25):
        match = next(
            (
                w
                for w in windows()
                if identifier.casefold() in w["class"].casefold()
                or w["title"].casefold() == app_name.casefold()
            ),
            None,
        )
        if match:
            return {"success": True, "launched": app_name, "window": match["address"]}
        time.sleep(0.1)
    return {
        "launch_requested": app_name,
        "desktop_id": key,
        "note": "Launch command accepted; no matching window observed. Do not retry automatically.",
    }


def open_location(location):
    from urllib.parse import urlparse

    if not isinstance(location, str) or not location or len(location) > 2048:
        raise ValueError("Invalid location")
    if urlparse(location).scheme in ("https", "http"):
        target = location
    else:
        target = Path(location).expanduser()
        if str(target).casefold() in ("downloads", "documents", "desktop", "home"):
            target = Path.home() / (
                "" if str(target).lower() == "home" else str(target).title()
            )
        if not target.is_absolute() or not target.exists():
            raise ValueError(
                "Specify an existing absolute file or folder or http(s) URL"
            )
        target = str(target)
    run("xdg-open", target)
    return {"open_requested": target}


def window_state(address, state):
    address = resolve_window(address)
    if state == "fullscreen":
        code = f'hl.dsp.window.fullscreen({{mode="fullscreen",action="toggle",window="address:{address}"}})'
    elif state == "floating":
        code = f'hl.dsp.window.float({{action="toggle",window="address:{address}"}})'
    else:
        raise ValueError("Use fullscreen or floating")
    dispatch(code)
    return next(
        {"window": address, "floating": w["floating"], "fullscreen": w["fullscreen"]}
        for w in hypr("clients")
        if w["address"] == address
    )


def close_window(address):
    address = resolve_window(address)
    dispatch(f'hl.dsp.window.close({{window="address:{address}"}})')
    return {
        "close_requested": address,
        "note": "Application may show its own unsaved-work prompt",
    }


def audio(operation, percent):
    sink = "@DEFAULT_AUDIO_SINK@"
    if operation in ("set", "increase", "decrease"):
        if type(percent) is not int or not 0 <= percent <= 100:
            raise ValueError("Volume must be 0–100 percent")
        value = f"{percent}%" + {"set": "", "increase": "+", "decrease": "-"}[operation]
        run("wpctl", "set-volume", "-l", "1.0", sink, value)
    elif operation in ("mute", "unmute"):
        run("wpctl", "set-mute", sink, "1" if operation == "mute" else "0")
    elif operation != "get":
        raise ValueError("Invalid audio operation")
    return {"volume": run("wpctl", "get-volume", sink).decode().strip()}


def audio_devices():
    return run("wpctl", "status", "-n").decode()[:6000]


def audio_output(device_id):
    if type(device_id) is not int or device_id < 1:
        raise ValueError("Expected numeric audio sink ID from audio_devices")
    if "Audio/Sink" not in run("wpctl", "inspect", str(device_id)).decode():
        raise ValueError("Device is not an audio output sink")
    run("wpctl", "set-default", str(device_id))
    return {
        "default_sink": run("wpctl", "inspect", "@DEFAULT_AUDIO_SINK@").decode()[:500]
    }


def media(operation):
    if operation not in ("play", "pause", "play-pause", "next", "previous", "stop"):
        raise ValueError("Invalid media operation")
    run("playerctl", operation)
    return {"status": run("playerctl", "status").decode().strip()}


def brightness(percent):
    if type(percent) is not int or not 1 <= percent <= 100:
        raise ValueError("Brightness must be 1–100")
    run("brightnessctl", "set", f"{percent}%")
    return {"brightness": run("brightnessctl", "-m").decode().strip()}


def lock():
    run("loginctl", "lock-session")
    return {"lock_requested": True}


def system_info():
    import shutil

    mem = {
        line.split(":")[0]: line.split(":")[1].strip()
        for line in Path("/proc/meminfo").read_text().splitlines()
        if line.startswith(("MemAvailable:", "MemTotal:"))
    }
    free = shutil.disk_usage(Path.home()).free // 2**20
    import time

    def counters():
        return list(
            map(int, Path("/proc/stat").read_text().splitlines()[0].split()[1:9])
        )

    before = counters()
    time.sleep(0.12)
    after = counters()
    delta = [b - a for a, b in zip(before, after)]
    utilization = round(100 * (1 - (delta[3] + delta[4]) / max(1, sum(delta))), 1)
    result = {
        "memory": mem,
        "disk_free_MiB": free,
        "cpu_utilization_percent": utilization,
        "cpu_load": Path("/proc/loadavg").read_text().split()[:3],
    }
    try:
        result["gpu"] = (
            run(
                "nvidia-smi",
                "--query-gpu=memory.free,memory.total,utilization.gpu",
                "--format=csv",
            )
            .decode()
            .strip()
        )
    except (OSError, subprocess.SubprocessError):
        result["gpu"] = "unavailable"
    result["network"] = run("ip", "route", "show", "default").decode().strip()
    result["battery"] = [
        p.read_text().strip()
        for p in Path("/sys/class/power_supply").glob("BAT*/capacity")
    ]
    return result


def arrange_window(address, x, y, width, height):
    address = resolve_window(address)
    if (
        any(type(n) is not int for n in (x, y, width, height))
        or width < 160
        or height < 100
    ):
        raise ValueError("Specify integer logical coordinates and positive window size")
    if not any(
        m["x"] <= x
        and m["y"] <= y
        and x + width <= m["x"] + m["width"] / m["scale"]
        and y + height <= m["y"] + m["height"] / m["scale"]
        for m in hypr("monitors")
    ):
        raise ValueError("Window geometry outside a monitor")
    dispatch(f'hl.dsp.window.float({{action="on",window="address:{address}"}})')
    dispatch(
        f'hl.dsp.window.resize({{x={width},y={height},relative=false,window="address:{address}"}})'
    )
    dispatch(
        f'hl.dsp.window.move({{x={x},y={y},relative=false,window="address:{address}"}})'
    )
    return next(
        {"window": address, "at": w["at"], "size": w["size"]}
        for w in hypr("clients")
        if w["address"] == address
    )
