"""Isolated Qt session control and late-observation checks, no real capture."""

import os
import tempfile
import threading
from pathlib import Path
from unittest.mock import patch

runtime = tempfile.TemporaryDirectory(prefix="dive-guidance-")
os.environ["XDG_RUNTIME_DIR"] = runtime.name
os.environ["QT_QPA_PLATFORM"] = "offscreen"
from PySide6.QtWidgets import QApplication
from dive.ui import Assistant
from dive.guidance import GuidedSession

app = QApplication([])
Path(runtime.name, "omarchy-dive").mkdir()
assistant = Assistant()
session = GuidedSession("Enable setting", {"address": "0x1"})
assistant.task.guidance = session
session.status = "Waiting"
old = assistant.cancelled
assistant.guidance_control("pause")
assert old.is_set() and assistant.task.guidance is session and session.status == "Paused"
with patch.object(assistant, "start_request") as start:
    assistant.guidance_control("resume")
    start.assert_called_once_with("Continue.")
assistant.cancelled = threading.Event()
session.status = "Waiting"
assistant.guidance_sample(session, None, assistant.cancelled)
assert session.status == "Away"
old = assistant.cancelled
assistant.cancel()
assert old.is_set() and assistant.task.guidance is None and not assistant.pointer.process
with patch.object(assistant, "start_request") as start:
    assistant.guidance_sample(session, None, old)
    assistant.observe_guidance()
    start.assert_not_called()
assistant.finish("Stale reply")
assert not assistant.compact_response.text()
assert not assistant.isVisible() and not assistant.compact.isVisible()
assistant.server.close()
runtime.cleanup()
print("Guidance pause/resume, scope pause, cancellation and late result suppression passed")
