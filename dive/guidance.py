"""Ephemeral guided-session state and cheap, scoped visual observations."""

from dataclasses import dataclass, field
import re
import os
import hashlib

from PIL import Image, ImageChops, ImageDraw

from dive import desktop
from dive.authorization import HIGH_CONSEQUENCE_CONTEXT


def requested(text):
    return bool(re.search(r'\b(?:walk me through|guide me through|guide me step by step|help me (?:configure|set up|enable|disable|change)|step[- ]by[- ]step|where (?:do|can) i (?:enable|disable|change|find)|show me where|locate)\b', text, re.I))


@dataclass
class Observation:
    key: tuple
    image: Image.Image
    mask: Image.Image
    controls: bytes | None = None

    def differs(self, other):
        if self.key != other.key:
            return True
        if self.controls is not None and other.controls is not None and self.controls != other.controls:
            return True
        difference = ImageChops.difference(self.image, other.image)
        difference = ImageChops.multiply(difference, ImageChops.multiply(self.mask, other.mask))
        # Small but localized changes (e.g. a checkbox) can be meaningful.
        return sum(difference.histogram()[25:]) >= 12


@dataclass
class GuidedSession:
    objective: str
    window: dict
    other_windows: frozenset = field(default_factory=frozenset)
    parent: dict | None = None
    status: str = 'Starting'
    instruction: str = ''
    expected: str = ''
    completion: str = ''
    uncertainty: str = ''
    completed: list = field(default_factory=list)
    directives: list = field(default_factory=list)
    target: object = None
    bubble_bounds: tuple | None = None
    last_highlighted_control: str = ""
    last_target_window: str = ""
    baseline: Observation | None = None
    candidate: Observation | None = None
    next_sample: float = 0
    revision: tuple = (-1, -1)
    native_baseline: Observation | None = None
    last_composited: float = 0
    idle_samples: int = 0

    @classmethod
    def from_activation(cls, objective, window, windows):
        others = [w for w in windows if w["address"] != window["address"]]
        # A floating welcome/settings dialog may have a different app class
        # from its unique same-process document window (e.g. LibreOffice).
        parents = [w for w in others if window.get("floating") and window.get("pid")
                   and w.get("pid") == window["pid"]
                   and w.get("workspace", {}).get("id") == window.get("workspace", {}).get("id")]
        parent = parents[0] if len(parents) == 1 else None
        return cls(objective, window, frozenset(w["address"] for w in others), parent)

    def relevant(self, window):
        if not window or not window.get("address") or HIGH_CONSEQUENCE_CONTEXT.search((window.get("class") or "") + " " + (window.get("title") or "")):
            return False
        if window.get("workspace", {}).get("id") != self.window.get("workspace", {}).get("id"):
            return False
        if self.window.get("pid") and window.get("pid") != self.window["pid"]:
            return False
        parent = self.parent or {}
        if window.get("address") in {self.window["address"], parent.get("address")}:
            return True
        return bool(self.window.get("pid") and window.get("address") not in self.other_windows
                    and (window.get("class") in {self.window.get("class"), parent.get("class")}
                         or window.get("floating")))

    def observe(self, sample):
        if self.baseline is None:
            self.baseline = sample
        if not sample.differs(self.baseline):
            self.candidate = None
            return False
        if self.candidate is None or sample.differs(self.candidate):
            self.candidate = sample
            return False
        self.candidate = None
        self.baseline = sample
        return True

    def context(self):
        return dict(objective=self.objective, instruction=self.instruction,
                    expected=self.expected, completion=self.completion,
                    uncertainty=self.uncertainty, completed=self.completed[-8:], directives=self.directives[-8:],
                    last_highlighted_control=self.last_highlighted_control)


def sample(session, target=None, capture=None):
    """Only capture the currently focused, explicitly scoped window."""
    active = desktop.hypr('activewindow')
    if not session.relevant(active):
        return None
    shot = capture(active['address']) if capture else desktop.capture_window(active['address'])
    if desktop.hypr('activewindow').get('address') != active['address']:
        return None
    observation = fingerprint(shot, clean=True) if capture else fingerprint(shot, target, session.bubble_bounds)
    if target and target.source == "AT-SPI":
        from dive.grounding import inspect_accessibility
        try:
            elements = inspect_accessibility(active).get("elements", [])
            states = [(e["role"], e["checked"], e["selected"], e["expanded"], e["enabled"])
                      for e in elements if e["name"] == target.label]
            if states:
                observation.controls = hashlib.sha256(repr(states).encode()).digest()
        except (ValueError, RuntimeError, OSError):
            pass
    return observation


def fingerprint(shot, target=None, bubble_bounds=None, *, clean=False):
    image = shot.image.convert('L').resize((256, 192))
    mask = Image.new('L', image.size, 255)
    draw = ImageDraw.Draw(mask)
    x, y = shot.origin
    w, h = shot.logical_size

    def exclude(left, top, width, height):
        draw.rectangle(((left-x)*256/w, (top-y)*192/h,
                        (left+width-x)*256/w, (top+height-y)*192/h), fill=0)

    # Ignore our own surface and marker, including their disappearance.
    for window in desktop.hypr('clients') if not clean else ():
        if (window.get('class') == 'omarchy-dive' or window.get('pid') == os.getpid()) and window.get('mapped'):
            left, top = window['at']
            width, height = window['size']
            exclude(left-20, top-20, width+40, height+40)
    if bubble_bounds:
        exclude(*bubble_bounds)
    if target:
        for radius in (24, 32):
            draw.ellipse(((target.x-x-radius)*256/w, (target.y-y-radius)*192/h,
                          (target.x-x+radius)*256/w, (target.y-y+radius)*192/h),
                         outline=0, width=5)
    window = shot.window
    return Observation((window['address'], window.get('title'), tuple(shot.origin), tuple(shot.logical_size)), image, mask)
