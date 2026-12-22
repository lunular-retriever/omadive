"""Bounded desktop observations owned by the current interaction generation."""

from collections import OrderedDict
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
import threading
import time
import weakref

from dive import desktop
from dive.context import DesktopContext


_current = ContextVar("desktop_observations", default=None)


def window_key(window):
    if not window:
        return None
    return tuple(window.get(k) for k in ("address", "pid", "title", "at", "size",
                                         "workspace", "monitor", "fullscreen", "hidden"))


def derived(category, key, read):
    current = _current.get()
    if current is None:
        return read()
    manager, generation = current
    return manager.derive(generation, category, key, read)


@dataclass
class Frame:
    shot: desktop.Capture
    when: float
    revision: int
    window: tuple | None


class ObservationManager(DesktopContext):
    FRAME_AGE = .65
    ACCESSIBILITY_AGE = .45

    def __init__(self):
        super().__init__(monitor_events=True)
        self._data_lock = threading.Lock()
        self._capture_lock = threading.Lock()
        self._generation = None
        self._epoch = 0
        self._frames = OrderedDict()
        self._derived = OrderedDict()
        self._access_watch = None
        self.access_revision = 0

    def watch(self, pid=None):
        with self._data_lock:
            if self._access_watch:
                old_pid, stop = self._access_watch
                if old_pid == pid:
                    return
                stop.set()
                self._access_watch = None
            if not pid:
                return
            stop = threading.Event()
            self._access_watch = (pid, stop)

        def changed():
            with self._data_lock:
                if not stop.is_set():
                    self.access_revision += 1
                    self._frames.clear()
                    self._derived.clear()
                    self._epoch += 1

        from dive.access_events import watch
        threading.Thread(target=watch, args=(pid, stop, changed), daemon=True).start()

    def begin(self, generation, *, continuing=False):
        with self._data_lock:
            if not continuing:
                self._frames.clear()
            self._derived.clear()
            self._generation = generation
            self._epoch += 1

    def end(self, generation):
        with self._data_lock:
            if generation is not self._generation:
                return
            self._generation = None
            self._frames.clear()
            self._derived.clear()
            self._epoch += 1
        with self._lock:
            self._snapshot = None

    def invalidate(self):
        with self._data_lock:
            self._frames.clear()
            self._derived.clear()
            self._epoch += 1

    @contextmanager
    def use(self, generation):
        token = _current.set((self, generation))
        try:
            yield
        finally:
            _current.reset(token)

    def derive(self, generation, category, key, read):
        now = time.monotonic()
        revision = self.revision
        with self._data_lock:
            epoch = self._epoch
            if generation is self._generation and not generation.is_set():
                for slot, (saved_key, value, when, saved_revision) in self._derived.items():
                    if slot[0] != category:
                        continue
                    matches = saved_key() is key if category == "ocr" else saved_key == key
                    if matches and saved_revision == revision and (
                        category == "ocr" or now - when <= self.ACCESSIBILITY_AGE
                    ):
                        self._derived.move_to_end(slot)
                        return value
        result = read()
        with self._data_lock:
            if generation is self._generation and not generation.is_set() and epoch == self._epoch and revision == self.revision:
                slot = category, id(key)
                saved_key = weakref.ref(key) if category == "ocr" else key
                self._derived[slot] = (saved_key, result, now, revision)
                self._derived.move_to_end(slot)
                while len(self._derived) > 2:
                    self._derived.popitem(last=False)
        return result

    def frame(self, generation, key, window, read, *, force=False):
        """Return a composited frame only within its scope and freshness budget."""
        while not self._capture_lock.acquire(timeout=.05):
            if generation.is_set():
                raise RuntimeError("Capture cancelled")
        try:
            if generation.is_set():
                raise RuntimeError("Capture cancelled")
            revision = self.revision
            when = time.monotonic()
            with self._data_lock:
                epoch = self._epoch
                saved = self._frames.get(key)
                if (not force and generation is self._generation and saved and saved.revision == revision
                        and saved.window == window_key(window) and when - saved.when <= self.FRAME_AGE):
                    self._frames.move_to_end(key)
                    return saved.shot, True
            shot = read()
            if generation.is_set():
                raise RuntimeError("Capture cancelled")
            if window and window_key(shot.window) != window_key(window):
                raise RuntimeError("Window changed before capture")
            with self._data_lock:
                if generation is self._generation and epoch == self._epoch and revision == self.revision:
                    self._frames[key] = Frame(shot, when, revision, window_key(window))
                    self._frames.move_to_end(key)
                    while len(self._frames) > 2:
                        self._frames.popitem(last=False)
            return shot, False
        finally:
            self._capture_lock.release()


def capture_toplevel(window):
    """Sample the application surface without the Dive presentation or cursor."""
    import io
    from PIL import Image

    identifier = desktop.run(str(desktop.ROOT / "build/observation/toplevel"),
                             window["address"], timeout=.5).decode().strip()
    if not identifier:
        raise ValueError("Toplevel unavailable")
    data = desktop.run("grim", "-T", identifier, "-t", "ppm", "-", timeout=.65)
    with Image.open(io.BytesIO(data)) as image:
        pixels = image.convert("L").resize((256, 192))
    return desktop.Capture(pixels, tuple(window["at"]), tuple(window["size"]), window)
