"""Exercise the worker-owned approval/capture event lifecycle under Qt."""
import os
import tempfile
import threading
import time
import weakref
from pathlib import Path
from unittest.mock import patch

with tempfile.TemporaryDirectory(prefix='dive-m12-') as runtime:
    os.environ['XDG_RUNTIME_DIR'] = runtime
    os.environ['QT_QPA_PLATFORM'] = 'offscreen'
    from PySide6.QtWidgets import QApplication, QDialog
    from dive.ui import Assistant

    app = QApplication([])
    Path(runtime, 'omarchy-dive').mkdir()
    window = Assistant()
    window.pointer.clear = lambda: None
    outcomes = []

    def until(check):
        deadline = time.monotonic() + 3
        while not check() and time.monotonic() < deadline:
            app.processEvents()
            time.sleep(.005)
        assert check()

    for n in range(24):
        window.cancelled = threading.Event()
        worker = threading.Thread(target=lambda: outcomes.append(window.confirm('click_target', {'target': 'Delete fixture', 'approval_reason': 'consequential_target'})))
        with patch('dive.desktop.hypr', return_value={'address': '0x1', 'class': 'fixture'}), patch('dive.desktop.focus'):
            worker.start()
            until(lambda: window.confirm_dialog is not None)
            event = window.pending_confirmation['event']
            assert weakref.getweakrefcount(event) == 0
            if n % 3 == 0:
                window.confirm_dialog.accept()
            elif n % 3 == 1:
                window.confirm_dialog.reject()
            else:
                window.cancel()
            until(lambda: not worker.is_alive())
            worker.join()
            until(lambda: not window.ready_events)
            assert weakref.getweakrefcount(event) == 0
        assert outcomes[-1] == (n % 3 == 0)
        assert window.confirm_dialog is None

    window.cancelled = threading.Event()
    with patch('dive.desktop.capture', return_value='synthetic'):
        worker = threading.Thread(target=lambda: outcomes.append(window.capture_screen()))
        worker.start()
        until(lambda: not worker.is_alive())
        worker.join()
    assert outcomes[-1] == 'synthetic'
    window.server.close()
    print('24 approval accept/reject/cancel cycles and capture event lifecycle passed')
