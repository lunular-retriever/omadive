"""Local OCR and Deixis grounding, with strict coordinate validation."""

import csv
import io
import json
from dataclasses import dataclass
import subprocess

import httpx
from PIL import ImageChops, ImageStat
from localdive.grounding.deixis import build_deixis_prompt
from localdive.providers.openai_compat import vision_message

from dive.desktop import Capture


@dataclass(frozen=True)
class Target:
    x: int
    y: int
    source: str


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
            window=window, timeout_s=1.5, max_elements=200
        )
        candidates = [
            e
            for e in snapshot.elements
            if e.enabled and e.visible and e.name.casefold() == target.casefold()
        ]
        if len(candidates) != 1:
            return None
        x, y = candidates[0].center
        if (
            shot.origin[0] <= x < shot.origin[0] + shot.logical_size[0]
            and shot.origin[1] <= y < shot.origin[1] + shot.logical_size[1]
        ):
            return Target(x, y, "AT-SPI")
    except (ValueError, TypeError, KeyError, OSError):
        return None
    return None


def ocr_target(shot, target):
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
    for row in rows:
        text = row["text"].strip()
        if text.casefold() == target.strip().casefold() and float(row["conf"]) >= 80:
            x = int(row["left"]) + int(row["width"]) // 2
            y = int(row["top"]) + int(row["height"]) // 2
            matches.append(Target(*shot.to_desktop(x, y), "OCR"))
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


def locate(shot: Capture, target: str, *, use_ocr=True):
    if not target.strip() or len(target) > 250:
        raise ValueError("Invalid target description")
    if use_ocr:
        exact = target.strip()
        for suffix in (" label", " button"):
            if exact.lower().endswith(suffix):
                exact = exact[: -len(suffix)].strip()
        found = accessibility_target(shot, exact) or ocr_target(shot, exact)
        if found:
            return found
    image = shot.image.copy()
    image.thumbnail((1280, 1280))
    with httpx.Client(timeout=60, trust_env=False) as client:
        response = client.post(
            "http://127.0.0.1:18284/v1/chat/completions",
            json={
                "model": "deixis-0.8b",
                "messages": [
                    vision_message(build_deixis_prompt(target), image, image_first=True)
                ],
                "max_tokens": 128,
                "temperature": 0,
                "chat_template_kwargs": {"enable_thinking": False},
            },
        )
        response.raise_for_status()
    content = response.json()["choices"][0]["message"]["content"]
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
