"""Local OCR and Deixis grounding, with strict coordinate validation."""

import csv
import io
import json
import re
from dataclasses import dataclass
import subprocess
import time

import httpx
from PIL import Image, ImageChops, ImageStat
from localdive.grounding.deixis import build_deixis_prompt
from localdive.providers.openai_compat import vision_message

from dive.desktop import Capture, active_capture, pixel_crop, run, cancellable
from dive.local_http import run_cancellable
from dive.observation import derived, window_key


@dataclass(frozen=True)
class Target:
    x: int
    y: int
    source: str
    label: str | None = None
    checked: bool | None = None
    expanded: bool | None = None
    role: str | None = None
    bounds: tuple[int, int, int, int] | None = None


class _WindowGeometry:
    def client_box(self, window):
        return window.box


def physical_control(element, elements):
    """Resolve a named stateful row to its unique physical child control."""
    if element.role not in {"checkbox", "switch", "radio"} or element.checked is None:
        return element
    x, y, w, h = element.box
    children = {c.box: c for c in elements if c.enabled and c.visible and not c.name
                and c.checked is not None and min(c.box[2:]) > 0
                and c.role in {"checkbox", "switch", "radio"}
                and c.box != element.box and x <= c.box[0] and y <= c.box[1]
                and c.box[0] + c.box[2] <= x + w and c.box[1] + c.box[3] <= y + h}
    # Some Qt rows keep a stale checked flag while the physical child updates.
    # The unique actual control supplies both hit geometry and checked state.
    return next(iter(children.values())) if len(children) == 1 else element if not children else None


def accessibility_target(shot, target, *, alternatives=(), fresh=False):
    if not shot.window or not shot.window.get("pid"):
        return None
    try:
        snapshot = accessibility_snapshot(shot.window, fresh=fresh)

        def within(element):
            x, y = element.center
            return (shot.origin[0] <= x < shot.origin[0] + shot.logical_size[0]
                    and shot.origin[1] <= y < shot.origin[1] + shot.logical_size[1])

        interactive = [
            e for e in snapshot.elements if e.enabled and e.visible
            and min(e.box[2:]) > 0 and e.role != "text"
            and (e.role != "other" or e.checked is not None or e.expanded is not None)
        ]
        for target in (target, *alternatives):
            candidates = [e for e in interactive if e.name.casefold() == target.casefold()
                          and (within(e) or e.role in {"checkbox", "switch", "radio"})]
            if not candidates:
                candidates = [e for e in interactive if within(e) and getattr(e, "description", "").casefold() == target.casefold()]
            # A description often includes the control role or abbreviates a long
            # accessibility label. Only use ordered, complete words for a unique
            # stateful control; generic single-word guesses remain ambiguous.
            if not candidates:
                words = re.findall(r"\w+", target.casefold())
                words = [word for word in words if word not in {"the", "switch", "checkbox", "toggle"}]
                if len(words) >= 3:
                    pattern = r"\b" + r"\b.*\b".join(map(re.escape, words)) + r"\b"
                    candidates = [e for e in interactive if e.role in {"checkbox", "switch", "radio"}
                                  and e.checked is not None and re.search(pattern, e.name.casefold())]
            menu_description = re.fullmatch(
                r"(?:open\s+|show\s+)?(?:the\s+)?(?:(?:firefox|browser|app|window)\s+)?"
                r"(?:hamburger(?:\s+menu)?|main menu|application menu|menu button|three.line|three horizontal line)"
                r"(?:\s+(?:menu|button|icon))?(?:\s+(?:at|in|on|near)\b.*)?", target, re.I)
            if not candidates and menu_description:
                menu_names = {"more actions", "menu", "main menu", "application menu", "more options"}
                candidates = [e for e in interactive if within(e) and (
                    e.name.casefold() in menu_names or (e.role == "button" and re.search(
                        r"\b(?:open|show)\s+(?:the\s+)?(?:application|main)\s+menu\b", getattr(e, "description", ""), re.I)))]
            # Some toolkits expose the same visible object through multiple tree
            # paths. Identical name, geometry and state are one physical target.
            candidates = list({(e.name, e.role, e.box, e.checked, e.expanded): e for e in candidates}.values())
            if len(candidates) != 1:
                continue
            e = candidates[0]
            control = physical_control(e, interactive)
            if control is None or not within(control):
                continue
            return Target(*control.center, "AT-SPI", e.name, control.checked, e.expanded, e.role, control.box)
        return None
    except (ValueError, TypeError, KeyError, OSError):
        return None
    return None


def run_ocr(image, *, tsv=False, cancelled=None, timeout=12):
    data = io.BytesIO()
    image.save(data, format="PNG")
    args = ["tesseract", "stdin", "stdout", "-l", "eng", "--psm", "11"]
    if tsv:
        args.append("tsv")
    with cancellable(cancelled):
        return run(*args, input_data=data.getvalue(), timeout=timeout).decode(errors="replace")


def ocr_target(shot, target, cancelled=None, *, alternatives=()):
    rows = ocr_rows(shot.image, cancelled, timeout=3)
    # OCR boxes use the resolution passed to Tesseract.
    scale = 2 if max(shot.image.size) <= 1600 else 1

    lines = {}
    for row in rows:
        if row["text"].strip():
            key = tuple(row[k] for k in ("block_num", "par_num", "line_num"))
            lines.setdefault(key, []).append(row)
    for target in (target, *alternatives):
        matches = []
        words = target.strip().casefold().split()
        if not words:
            continue
        for line in lines.values():
            for i in range(len(line) - len(words) + 1):
                segment = line[i:i + len(words)]
                if [r["text"].strip().casefold() for r in segment] != words:
                    continue
                if any(float(r["conf"]) < 80 for r in segment):
                    continue
                left = min(int(r["left"]) for r in segment)
                top = min(int(r["top"]) for r in segment)
                right = max(int(r["left"]) + int(r["width"]) for r in segment)
                bottom = max(int(r["top"]) + int(r["height"]) for r in segment)
                matches.append(Target(*shot.to_desktop((left + right) // (2 * scale), (top + bottom) // (2 * scale)), "OCR", target))
        if len(matches) == 1:
            return matches[0]

    return None

def parse_point(shot, result):
    if not isinstance(result, dict) or result.get("not_found") is True:
        return None
    if set(result) != {"x", "y"}:
        return None
    x, y = result["x"], result["y"]
    if (
        type(x) is not int
        or type(y) is not int
        or not (0 <= x <= 1000 and 0 <= y <= 1000)
    ):
        return None
    width, height = shot.image.size
    return Target(
        *shot.to_desktop(
            min(width - 1, round(x * width / 1000)),
            min(height - 1, round(y * height / 1000)),
        ),
        "Deixis",
    )


def locate(shot: Capture, target: str, *, use_ocr=True, cancelled=None, timing=None):
    if not target.strip() or len(target) > 250:
        raise ValueError("Invalid target description")
    shot = active_capture(shot)
    if use_ocr:
        exact = target.strip()
        # Models commonly add a control role and location to an otherwise
        # exact label. Only strip standard role suffixes, never guess a label
        # from arbitrary descriptions such as "the button below Settings".
        match = re.fullmatch(
            r"(?:the )?(.+?)\s+(?:button|label|checkbox|switch|toggle(?:/control)?|control|menu item|tab)(?:\s+(?:at|in|on|near|of)\b.*)?",
            exact, re.I,
        )
        candidates = [exact]
        if match:
            candidates.append(match.group(1).strip("\"' "))
        menu_item = re.fullmatch(r"(?:the )?(.+?)\s+(?:in|from)\s+(?:the\s+)?"
                                 r"(?:hamburger|main|application|open|browser)\s+menu", exact, re.I)
        if menu_item:
            candidates.append(menu_item.group(1).strip("\"' "))
        if cancelled is not None and cancelled.is_set():
            raise RuntimeError("Cancelled")
        started = time.monotonic()
        found = accessibility_target(shot, candidates[0], alternatives=candidates[1:])
        if timing:
            timing("accessibility", duration=round(time.monotonic() - started, 3), matched=bool(found))
        if found:
            return found
        # A text label beside an unlabeled switch need not be clickable.
        if not re.search(r"\b(switch|checkbox|toggle|radio button)\b", exact, re.I):
            if cancelled is not None and cancelled.is_set():
                raise RuntimeError("Cancelled")
            started = time.monotonic()
            try:
                found = ocr_target(shot, candidates[0], cancelled, alternatives=candidates[1:])
            except subprocess.TimeoutExpired:
                # OCR is optional for localization. Continue to visual grounding
                # when a local OCR worker is slow, preserving cancellation.
                found = None
                if timing:
                    timing("ocr_timeout")
            if timing:
                timing("ocr", duration=round(time.monotonic() - started, 3), matched=bool(found))
            if found:
                return found
    image = shot.image.copy()
    image.thumbnail((1280, 1280))
    async def ground():
        async with httpx.AsyncClient(timeout=60, trust_env=False) as client:
            response = await client.post(
                "http://127.0.0.1:18284/v1/chat/completions",
                json={
                    "model": "deixis-0.8b",
                    "messages": [vision_message(build_deixis_prompt(target), image, image_first=True)],
                    "max_tokens": 128,
                    "temperature": 0,
                    "chat_template_kwargs": {"enable_thinking": False},
                },
            )
            response.raise_for_status()
            return response.json()["choices"][0]["message"]["content"]

    started = time.monotonic()
    content = run_cancellable(ground, cancelled, 60)
    if timing:
        timing("deixis", duration=round(time.monotonic() - started, 3))
    try:
        return parse_point(shot, json.loads(content))
    except (ValueError, TypeError):
        return None


def target_unchanged(before, after, point):
    if (
        before.origin != after.origin
        or before.logical_size != after.logical_size
        or before.image.size != after.image.size
    ):
        return False
    width, height = before.image.size
    x = round((point.x - before.origin[0]) * width / before.logical_size[0])
    y = round((point.y - before.origin[1]) * height / before.logical_size[1])
    box = (max(0, x - 28), max(0, y - 18), min(width, x + 28), min(height, y + 18))
    if box[2] <= box[0] or box[3] <= box[1]:
        return False
    delta = ImageChops.difference(before.image.crop(box), after.image.crop(box))
    # A small switch may move only a few pixels in a much larger crop. The
    # maximum per-pixel channel difference detects a concentrated change.
    # Ignore tiny antialiasing fluctuations, but reject meaningful changes
    # even when the average over the surrounding panel is low.
    significant = delta.convert("L").point(lambda v: 255 if v >= 32 else 0)
    return max(ImageStat.Stat(delta).mean) < 10 and significant.histogram()[255] < 24


def sensitive_focused_field(w):
    """Inspect focused accessibility labels without taking a screenshot or returning values."""
    from localdive.a11y.atspi import AtspiSource
    from localdive.perception.windows import Window
    import re

    try:
        window = Window(
            int(w["address"], 16),
            w.get("title", ""),
            w.get("class", ""),
            w["pid"],
            tuple(w["at"] + w["size"]),
        )
        snapshot = AtspiSource(_WindowGeometry()).snapshot(
            window=window, timeout_s=1.5, max_elements=200
        )
        return any(
            e.focused
            and re.search(
                r"password|passwort|credential|secret|security code|pin code|credit card",
                e.name + " " + e.description,
                re.I,
            )
            for e in snapshot.elements
        )
    except (ValueError, TypeError, KeyError, OSError):
        return False


def accessibility_snapshot(window, *, fresh=False):
    from localdive.a11y.atspi import AtspiSource
    from localdive.perception.windows import Window

    def read():
        desktop_window = Window(int(window['address'], 16), window.get('title', ''), window.get('class', ''),
                                window['pid'], tuple(window['at'] + window['size']))
        return AtspiSource(_WindowGeometry()).snapshot(window=desktop_window, timeout_s=2, max_elements=400)

    return read() if fresh else derived("accessibility", window_key(window), read)


def inspect_accessibility(w):
    if not w or not w.get('pid'):
        return {'error': 'No active accessible window'}
    snapshot = accessibility_snapshot(w)
    visible = [e for e in snapshot.elements if e.visible and e.name]
    # Dense settings panels often put toolbars and menus after hundreds of
    # individual sliders. Surface focused/menu/navigation controls first.
    visible.sort(key=lambda e: (
        not e.focused,
        not bool(re.search(r"menu|action|option|preference|setting|style|theme|spectrum", e.name, re.I)),
        e.role == "text",
    ))
    elements = []
    for e in visible[:100]:
        control = physical_control(e, snapshot.elements)
        elements.append({'role': e.role, 'name': e.name[:180], 'enabled': e.enabled,
                         'focused': e.focused, 'checked': control.checked if control else None,
                         'selected': e.selected, 'expanded': e.expanded,
                         'bounds': list(control.box if control else e.box)})
        description = getattr(e, "description", "")
        if e.role != "text" and description:
            elements[-1]['description'] = description[:180]
    return {'window': w['address'], 'elements': elements, 'note': snapshot.note,
            'visible_count': len(visible)}



def ocr_rows(image, cancelled, *, timeout):
    def read():
        pixels = image
        if max(pixels.size) <= 1600:
            pixels = pixels.resize((pixels.width * 2, pixels.height * 2), Image.Resampling.LANCZOS)
        raw = run_ocr(pixels, tsv=True, cancelled=cancelled, timeout=timeout)
        return list(csv.DictReader(io.StringIO(raw), delimiter="\t"))

    return derived("ocr", image, read)


def read_ocr(shot, cancelled=None):
    rows = ocr_rows(active_capture(shot).image, cancelled, timeout=12)
    lines = {}
    for row in rows:
        if row["text"].strip():
            key = tuple(row[k] for k in ("block_num", "par_num", "line_num"))
            lines.setdefault(key, []).append(row["text"])
    return "\n".join(" ".join(line) for line in lines.values())[:5000]


def detail_capture(shot, point, radius=140):
    shot = active_capture(shot)
    width, height = shot.image.size
    x = round((point.x - shot.origin[0]) * width / shot.logical_size[0])
    y = round((point.y - shot.origin[1]) * height / shot.logical_size[1])
    left, top = max(0, x-radius), max(0, y-radius)
    right, bottom = min(width, x+radius+1), min(height, y+radius+1)
    return pixel_crop(shot, (left, top, right, bottom))


def target_crop(shot, point, radius=100):
    """Local detail around the proposed click, retaining desktop geometry."""
    shot = active_capture(shot)
    width, height = shot.image.size
    x = round((point.x - shot.origin[0]) * width / shot.logical_size[0])
    y = round((point.y - shot.origin[1]) * height / shot.logical_size[1])
    box = (max(0, x-radius), max(0, y-radius), min(width, x+radius+1), min(height, y+radius+1))
    image = shot.image.crop(box)
    return image, (round((x-box[0])*1000/max(1,image.width)), round((y-box[1])*1000/max(1,image.height)))


def nearby_ocr(shot, point, radius=100, cancelled=None):
    image, _ = target_crop(shot, point, radius)
    try:
        return run_ocr(image, cancelled=cancelled, timeout=5)[:800]
    except (OSError, subprocess.SubprocessError):
        return ''
