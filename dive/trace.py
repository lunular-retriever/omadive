"""Bounded local execution metadata. Never persist free-form user or app content."""

import json
import os
import time
import uuid
from pathlib import Path


# Free-form strings (including target labels, filenames, app titles, error text
# and typed text) may contain private content. Record only known enum values.
ENUMS = {
    'operation': {'get', 'set', 'increase', 'decrease', 'mute', 'unmute', 'play', 'pause', 'play-pause', 'next', 'previous', 'stop'},
    'direction': {'up', 'down'},
    'state': {'fullscreen', 'floating', 'normal', 'tiled'},
    'player': {'tidal', 'tidal-hifi', 'tidal hi-fi', 'spotify', 'firefox', 'chromium'},
    'number': {'next', 'previous'},
    'keys': {'alt+return', 'ctrl+f', 'ctrl+l', 'ctrl+t', 'escape', 'tab', 'up', 'down', 'left', 'right', 'return', 'enter', 'kp_enter', 'pageup', 'pagedown', 'home', 'end', 'ctrl+comma', 'ctrl+f10', 'f10', 'menu', 'alt+d', 'alt+f', 'ctrl+shift+b'},
    'target': {'settings', 'menu', 'play', 'pause', 'stop', 'next', 'previous', 'search', 'back', 'cancel', 'ok', 'close', 'large text', 'document properties', 'more options', 'sidebar'},
    'desktop_id': {'calculator', 'omacalc', 'omacalc.desktop', 'papers', 'org.gnome.papers', 'org.gnome.papers.desktop', 'tidal', 'tidal-hifi', 'tidal-hifi.desktop'},
}
NUMERIC = {'number', 'percent', 'device_id', 'amount', 'x', 'y', 'width', 'height', 'left', 'top', 'right', 'bottom'}


def trace_dir():
    return Path(os.environ.get('XDG_STATE_HOME', Path.home() / '.local/state')) / 'omarchy-dive/traces'


def safe_arguments(args):
    result = {}
    for key, value in args.items():
        if key in NUMERIC and (type(value) is int or (isinstance(value, str) and value.isdecimal() and len(value) <= 5)):
            result[key] = value
        elif isinstance(value, str) and value.casefold() in ENUMS.get(key, ()):
            result[key] = value.casefold()
        elif key in {'recursive', 'achieved'} and type(value) is bool:
            result[key] = value
        else:
            result[key] = '<redacted>'
    return result


def outcome(result, error):
    if not isinstance(result, dict):
        return {'result': 'returned', 'error': bool(error)}
    info = {'error': bool(error)}
    for key in ('verified', 'success', 'already_satisfied', 'input_delivered', 'visible_change', 'observed'):
        if type(result.get(key)) is bool:
            info[key] = result[key]
    for key, allowed in {'source': {'AT-SPI', 'OCR', 'Deixis', 'Qwen'}, 'status': {'Playing', 'Paused', 'Stopped'}, 'observation': {'Image attached after tool results'}}.items():
        if isinstance(result.get(key), str) and result[key] in allowed:
            info[key] = result[key]
    return info


class ExecutionTrace:
    def __init__(self):
        self.id = uuid.uuid4().hex[:12]
        self.started = time.monotonic()
        self.path = None
        self.count = 0
        try:
            directory = trace_dir()
            directory.mkdir(mode=0o700, parents=True, exist_ok=True)
            path = directory / f'{time.time_ns()}-{self.id}.jsonl'
            fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
            os.close(fd)
            self.path = path
            for old in sorted(directory.glob('*.jsonl'), reverse=True)[12:]:
                old.unlink(missing_ok=True)
        except OSError:
            # Diagnostic storage failure must not block desktop actions.
            pass

    def emit(self, event, **data):
        if self.path is None or self.count >= 180:
            return
        self.count += 1
        try:
            with self.path.open('a', encoding='utf-8') as stream:
                stream.write(json.dumps({'request': self.id, 'seconds': round(time.monotonic() - self.started, 3), 'event': event, **data}, ensure_ascii=True) + '\n')
        except OSError:
            pass

    def tool(self, number, name, args):
        self.emit('tool', call=number, tool=name, arguments=safe_arguments(args))


def main():
    paths = sorted(trace_dir().glob('*.jsonl'))
    if not paths:
        print('No execution traces available.')
    else:
        print(paths[-1].read_text(), end='')


if __name__ == '__main__':
    main()
