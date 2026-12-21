"""Local OCR and Deixis grounding, with strict coordinate validation."""

import csv
import io
import json
import re
from dataclasses import dataclass
import subprocess

import httpx
from PIL import Image, ImageChops, ImageStat
from localdive.grounding.deixis import build_deixis_prompt
from localdive.providers.openai_compat import vision_message

from dive.desktop import Capture, active_capture
from dive.local_http import run_cancellable


@dataclass(frozen=True)
class Target:
    x: int
    y: int
    source: str
    label: str | None = None
    checked: bool | None = None
    expanded: bool | None = None
    role: str | None = None


class _WindowGeometry:
    def client_box(self, window):
        return window.box


def accessibility_target(shot, target):
    if not shot.window or not shot.window.get("pid"):
        return None
    from localdive.a11y.atspi import AtspiSource
    from localdive.perception.windows import Window

    w = shot.window
    try:
        window = Window(
            int(w["address"], 16),
            w.get("title", ""),
            w.get("class", ""),
            w["pid"],
            tuple(w["at"] + w["size"]),
        )
        snapshot = AtspiSource(_WindowGeometry()).snapshot(
            window=window, timeout_s=2, max_elements=400
        )

        def within(element):
            x, y = element.center
            return (shot.origin[0] <= x < shot.origin[0] + shot.logical_size[0]
                    and shot.origin[1] <= y < shot.origin[1] + shot.logical_size[1])

        interactive = [
            e for e in snapshot.elements if e.enabled and e.visible and within(e)
            and e.role != "text" and (e.role != "other" or e.checked is not None or e.expanded is not None)
        ]
        candidates = [e for e in interactive if e.name.casefold() == target.casefold()]
        if not candidates and re.search(r"\b(hamburger|main menu|application menu|menu button|three.line|three horizontal line)\b", target, re.I):
            menu_names = {"more actions", "menu", "main menu", "application menu", "more options"}
            candidates = [e for e in interactive if e.name.casefold() in menu_names]
        if len(candidates) != 1:
            return None
        e = candidates[0]
        return Target(*e.center, "AT-SPI", e.name, e.checked, e.expanded, e.role)
    except (ValueError, TypeError, KeyError, OSError):
        return None
    return None


def ocr_target(shot, target):
    # Tesseract reads small desktop fonts much better after modest scaling.
    # Retain the logical geometry so matched text still maps to desktop pixels.
    if max(shot.image.size) <= 1600:
        image = shot.image.resize((shot.image.width * 2, shot.image.height * 2), Image.Resampling.LANCZOS)
        shot = Capture(image, shot.origin, shot.logical_size, shot.window)
    data = io.BytesIO()
    shot.image.save(data, format="PNG")
    result = subprocess.run(
        ["tesseract", "stdin", "stdout", "-l", "eng", "--psm", "11", "tsv"],
        input=data.getvalue(),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        check=True,
        timeout=12,
    )
    rows = list(csv.DictReader(io.StringIO(result.stdout.decode()), delimiter="\t"))
    matches = []
    words = target.strip().casefold().split()
    if not words:
        return None
    lines = {}
    for row in rows:
        if row["text"].strip():
            key = tuple(row[k] for k in ("block_num", "par_num", "line_num"))
            lines.setdefault(key, []).append(row)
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
            matches.append(Target(*shot.to_desktop((left + right) // 2, (top + bottom) // 2), "OCR", target))
    return matches[0] if len(matches) == 1 else None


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


def locate(shot: Capture, target: str, *, use_ocr=True, cancelled=None):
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
        for label in candidates:
            if cancelled is not None and cancelled.is_set():
                raise RuntimeError("Cancelled")
            found = accessibility_target(shot, label)
            if found:
                return found
        for label in candidates:
            if cancelled is not None and cancelled.is_set():
                raise RuntimeError("Cancelled")
            found = ocr_target(shot, label)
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

    content = run_cancellable(ground, cancelled, 60)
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
    return max(ImageStat.Stat(delta).mean) < 20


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


def inspect_accessibility(w):
    if not w or not w.get('pid'):
        return {'error': 'No active accessible window'}
    from localdive.a11y.atspi import AtspiSource
    from localdive.perception.windows import Window

    window = Window(int(w['address'], 16), w.get('title', ''), w.get('class', ''),
                    w['pid'], tuple(w['at'] + w['size']))
    snapshot = AtspiSource(_WindowGeometry()).snapshot(window=window, timeout_s=2, max_elements=400)
    visible = [e for e in snapshot.elements if e.visible and e.name]
    # Dense settings panels often put toolbars and menus after hundreds of
    # individual sliders. Surface focused/menu/navigation controls first.
    visible.sort(key=lambda e: (
        not e.focused,
        not bool(re.search(r"menu|action|option|preference|setting|style|theme|spectrum", e.name, re.I)),
        e.role == "text",
    ))
    return {'window': w['address'], 'elements': [
        {'role': e.role, 'name': e.name[:180], 'enabled': e.enabled,
         'focused': e.focused, 'checked': e.checked, 'selected': e.selected,
         'expanded': e.expanded, 'bounds': list(e.box)}
        for e in visible[:100]], 'note': snapshot.note,
        'visible_count': len(visible)}



def read_ocr(shot):
    data = io.BytesIO()
    image = active_capture(shot).image
    if max(image.size) <= 1600:
        image = image.resize((image.width * 2, image.height * 2), Image.Resampling.LANCZOS)
    image.save(data, format='PNG')
    result = subprocess.run(['tesseract', 'stdin', 'stdout', '-l', 'eng', '--psm', '11'],
                            input=data.getvalue(), stdout=subprocess.PIPE,
                            stderr=subprocess.PIPE, check=True, timeout=12)
    return result.stdout.decode(errors='replace')[:5000]


def detail_capture(shot, point, radius=140):
    shot = active_capture(shot)
    width, height = shot.image.size
    x = round((point.x - shot.origin[0]) * width / shot.logical_size[0])
    y = round((point.y - shot.origin[1]) * height / shot.logical_size[1])
    left, top = max(0, x-radius), max(0, y-radius)
    right, bottom = min(width, x+radius+1), min(height, y+radius+1)
    origin = shot.to_desktop(left, top)
    size = (round((right-left)*shot.logical_size[0]/width), round((bottom-top)*shot.logical_size[1]/height))
    return Capture(shot.image.crop((left, top, right, bottom)), origin, size, shot.window)


def target_crop(shot, point, radius=100):
    """Local detail around the proposed click, retaining desktop geometry."""
    shot = active_capture(shot)
    width, height = shot.image.size
    x = round((point.x - shot.origin[0]) * width / shot.logical_size[0])
    y = round((point.y - shot.origin[1]) * height / shot.logical_size[1])
    box = (max(0, x-radius), max(0, y-radius), min(width, x+radius+1), min(height, y+radius+1))
    image = shot.image.crop(box)
    return image, (round((x-box[0])*1000/max(1,image.width)), round((y-box[1])*1000/max(1,image.height)))


def nearby_ocr(shot, point, radius=100):
    image, _ = target_crop(shot, point, radius)
    data = io.BytesIO()
    image.save(data, format='PNG')
    try:
        raw = subprocess.run(['tesseract', 'stdin', 'stdout', '-l', 'eng', '--psm', '11'],
                             input=data.getvalue(), stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                             check=True, timeout=5).stdout
        return raw.decode(errors='replace')[:800]
    except (OSError, subprocess.SubprocessError):
        return ''
