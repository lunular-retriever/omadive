"""Focused live assistant native-tool exercise; restores workspace and volume."""

import subprocess, time, re, os
from pathlib import Path
from threading import Event
from dive import desktop
from dive.planner import respond, SYSTEM
from dive.reasoning import StrataBrain, ensure_strata


def wait(check):
    for _ in range(40):
        if check():
            return
        time.sleep(0.1)
    raise AssertionError("Expected desktop state not observed")


def fail(*args):
    raise AssertionError(f"Unexpected confirmation or screenshot: {args}")


def request(text):
    result = "".join(
        respond(
            brain,
            [{"role": "system", "content": SYSTEM}, {"role": "user", "content": text}],
            True,
            fail,
            Event(),
            fail,
            on_text=lambda _: None,
        )
    )
    print(text, "=>", result[:250], flush=True)


original = desktop.current_workspace()
original_window = desktop.hypr("activewindow").get("address")
volume = desktop.audio("get", 0)["volume"]
existing = {w["address"] for w in desktop.windows()}
fixture = None
ensure_strata()
brain = StrataBrain()
try:
    request("Switch to workspace 3.")
    assert desktop.current_workspace() == 3
    request("Go to the next workspace.")
    assert desktop.current_workspace() == 4
    fixture = subprocess.Popen(
        [str(Path(".venv/bin/python").absolute()), "tests/gui_fixture.py"],
        env=dict(os.environ, QT_QPA_PLATFORM="wayland"),
    )
    wait(lambda: any(w["class"] == "omarchy-dive-fixture" for w in desktop.windows()))
    address = desktop.resolve_window("omarchy-dive-fixture")
    desktop.focus(address)
    request("Move the current window to workspace 3.")
    assert (
        next(w for w in desktop.windows() if w["address"] == address)["workspace"]["id"]
        == 3
    )
    request("Open Calculator (omacalc).")
    wait(lambda: any("omacalc" in w["class"].lower() for w in desktop.windows()))
    request("Focus omarchy-dive-fixture.")
    assert desktop.hypr("activewindow")["address"] == address
    request("Set volume to 30 percent.")
    assert "0.30" in desktop.audio("get", 0)["volume"]
    request("How much GPU memory is available?")
    request("Switch to workspace 4 then focus omarchy-dive-fixture.")
    assert desktop.hypr("activewindow")["address"] == address
    print("All native state checks passed", flush=True)
finally:
    brain.close()
    desktop.audio(
        "set", round(float(re.search(r"Volume:\s*([0-9.]+)", volume)[1]) * 100)
    )
    desktop.audio("mute" if "MUTED" in volume else "unmute", 0)
    if fixture:
        fixture.terminate()
        fixture.wait(timeout=5)
    for w in desktop.windows():
        if w["address"] not in existing and "omacalc" in w["class"].lower():
            desktop.close_window(w["address"])
    desktop.workspace(original)
    if original_window and any(
        w["address"] == original_window for w in desktop.windows()
    ):
        desktop.focus(original_window)
