"""Synthetic Strata and desktop boundaries for the real session and planner."""
from collections import Counter, deque
from contextlib import ExitStack
import io
import json
import re
import subprocess
from types import SimpleNamespace
from unittest.mock import patch

import httpx
from PIL import Image, ImageDraw

from dive import desktop
from localdive.a11y.types import Element, Snapshot


def stream(*calls, text="", turn=1):
    """Build one SSE response. Each (name, arguments) uses two argument deltas."""
    events = []

    def emit(delta, finish=None):
        choice = {"delta": delta, "finish_reason": finish}
        events.append("data: " + json.dumps({"choices": [choice]}) + "\n\n")

    if text:
        emit({"content": text[:3]})
        emit({"content": text[3:]})
    for index, (name, args) in enumerate(calls):
        encoded = json.dumps(args)
        split = len(encoded) // 2
        emit({"tool_calls": [{"index": index, "id": f"call-{turn}-{index}",
                             "function": {"name": name, "arguments": encoded[:split]}}]})
        emit({"tool_calls": [{"index": index, "function": {"arguments": encoded[split:]}}]})
    emit({}, "tool_calls" if calls else "stop")
    return httpx.Response(200, text="".join(events) + "data: [DONE]\n\n")


class AgentFixture(ExitStack):
    """Patch external I/O only. Unknown commands and exhausted scripts fail tests."""
    def __init__(self):
        super().__init__()
        self.responses = deque()
        self.requests = []
        self.inputs = []
        self.workspace = 1
        self.windows = {}
        self.active = None
        self.players = {}
        self.next_id = 1
        self.cursor = (0, 0)
        self.controls = {"Night Light": False, "Large Text": False}
        self.on_click = self.toggle
        self.on_snapshot = None

    def __enter__(self):
        async_client = httpx.AsyncClient
        transport = httpx.MockTransport(self.respond)
        self.enter_context(patch("dive.reasoning.httpx.AsyncClient",
                                 lambda **kw: async_client(transport=transport, **kw)))
        self.enter_context(patch("dive.reasoning.credential", return_value="fixture"))
        self.enter_context(patch.object(desktop, "run", self.run))
        processes = SimpleNamespace(**vars(subprocess))
        processes.Popen = self.launch
        self.enter_context(patch.object(desktop, "subprocess", processes))
        self.enter_context(patch("dive.grounding.run", self.run))
        self.enter_context(patch("localdive.a11y.atspi.AtspiSource.snapshot", self.snapshot))
        entries = {name.lower() + ".desktop": {"name": name, "class": name, "generic": "", "executable": name.lower()}
                   for name in ("Calculator", "Settings", "Editor")}
        self.enter_context(patch.object(desktop, "application_entries", return_value=entries))
        return self

    async def respond(self, request):
        assert request.url.path == "/v1/chat/completions", request.url
        self.requests.append(json.loads(request.content))
        assert self.responses, "Unexpected inference request"
        reply = self.responses.popleft()
        return await reply() if callable(reply) else reply

    def open(self, name):
        address = hex(self.next_id)
        self.next_id += 1
        self.windows[address] = {
            "address": address, "class": name, "title": name, "pid": 100 + int(address, 16),
            "workspace": {"id": self.workspace}, "monitor": 0, "mapped": True,
            "at": [0, 0], "size": [160, 120], "floating": False,
        }
        self.active = address
        return self.windows[address]

    def launch(self, command, **kwargs):
        assert command[0] == "gtk-launch", command
        self.inputs.append(("launch", command[1]))
        self.open(command[1].title())

    def query(self, name):
        monitor = {"id": 0, "name": "fixture", "focused": True, "scale": 1, "transform": 0,
                   "x": 0, "y": 0, "width": 160, "height": 120, "activeWorkspace": {"id": self.workspace}}
        if name == "workspaces":
            counts = Counter(window["workspace"]["id"] for window in self.windows.values())
            return [{"id": number, "windows": count} for number, count in counts.items()]
        return {"monitors": [monitor], "activewindow": self.windows.get(self.active, {}),
                "clients": list(self.windows.values()), "cursorpos": dict(zip(("x", "y"), self.cursor))}[name]

    def dispatch(self, code):
        move = re.fullmatch(r'hl\.dispatch\(hl\.dsp\.window\.move\(\{workspace="(\d+)",follow=false,window="address:(0x\w+)"\}\)\)', code)
        switch = re.fullmatch(r'hl\.dispatch\(hl\.dsp\.focus\(\{workspace="(\d+)"\}\)\)', code)
        close = re.fullmatch(r'hl\.dispatch\(hl\.dsp\.window\.close\(\{window="address:(0x\w+)"\}\)\)', code)
        if move:
            self.inputs.append(("move", move[2], int(move[1])))
            self.windows[move[2]]["workspace"]["id"] = int(move[1])
        elif switch:
            self.workspace = int(switch[1])
            self.inputs.append(("workspace", self.workspace))
        elif close:
            self.inputs.append(("close", close[1]))
            del self.windows[close[1]]
        else:
            raise AssertionError(code)
        self.active = next((key for key, w in self.windows.items() if w["workspace"]["id"] == self.workspace), None)

    def elements(self):
        return tuple(Element(i, "checkbox", name, None, (20, 20 + i * 50, 100, 30), checked=value)
                     for i, (name, value) in enumerate(self.controls.items()))

    def snapshot(self, **kwargs):
        window = self.windows[self.active]
        result = Snapshot(window["class"], window["title"], self.elements(), "fixture")
        if self.on_snapshot:
            self.on_snapshot()
        return result

    def capture(self):
        image = Image.new("RGB", (160, 120), "white")
        for control in self.elements():
            x, y, width, height = control.box
            ImageDraw.Draw(image).rectangle((x, y, x + width, y + height), "green" if control.checked else "gray")
        data = io.BytesIO()
        image.save(data, "PPM")
        return data.getvalue()

    def toggle(self, name):
        self.controls[name] = not self.controls[name]

    def run(self, *args, **kwargs):
        desktop.check_cancelled()
        if args == ("playerctl", "--list-all"):
            return "\n".join(self.players).encode()
        if args[:2] == ("playerctl", "--player"):
            player, operation = args[2:]
            if operation == "status":
                return self.players[player].encode()
            self.players[player] = {"play": "Playing", "pause": "Paused", "stop": "Stopped"}[operation]
            self.inputs.append(("media", player, operation))
            return b""
        if args[:2] == ("hyprctl", "-j"):
            return json.dumps(self.query(args[2])).encode()
        if args[0] == "grim":
            return self.capture()
        if args[:2] == ("hyprctl", "eval"):
            self.dispatch(args[2])
        elif args[1:3] == ("pointer", "move"):
            self.cursor = tuple(pos + int(delta) for pos, delta in zip(self.cursor, args[3:]))
        elif args[1:] == ("pointer", "click", "left"):
            target = next(c.name for c in self.elements() if c.center == self.cursor)
            self.inputs.append(("click", target))
            self.on_click(target)
        else:
            raise AssertionError(args)
        return b""
