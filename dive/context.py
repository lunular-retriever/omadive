"""In-memory desktop context, invalidated by compositor events, queried on demand."""

import os
import socket
import threading
from pathlib import Path

from dive import desktop


def external(window):
    return bool(window and window.get('address') and window.get('class') != 'omarchy-dive')


def describe(window):
    if not external(window):
        return None
    return {key: window.get(key) for key in ('address', 'class', 'title', 'workspace', 'at', 'size', 'pid', 'floating', 'monitor', 'fullscreen', 'hidden')}


class DesktopContext:
    def __init__(self, monitor_events=False):
        self.previous = None
        self._active_address = None
        self._revision = 0
        self._guidance_revision = 0
        self._cached_revision = -1
        self._event_connected = False
        self._snapshot = None
        self._lock = threading.Lock()
        if monitor_events:
            threading.Thread(target=self._events, daemon=True).start()

    def _events(self):
        signature = os.environ.get('HYPRLAND_INSTANCE_SIGNATURE')
        runtime = os.environ.get('XDG_RUNTIME_DIR')
        if not signature or not runtime:
            return
        path = Path(runtime) / 'hypr' / signature / '.socket2.sock'
        try:
            with socket.socket(socket.AF_UNIX) as connection:
                connection.connect(str(path))
                self._event_connected = True
                with connection.makefile() as stream:
                    for line in stream:
                        event, _, payload = line.strip().partition('>>')
                        with self._lock:
                            self._revision += 1
                            if event in {"activewindowv2", "workspace", "workspacev2", "openwindow", "closewindow",
                                         "windowtitle", "windowtitlev2", "movewindow", "movewindowv2",
                                         "fullscreen", "changefloatingmode", "focusedmon", "monitoradded", "monitorremoved"}:
                                self._guidance_revision += 1
                            if event == 'activewindowv2' and payload:
                                self._active_address = '0x' + payload.removeprefix('0x')
        except OSError:
            # Activation and explicit observation still query the compositor.
            return
        finally:
            self._event_connected = False

    @property
    def revision(self):
        with self._lock:
            return self._guidance_revision

    def remember(self):
        """Called before the assistant receives focus (and on submission/PTT)."""
        try:
            active = desktop.hypr('activewindow')
            if external(active):
                with self._lock:
                    if self.previous != active['address']:
                        self.previous = active['address']
                        self._cached_revision = -1
            elif self.previous is None:
                with self._lock:
                    address = self._active_address
                if address and any(w['address'] == address and external(w) for w in desktop.windows()):
                    self.previous = address
        except (OSError, RuntimeError, ValueError, desktop.subprocess.SubprocessError):
            pass
        return self.previous

    def discard_metadata(self):
        with self._lock:
            self._snapshot = None
            self._cached_revision = -1

    def snapshot(self, refresh=False, cancelled=None):
        with self._lock:
            revision = self._revision
            previous_address = self.previous
            if self._event_connected and not refresh and self._snapshot is not None and revision == self._cached_revision:
                return self._snapshot
        try:
            windows = [describe(w) for w in desktop.windows() if external(w)]
            active = describe(desktop.hypr('activewindow'))
            monitors = desktop.hypr('monitors')
            for window in windows:
                window['visible'] = desktop.visible_window(window, monitors)
            windows.sort(key=lambda w: not w['visible'])
            previous = next((w for w in windows if w['address'] == previous_address), None)
            result = {
                'workspace': next((m['activeWorkspace']['id'] for m in monitors if m['focused']), None),
                'active_window': active,
                'activation_window': previous,
                'windows': windows[:24],
                'window_count': len(windows),
                'monitors': [{k: m.get(k) for k in ('id', 'name', 'x', 'y', 'width', 'height', 'scale', 'transform', 'focused', 'activeWorkspace', 'specialWorkspace')} for m in monitors],
            }
        except (OSError, RuntimeError, ValueError, desktop.subprocess.SubprocessError):
            return {'error': 'Desktop context unavailable'}
        with self._lock:
            if revision == self._revision and previous_address == self.previous and not (cancelled and cancelled.is_set()):
                self._cached_revision = revision
                self._snapshot = result
        return result
