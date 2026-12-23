"""Native Hyprland capture and narrow structured operations."""

import io
import os
import json
import re
import subprocess
import time
from contextlib import contextmanager, nullcontext
from concurrent.futures import ThreadPoolExecutor
from contextvars import ContextVar
from dataclasses import dataclass
from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]


_action_cancelled = ContextVar("desktop_action_cancelled", default=None)


@contextmanager
def cancellable(event):
    token = _action_cancelled.set(event)
    try:
        check_cancelled()
        yield
    finally:
        _action_cancelled.reset(token)


def check_cancelled():
    event = _action_cancelled.get()
    if event is not None and event.is_set():
        raise RuntimeError("Cancelled")


def pause(seconds):
    event = _action_cancelled.get()
    if event is None:
        time.sleep(seconds)
    elif event.wait(seconds):
        raise RuntimeError("Cancelled")


def run(*args, timeout=8, input_data=None):
    check_cancelled()
    if _action_cancelled.get() is None:
        return subprocess.run(
            args, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            timeout=timeout, input=input_data,
        ).stdout
    # When a communicate call times out, retrying with input=None can leave
    # an unfinished stdin pipe unwritten. Keep one communication worker for
    # input-bearing commands and kill the child on cancellation or timeout.
    workers = ThreadPoolExecutor(max_workers=1) if input_data is not None else nullcontext()
    with subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                          stdin=subprocess.PIPE if input_data is not None else None) as process, workers as executor:
        receive = executor.submit(process.communicate, input_data).result if executor else process.communicate
        deadline = time.monotonic() + timeout
        try:
            while True:
                check_cancelled()
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise subprocess.TimeoutExpired(args, timeout)
                try:
                    output, error = receive(timeout=min(0.1, remaining))
                    break
                except (subprocess.TimeoutExpired, TimeoutError):
                    continue
        except BaseException:
            process.kill()
            if executor is None:
                process.communicate()
            raise
        if process.returncode:
            raise subprocess.CalledProcessError(process.returncode, args, output, error)
        return output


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


def monitor_geometry(monitor):
    width, height = monitor["width"], monitor["height"]
    if monitor["transform"] % 2:
        width, height = height, width
    return (monitor["x"], monitor["y"], round(width / monitor["scale"]),
            round(height / monitor["scale"]))


def window_key(window):
    if not window:
        return None
    return tuple(window.get(k) for k in ("address", "pid", "class", "title", "at", "size",
                                         "workspace", "monitor", "fullscreen", "hidden"))


def capture(max_side=None, monitor_name=None):
    """Capture a monitor at native resolution unless a caller requests resizing."""
    monitor = next((m for m in hypr("monitors")
                    if m["name"] == monitor_name or (monitor_name is None and m["focused"])), None)
    if monitor is None:
        raise ValueError("Monitor unavailable")
    x, y, width, height = monitor_geometry(monitor)
    active = hypr("activewindow") if monitor_name is None else None
    image = Image.open(io.BytesIO(run("grim", "-t", "ppm", "-o", monitor["name"], "-"))).convert("RGB")
    if max_side:
        image.thumbnail((max_side, max_side))
    current_monitor = next((m for m in hypr("monitors") if m["name"] == monitor["name"]), None)
    if not current_monitor or monitor_geometry_fields(monitor) != monitor_geometry_fields(current_monitor):
        raise RuntimeError("Monitor changed during capture; observe again")
    if active:
        current = hypr("activewindow")
        if window_key(active) != window_key(current):
            raise RuntimeError("Active window changed during capture; observe again")
    if active and active.get("class") == "omarchy-dive":
        active = None
    return Capture(image, (x, y), (width, height), active)


def active_capture(shot):
    """Crop a monitor observation to the visible portion of its active window."""
    if not shot.window:
        return shot
    x, y = shot.window.get("at", shot.origin)
    w, h = shot.window.get("size", shot.logical_size)
    iw, ih = shot.image.size
    lw, lh = shot.logical_size
    left = max(0, round((x - shot.origin[0]) * iw / lw))
    top = max(0, round((y - shot.origin[1]) * ih / lh))
    right = min(iw, round((x + w - shot.origin[0]) * iw / lw))
    bottom = min(ih, round((y + h - shot.origin[1]) * ih / lh))
    if right <= left or bottom <= top:
        raise ValueError("Window is outside the captured monitor")
    if (left, top, right, bottom) == (0, 0, iw, ih):
        return shot
    return pixel_crop(shot, (left, top, right, bottom))


def region_capture(shot, left, top, right, bottom):
    if not (0 <= left < right <= 1000 and 0 <= top < bottom <= 1000):
        raise ValueError("Invalid normalized region")
    shot = active_capture(shot)
    width, height = shot.image.size
    l, t, r, b = left*width//1000, top*height//1000, right*width//1000, bottom*height//1000
    if r <= l or b <= t:
        raise ValueError("Region too small")
    return pixel_crop(shot, (l, t, r, b))


def pixel_crop(shot, box):
    """Map both pixel edges independently, including fractional monitor scales."""
    l, t, r, b = box
    width, height = shot.image.size
    lw, lh = shot.logical_size
    left, top = round(l * lw / width), round(t * lh / height)
    right, bottom = round(r * lw / width), round(b * lh / height)
    if right <= left or bottom <= top:
        raise ValueError("Region too small in logical coordinates")
    return Capture(shot.image.crop(box), (shot.origin[0] + left, shot.origin[1] + top),
                   (right - left, bottom - top), shot.window)


def grounding_region(shot, left, top, right, bottom):
    """Keep enough surrounding native pixels for tiny-control grounding."""
    if not (0 <= left < right <= 1000 and 0 <= top < bottom <= 1000):
        raise ValueError("Invalid normalized region")
    window = active_capture(shot)
    width, height = window.image.size
    def padded(start, end, minimum):
        length = max(end - start, minimum)
        start = max(0, min(1000 - length, (start + end - length) // 2))
        return start, start + length
    left, right = padded(left, right, round(min(200, width) * 1000 / width))
    top, bottom = padded(top, bottom, round(min(120, height) * 1000 / height))
    return region_capture(window, left, top, right, bottom)


def active_image(shot):
    return active_capture(shot).image.copy()


def windows():
    return [
        {k: w.get(k) for k in ("address", "class", "title", "workspace", "at", "size", "pid", "monitor", "floating", "fullscreen", "hidden")}
        for w in hypr("clients")
        if w.get("mapped") and w.get("class") != "omarchy-dive"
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


def check_pointer_target(expected_window):
    # Hover and focus-follows-mouse can change the recipient during move().
    check_cancelled()
    if expected_window is not None and window_key(hypr("activewindow")) != window_key(expected_window):
        raise RuntimeError("Active window changed during pointer motion")


def click(x, y, *, expected_window=None):
    move(x, y)
    check_pointer_target(expected_window)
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
    key = {"enter": "Return", "return": "Return", "escape": "Escape", "tab": "Tab",
           "up": "Up", "down": "Down", "left": "Left", "right": "Right",
           "pageup": "Page_Up", "pagedown": "Page_Down", "home": "Home", "end": "End",
           "backspace": "BackSpace", "delete": "Delete", "menu": "Menu" }.get(parts[-1].casefold(), parts[-1])
    if re.fullmatch(r"f[1-9][0-9]?", key, re.I):
        key = key.upper()
    args += ["-k", key]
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


def drag(x, y, end_x, end_y, *, expected_window=None):
    # Validate both endpoints, then return to the start before holding a button.
    move(end_x, end_y)
    check_pointer_target(expected_window)
    move(x, y)
    check_pointer_target(expected_window)
    pointer("drag", end_x - x, end_y - y)
    return "Dragged pointer"


def visible_window(window, monitors):
    return not window.get("hidden") and any(
        window.get("monitor") == m.get("id") and window["workspace"]["id"] in
        {m["activeWorkspace"]["id"], m.get("specialWorkspace", {}).get("id", 0)}
        for m in monitors
    )


def overlaps(first, second):
    x, y = first["at"]
    w, h = first["size"]
    a, b = second["at"]
    c, d = second["size"]
    return x < a+c and a < x+w and y < b+d and b < y+h


def monitor_geometry_fields(monitor):
    return tuple(monitor.get(k) for k in ("x", "y", "width", "height", "scale", "transform",
                                           "activeWorkspace", "specialWorkspace"))


def capture_window(address, max_side=None):
    address = resolve_window(address)
    items = windows()
    window = next((w for w in items if w["address"] == address), None)
    monitors = hypr("monitors")
    if not window or not visible_window(window, monitors):
        raise ValueError("Window is on an invisible workspace or minimized")
    active = hypr("activewindow")
    monitor = next(m for m in monitors if m["id"] == window["monitor"])
    mx, my, mw, mh = monitor_geometry(monitor)
    x, y = window["at"]
    w, h = window["size"]
    left, top = max(x, mx), max(y, my)
    right, bottom = min(x + w, mx + mw), min(y + h, my + mh)
    if left >= right or top >= bottom:
        raise ValueError("Window is outside the captured monitor")
    width, height = right - left, bottom - top
    geometry = f"{left},{top} {width}x{height}"
    data = run("grim", "-t", "ppm", "-s", str(monitor["scale"]), "-g", geometry, "-")
    shot = Capture(Image.open(io.BytesIO(data)).convert("RGB"), (left, top), (width, height), window)
    current_items = windows()
    current = next((w for w in current_items if w["address"] == address), None)
    current_monitors = hypr("monitors")
    observed_monitor = next((m for m in current_monitors if m["id"] == monitor["id"]), None)
    if (current != window or not observed_monitor or not visible_window(current, current_monitors)
            or monitor_geometry_fields(monitor) != monitor_geometry_fields(observed_monitor)):
        raise RuntimeError("Window or monitor changed during capture; observe again")
    # Hyprland clients does not report a guaranteed stacking order. For an
    # unfocused target, mask intersections with other visible windows rather
    # than misattribute their pixels. Retain the unambiguous visible regions.
    if active.get("address") != address or hypr("activewindow").get("address") != address:
        occluders = [w for w in items + current_items if w["address"] != address
                     and visible_window(w, current_monitors) and overlaps(window, w)]
        if occluders:
            mask = Image.new("L", shot.image.size, 255)
            draw = ImageDraw.Draw(mask)
            sx, sy = shot.origin
            sw, sh = shot.logical_size
            iw, ih = shot.image.size
            for other in occluders:
                x, y = other["at"]
                width, height = other["size"]
                draw.rectangle((round((x-sx)*iw/sw), round((y-sy)*ih/sh),
                                round((x+width-sx)*iw/sw), round((y+height-sy)*ih/sh)), fill=0)
            if not mask.getbbox():
                raise ValueError("Window is occluded by another visible application")
            image = Image.new("RGB", shot.image.size, "#424242")
            image.paste(shot.image, mask=mask)
            shot = Capture(image, shot.origin, shot.logical_size, dict(window, overlap_masked=True))

    if max_side:
        shot.image.thumbnail((max_side, max_side))
    return shot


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
    for _ in range(20):
        if check():
            return
        pause(0.05)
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
    return {"workspace": number, "verified": True}


def focus(address):
    address = resolve_window(address)
    dispatch(f'hl.dsp.focus({{window="address:{address}"}})')
    wait_state(lambda: hypr("activewindow").get("address") == address, "Window focus")
    return {"focused": address, "verified": True}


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
    return {"window": address, "workspace": number, "verified": True}


def application_entries():
    import configparser
    import shlex

    result = {}
    folders = [Path(p) / "applications" for p in os.environ.get(
        "XDG_DATA_DIRS", "/usr/local/share:/usr/share").split(":")]
    folders = list(reversed(folders)) + [Path(os.environ.get(
        "XDG_DATA_HOME", Path.home() / ".local/share")) / "applications"]
    for folder in folders:
        for path in folder.glob("*.desktop"):
            parser = configparser.ConfigParser(interpolation=None, strict=False)
            try:
                parser.read(path, encoding="utf-8")
                entry = parser["Desktop Entry"]
                if entry.get("Hidden", "false").lower() == "true":
                    result.pop(path.name, None)
                    continue
                if entry.get("Type") != "Application" or entry.get("NoDisplay", "false").lower() == "true":
                    continue
                executable = shlex.split(entry.get("Exec", ""))
                result[path.name] = {
                    "name": entry.get("Name", path.stem),
                    "generic": entry.get("GenericName", ""),
                    "class": entry.get("StartupWMClass", ""),
                    "executable": Path(executable[0]).name if executable else "",
                    "exec_args": executable,
                    "browser": "WebBrowser" in entry.get("Categories", "").split(";"),
                    "accepts_url": any(code in entry.get("Exec", "") for code in ("%u", "%U")),
                    "accepts_file": any(code in entry.get("Exec", "") for code in ("%f", "%F", "%u", "%U")),
                    "mime_types": entry.get("MimeType", "").split(";"),
                }
            except (configparser.Error, KeyError, UnicodeError, ValueError):
                continue
    return result


def applications():
    return {key: entry["name"] for key, entry in application_entries().items()}


def application_aliases(key, entry):
    return {value.casefold() for value in (key, key.removesuffix(".desktop"),
            entry["name"], entry["generic"], entry["class"], entry["executable"]) if value}


def resolve_application(name):
    query = name.strip().casefold()
    if not query:
        raise ValueError("Application name required")
    entries = application_entries()
    exact = [key for key, entry in entries.items() if query in application_aliases(key, entry)]
    # Prefer the visible application name to a generic category.
    named = [key for key in exact if entries[key]["name"].casefold() == query]
    matches = named or exact or [key for key, entry in entries.items()
                                if any(query in alias for alias in application_aliases(key, entry))]
    if len(matches) != 1:
        raise ValueError("Application missing or ambiguous; inspect installed applications")
    key = matches[0]
    return key, entries[key]


def launch(desktop_id):
    if not isinstance(desktop_id, str):
        raise ValueError("Application name required")
    try:
        key, entry = resolve_application(desktop_id)
    except ValueError as exc:
        try:
            address = resolve_window(desktop_id)
        except ValueError:
            raise exc
        focused = focus(address)
        return {"success": True, "launched": desktop_id, "window": address,
                "workspace": current_workspace(), "verified": focused["verified"], "already_satisfied": True}
    app_name = entry["name"]
    identifier = key.removesuffix(".desktop")
    aliases = application_aliases(key, entry)

    def matching_window():
        matches = [w for w in windows() if w["class"].casefold() in aliases
                   or w["title"].casefold() == app_name.casefold()]
        active = hypr("activewindow").get("address")
        return next((w for w in matches if w["address"] == active), matches[0] if matches else None)

    existing = matching_window()
    if existing:
        if hypr("activewindow").get("address") != existing["address"]:
            focus(existing["address"])
        return {"success": True, "launched": app_name, "window": existing["address"],
                "workspace": current_workspace(), "verified": True, "already_satisfied": True}
    try:
        # Desktop applications are long-lived; never wait for their process to
        # exit as if it were a short-lived IPC command.
        check_cancelled()
        subprocess.Popen(
            ["gtk-launch", identifier],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        )
    except OSError as exc:
        raise RuntimeError(f"Could not launch {app_name}: {exc}") from exc
    for _ in range(50):
        match = matching_window()
        if match:
            if hypr("activewindow").get("address") != match["address"]:
                focus(match["address"])
            return {"success": True, "launched": app_name, "window": match["address"],
                    "workspace": current_workspace(), "verified": True}
        pause(0.1)
    return {
        "launch_requested": app_name,
        "desktop_id": key,
        "verified": False,
        "note": "Launch command accepted; no matching window observed. Inspect windows before retrying.",
    }


def observed_locations(snapshot=None, addresses=None):
    """Exact local paths from supported, uniquely associated application windows.

    Folio follows navigation with its cwd. Papers keeps the displayed PDF open.
    Ambiguous multi-window processes and multiple PDFs are deliberately omitted.
    """
    snapshot = windows() if snapshot is None else snapshot
    result = []
    for window in snapshot:
        check_cancelled()
        if addresses is not None and window['address'] not in addresses:
            continue
        app = window['class'].casefold()
        if app not in {'folio', 'org.gnome.papers'}:
            continue
        pid = window.get('pid')
        if not isinstance(pid, int) or pid <= 0 or sum(w.get('pid') == pid for w in snapshot) != 1:
            continue
        proc = Path('/proc') / str(pid)
        try:
            if proc.stat().st_uid != os.getuid() or Path(os.readlink(proc / 'exe')).name != ('folio' if app == 'folio' else 'papers'):
                continue
            if app == 'folio':
                path = Path(os.readlink(proc / 'cwd'))
                # The title corroborates the active folder (including split panes).
                if not path.is_dir() or window['title'] != path.name:
                    continue
                kind = 'directory'
            else:
                paths = set()
                for index, fd in enumerate((proc / 'fd').iterdir()):
                    if index >= 512:
                        break
                    try:
                        path = Path(os.readlink(fd))
                    except OSError:
                        continue
                    if path.is_absolute() and path.suffix.casefold() == '.pdf' and path.is_file():
                        paths.add(path)
                else:
                    if len(paths) == 1:
                        path = paths.pop()
                        if path.name.casefold() in window['title'].casefold():
                            kind = 'file'
                        else:
                            continue
                    else:
                        continue
                    result.append(dict(window, location=str(path.resolve()), kind=kind))
                continue
            result.append(dict(window, location=str(path.resolve()), kind=kind))
        except (OSError, ValueError):
            continue
    return result


def open_documents():
    return [{key: window[key] for key in ('address', 'class', 'workspace', 'location', 'kind')}
            for window in observed_locations()]


def location_application(location, application=None):
    path = Path(location)
    mime = 'inode/directory' if path.is_dir() else run('xdg-mime', 'query', 'filetype', str(path), timeout=3).decode().strip()
    if not mime or mime in {'application/x-desktop', 'application/x-executable', 'application/x-pie-executable', 'application/x-shellscript', 'application/x-ms-dos-executable'} or path.suffix.casefold() == '.desktop':
        raise ValueError('Specify an ordinary document or directory')
    identifier = application or run('xdg-mime', 'query', 'default', mime, timeout=2).decode().strip()
    key, entry = resolve_application(identifier)
    if not entry['accepts_file'] or (application and mime not in entry['mime_types']):
        raise ValueError('The installed application does not declare support for this file type')
    return key, entry


def location_windows(location, application=None, snapshot=None):
    target = str(Path(location).expanduser().resolve())
    aliases = None
    if application:
        key, entry = resolve_application(application)
        aliases = application_aliases(key, entry)
    snapshot = windows() if snapshot is None else snapshot
    addresses = {w['address'] for w in snapshot if aliases is None or w['class'].casefold() in aliases}
    return [w for w in observed_locations(snapshot, addresses) if w['location'] == target]


def open_location(location, application=None):
    from urllib.parse import urlparse

    if not isinstance(location, str) or not location or len(location) > 2048:
        raise ValueError("Invalid location")
    url = urlparse(location)
    internal_settings = location in {"about:preferences", "chrome://settings", "edge://settings"}
    remote = (url.scheme in ("https", "http") and url.hostname) or (application and internal_settings)
    if remote:
        target = location
    else:
        path = Path(location).expanduser()
        if str(path).casefold() in ("downloads", "documents", "desktop", "home"):
            path = Path.home() / ("" if str(path).lower() == "home" else str(path).title())
        if not path.is_absolute() or not (path.is_dir() or path.is_file()):
            raise ValueError("Specify an existing absolute file or folder or http(s) URL")
        target = str(path.resolve())
        key, entry = location_application(target, application)
        existing = location_windows(target, key)
        if existing:
            active = hypr('activewindow').get('address')
            match = next((w for w in existing if w['address'] == active), existing[0])
            if match['address'] != active:
                focus(match['address'])
            return {"opened": target, "window": match['address'], "workspace": match['workspace']['id'],
                    "verified": True, "already_satisfied": True}
    before = {w["address"]: w["title"] for w in windows()}
    command = ["xdg-open", target]
    if not remote:
        command = ['gtk-launch', key.removesuffix('.desktop'), target]
    elif application:
        key, entry = resolve_application(application)
        if not entry['browser'] or not entry['accepts_url']:
            raise ValueError('Named application must be an installed web browser accepting URLs')
        if internal_settings:
            argv = entry['exec_args']
            if not any(arg in {'%u', '%U'} for arg in argv) or any('%' in arg and arg not in {'%u', '%U'} for arg in argv):
                raise ValueError('Browser entry cannot accept an internal settings URI directly')
            command = [target if arg in {'%u', '%U'} else arg for arg in argv]
        else:
            command = ['gtk-launch', key.removesuffix('.desktop'), target]
    check_cancelled()
    process = subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                               stderr=subprocess.DEVNULL, start_new_session=True)
    workspace_id = current_workspace()
    observed = None
    for _ in range(50):
        if not remote:
            matches = location_windows(target, key)
            if matches:
                match = next((w for w in matches if w['address'] not in before), matches[0])
                return {'opened': target, 'window': match['address'], 'title': match['title'],
                        'workspace': match['workspace']['id'], 'verified': True}
        active = hypr('activewindow')
        title = active.get('title', '').casefold()
        if active.get('class') != 'omarchy-dive' and active.get('address'):
            if active['address'] not in before or before[active['address']] != active.get('title'):
                observed = {'window': active['address'], 'title': active.get('title'), 'workspace': active['workspace']['id']}
                if not remote or (internal_settings and active.get('class', '').casefold() in application_aliases(key, entry) and re.match(r'^settings(?:$|\s*[-—])', title)):
                    # Allow supported location observation time to settle.
                    if remote or key not in {'folio.desktop', 'org.gnome.Papers.desktop'}:
                        break
            if remote and not internal_settings and url.hostname.casefold() in title and (not application or active.get('class', '').casefold() in application_aliases(key, entry)):
                return {'opened': target, 'window': active['address'], 'title': active['title'],
                        'workspace': active['workspace']['id'], 'verified': True}
        if process.poll() not in (None, 0):
            raise RuntimeError('Application failed to open location')
        pause(.1)
    return {'open_requested': target, 'workspace_at_launch': workspace_id, 'verified': False,
            'observed': observed, 'note': 'Requested opening; verify the exact document or page in the resulting window.'}


def window_state(address, state):
    address = resolve_window(address)
    def observe():
        return next(w for w in hypr("clients") if w["address"] == address)
    before = observe()
    if state in {"fullscreen", "normal", "toggle_fullscreen"}:
        key = "fullscreen"
        desired = state == "fullscreen" or (state == "toggle_fullscreen" and not before[key])
        command = f'hl.dsp.window.fullscreen({{mode="fullscreen",action="toggle",window="address:{address}"}})'
    elif state in {"floating", "tiled", "toggle_floating"}:
        key = "floating"
        desired = state == "floating" or (state == "toggle_floating" and not before[key])
        command = f'hl.dsp.window.float({{action="toggle",window="address:{address}"}})'
    else:
        raise ValueError("Use fullscreen, normal, floating, tiled or explicit toggle_fullscreen/toggle_floating")
    delivered = bool(before[key]) != desired
    if delivered:
        dispatch(command)
        wait_state(lambda: bool(observe()[key]) == desired, "Window state change")
    after = observe()
    return {"window": address, "floating": after["floating"], "fullscreen": after["fullscreen"],
            "verified": bool(after[key]) == desired, "input_delivered": delivered, "already_satisfied": not delivered}


def close_window(address, *, expected_window=None):
    if expected_window is None:
        address = resolve_window(address)
    else:
        current = next((w for w in windows() if w["address"] == address), None)
        if window_key(current) != window_key(expected_window):
            return {"error": "Window changed before close"}
    dispatch(f'hl.dsp.window.close({{window="address:{address}"}})')
    try:
        wait_state(lambda: not any(w["address"] == address for w in windows()), "Window close")
        return {"closed": address, "verified": True}
    except RuntimeError:
        check_cancelled()
        return {"close_requested": address, "verified": False,
                "note": "Window remains open; application may show an unsaved-work prompt."}


def audio(operation, percent):
    sink = "@DEFAULT_AUDIO_SINK@"
    def observe():
        return run("wpctl", "get-volume", sink).decode().strip()
    if operation == "get":
        return {"volume": observe()}
    if operation in ("set", "increase", "decrease"):
        if type(percent) is not int or not 0 <= percent <= 100:
            raise ValueError("Volume must be 0–100 percent")
        before = observe()
        if operation == "set" and abs(float(before.split()[1]) - percent/100) < .006:
            return {"volume": before, "verified": True, "already_satisfied": True, "input_delivered": False}
        value = f"{percent}%" + {"set": "", "increase": "+", "decrease": "-"}[operation]
        run("wpctl", "set-volume", "-l", "1.0", sink, value)
        after = observe()
        verified = abs(float(after.split()[1]) - percent/100) < .006 if operation == "set" else after != before
    elif operation in ("mute", "unmute"):
        before = observe()
        desired = operation == "mute"
        if ("MUTED" in before) == desired:
            return {"volume": before, "verified": True, "already_satisfied": True, "input_delivered": False}
        run("wpctl", "set-mute", sink, "1" if desired else "0")
        after = observe()
        verified = ("MUTED" in after) == desired
    else:
        raise ValueError("Invalid audio operation")
    return {"volume": after, "verified": verified, "input_delivered": True}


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


def media_players():
    try:
        names = run("playerctl", "--list-all").decode().splitlines()
    except subprocess.CalledProcessError:
        return []
    players = []
    for name in names:
        try:
            status = run("playerctl", "--player", name, "status").decode().strip()
        except subprocess.CalledProcessError:
            continue
        players.append({"player": name, "status": status})
    return players


def resolve_player(player):
    players = media_players()
    query = player.casefold().strip()
    if query in {"", "current"}:
        matches = players
    else:
        def normalized(value):
            return re.sub(r"[^a-z0-9]", "", value.casefold())
        query = normalized(query)
        aliases = {query}
        if query in {"tidal", "tidalhifi"}:
            aliases.update({"tidal", "tidalhifi", "tidaluna"})
        matches = [p for p in players if normalized(p["player"].split(".")[0]) in aliases
                   or normalized(p["player"]) in aliases]
    if len(matches) != 1:
        raise ValueError("Intended media player unavailable or ambiguous; inspect media_players, launch the intended app if needed, or use visual fallback")
    return matches[0]


def discover_player(player, operation):
    try:
        return resolve_player(player)
    except ValueError:
        if operation != "play" or player.casefold().strip() in {"", "current"}:
            raise
        # Resolve installed entries before launching anything. No browser guess.
        launch(player)
        for _ in range(30):
            try:
                return resolve_player(player)
            except ValueError:
                pause(.2)
        raise ValueError("Opened the intended app, but its media player is unavailable; inspect the application")


def media(operation, player="current"):
    if operation not in ("play", "pause", "play-pause", "next", "previous", "stop"):
        raise ValueError("Invalid media operation")
    selected = discover_player(player, operation)
    name, before = selected["player"], selected["status"]
    desired = {"play": "Playing", "pause": "Paused", "stop": "Stopped"}.get(operation)
    if operation == "play-pause":
        desired = "Paused" if before == "Playing" else "Playing"
        operation = "pause" if before == "Playing" else "play"
    if before == desired or (operation == "pause" and before == "Stopped"):
        return {"player": name, "status": before, "verified": True, "already_satisfied": True, "input_delivered": False}
    run("playerctl", "--player", name, operation)
    status = before
    for _ in range(20):
        status = run("playerctl", "--player", name, "status").decode().strip()
        if desired is not None and status == desired:
            if desired == "Playing":
                pause(.6)
                status = run("playerctl", "--player", name, "status").decode().strip()
                if status != desired:
                    continue
            return {"player": name, "status": status, "verified": True, "input_delivered": True}
        pause(0.15)
    return {"player": name, "status": status, "verified": False, "input_delivered": True,
            "note": "Media command delivered; desired playback change not verified. Observe player before acting again."}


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
