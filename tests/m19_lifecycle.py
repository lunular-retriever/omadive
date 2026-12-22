"""Isolated Qt tests for typed supersession, approval invalidation and takeover."""
import os
import tempfile
import threading
import time
from pathlib import Path
from unittest.mock import patch

runtime = tempfile.TemporaryDirectory(prefix='dive-m19-')
os.environ['XDG_RUNTIME_DIR'] = runtime.name
os.environ['XDG_CONFIG_HOME'] = str(Path(runtime.name, 'config'))
os.environ['QT_QPA_PLATFORM'] = 'offscreen'
from PySide6.QtWidgets import QApplication
from dive.ui import Assistant

app = QApplication([])
Path(runtime.name, 'omarchy-dive').mkdir()
window = Assistant()
window.speak.setChecked(False)
window.mode.setCurrentText('Action')
window.settings['confirm_consequential'] = True
started = threading.Event()
requests = []
active_workers = 0
approval = []
fixture = {'address': '0x1', 'class': 'fixture', 'title': 'Settings', 'workspace': {'id': 4}}


class Brain:
    def close(self):
        pass


def respond(brain, history, action, confirm, cancelled, capture, mark, chunk, status, **kwargs):
    global active_workers
    active_workers += 1
    assert active_workers == 1
    text = history[-1]['content']
    task = kwargs['task']
    requests.append((text, action, task))
    task.begin(text, action)
    try:
        if text.startswith('Staged'):
            task.record('launch', {'desktop_id': 'Calculator'}, {'verified': True})
            started.set()
            assert cancelled.wait(3)
            status('Obsolete progress')
            chunk('Obsolete reply')
            task.status = 'cancelled'
            return
        if text == 'Review fixture':
            approval.append(confirm('close_window', {'address': 'fixture', 'approval_reason': 'unsaved_work'}))
            task.status = 'cancelled' if cancelled.is_set() else 'completed'
            return
        task.status = 'completed'
        chunk('Current reply')
        yield 'Current reply'
    finally:
        active_workers -= 1


def wait_for(test, seconds=3):
    end = time.monotonic() + seconds
    while not test() and time.monotonic() < end:
        app.processEvents()
        time.sleep(.005)
    assert test()


def send(text):
    window.input.setText(text)
    window.submit()


with patch('dive.ui.ensure_strata'), patch('dive.ui.StrataBrain', Brain), patch('dive.ui.respond', respond), patch.object(window.desktop_context, 'remember'), patch.object(window.desktop_context, 'snapshot', return_value={'active_window': fixture, 'windows': [fixture]}), patch('dive.ui.sample', return_value=None):
    send('Staged workspace task')
    assert started.wait(1)
    old = window.cancelled
    t = time.monotonic()
    send('Actually use workspace 4 instead.')
    assert old.is_set() and window.interaction.pending
    print(f'Typed interruption intake: {time.monotonic()-t:.4f}s')
    wait_for(lambda: not window.busy)
    assert requests[-1][0] == 'Actually use workspace 4 instead.'
    assert window.task.root_objective == 'Staged workspace task'
    assert window.task.results and 'Obsolete' not in window.output.toPlainText()
    window.post_ui('status', 'Obsolete status', generation=old)
    window.process_ui_events()
    assert 'Obsolete' not in window.status.text()

    started.clear()
    send('Staged next objective')
    assert started.wait(1)
    old = window.cancelled
    send('Wait, explain what you are doing.')
    assert old.is_set()
    wait_for(lambda: not window.busy)
    assert requests[-1][1] is False and requests[-1][2] is not window.task
    assert window.task.root_objective == 'Staged next objective' and window.interaction.paused

    send('Review fixture')
    wait_for(lambda: window.confirm_dialog is not None)
    old = window.cancelled
    send('What is the current state?')
    assert old.is_set()
    wait_for(lambda: not window.busy)
    assert approval == [False] and window.confirm_dialog is None

    started.clear()
    send('Staged takeover objective')
    assert started.wait(1)
    old = window.cancelled
    window.takeover()
    assert old.is_set() and window.mode.currentText() == 'Guidance'
    wait_for(lambda: not window.busy)
    assert window.interaction.paused
    send('Continue.')
    wait_for(lambda: not window.busy)
    assert requests[-1][1] is False and window.task.guidance is not None
    window.cancel()
    assert not window.interaction.pending and window.task.guidance is None
window.server.close()
runtime.cleanup()
print('Typed steering, serialized handoff, paused side question, stale progress, obsolete approval and user takeover passed')
