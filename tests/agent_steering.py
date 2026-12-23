"""Drive offscreen Assistant workers across a blocked HTTP response."""
import asyncio
import os
import sys
from pathlib import Path
import tempfile
import threading
import time
from unittest.mock import patch

from PySide6.QtWidgets import QApplication

from agent_fixture import AgentFixture, stream


def until(condition):
    deadline = time.monotonic() + 5
    tick = threading.Event()
    while not condition():
        assert time.monotonic() < deadline, "Qt handoff timed out"
        QApplication.processEvents()
        tick.wait(.005)


def submit(window, text):
    window.input.setText(text)
    window.submit()


def exercise(window, sim, takeover):
    pending = threading.Event()
    stopped = threading.Event()

    async def delayed_move():
        pending.set()
        try:
            await asyncio.Event().wait()
        except asyncio.CancelledError:
            # Simulate a late, otherwise valid response during transport teardown.
            stopped.set()
            return stream(("move_window", {"address": "Calculator", "number": 3}), turn=2)

    sim.responses.extend([stream(("launch", {"desktop_id": "Calculator"})), delayed_move])
    window.mode.setCurrentText("Action")
    submit(window, "Launch Calculator and move it to workspace 3")
    until(pending.is_set)
    old = window.cancelled
    expected = [("launch", "calculator")]
    assert sim.inputs == expected
    if takeover:
        window.takeover()
    else:
        sim.responses.extend([stream(("move_window", {"address": "Calculator", "number": 4}), turn=3),
                              stream(text="Calculator is on workspace 4.")])
        submit(window, "Actually use workspace 4 instead.")
        expected.append(("move", "0x1", 4))
    assert old.is_set()
    until(lambda: not window.busy)
    assert stopped.is_set()
    assert sim.inputs == expected, (sim.inputs, window.task.summary)
    assert sim.windows["0x1"]["workspace"]["id"] == (1 if takeover else 4)
    assert any(entry["tool"] == "launch" for entry in window.task.results)
    if takeover:
        assert window.interaction.paused and window.interaction.takeover
    else:
        assert window.cancelled is not old and window.task.status == "completed"
    with patch.object(window, "show_point") as show:
        window.post_ui("point", None, "Obsolete", generation=old)
        window.process_ui_events()
        show.assert_not_called()


with tempfile.TemporaryDirectory() as runtime:
    os.environ.update(XDG_RUNTIME_DIR=runtime, XDG_CONFIG_HOME=runtime,
                      XDG_STATE_HOME=str(Path(runtime, "state")),
                      XDG_DATA_HOME=str(Path(runtime, "data")), QT_QPA_PLATFORM="offscreen")
    from dive.ui import Assistant

    app = QApplication([])
    Path(runtime, "omarchy-dive").mkdir()
    window = Assistant()
    window.speak.setChecked(False)
    # PySide forwards exceptions from slots to excepthook instead of the caller.
    errors = []
    with (patch("dive.ui.ensure_strata"), patch.object(window.pointer, "publish"),
          patch.object(sys, "excepthook", lambda kind, error, tb: errors.append(error))):
        for takeover in (False, True):
            with AgentFixture() as sim:
                exercise(window, sim, takeover)
                window.cancel()
                if errors:
                    raise errors[0]
    window.server.close()
    print("Offscreen redirection, takeover and delayed response rejection passed")
