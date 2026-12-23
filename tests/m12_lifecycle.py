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
    os.environ['XDG_CONFIG_HOME'] = runtime
    os.environ.pop('HYPRLAND_INSTANCE_SIGNATURE', None)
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

    # Delay a worker request across a generation handoff. Neither a late call
    # nor a queued one may attach a dialog to the replacement generation.
    old = window.cancelled = threading.Event()
    settled = threading.Event()
    window.post_ui('confirm', {'event': settled, 'cancelled': old}, generation=old)
    window.post_ui('text', 'obsolete', generation=old)
    old.set()
    window.cancelled = threading.Event()
    window.process_ui_events()
    assert settled.is_set() and window.confirm_dialog is None
    assert 'obsolete' not in window.output.toPlainText()
    assert not window.confirm('close_window', {}, generation=old)

    with patch.object(window.desktop_context, 'snapshot', return_value={}), \
            patch('dive.desktop.capture', return_value='synthetic'):
        worker = threading.Thread(target=lambda: outcomes.append(window.capture_screen()))
        worker.start()
        until(lambda: not worker.is_alive())
        worker.join()
    assert outcomes[-1] == 'synthetic'
    window.server.close()
    print('24 approval cycles, stale generation rejection and capture event lifecycle passed')
