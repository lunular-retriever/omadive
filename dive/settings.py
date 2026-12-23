"""Read compatible settings and replace them atomically with private permissions."""

import json
import os
import tempfile


def load_settings(path, defaults):
    if not path.exists():
        return defaults.copy()
    try:
        stored = json.loads(path.read_text())
    except (ValueError, OSError) as exc:
        raise ValueError(f"Cannot read Dive settings at {path}: {type(exc).__name__}") from None
    if not isinstance(stored, dict):
        raise ValueError(f"Dive settings at {path} must be a JSON object")
    settings = defaults | stored
    ranges = {"highlight_seconds": (1, 30), "conversation_timeout": (15, 1800), "endpoint_ms": (400, 1800)}
    for key, default in defaults.items():
        value = settings[key]
        if type(default) is bool:
            valid = type(value) is bool
        elif key in ranges:
            low, high = ranges[key]
            valid = type(value) is int and low <= value <= high
        elif key == "language":
            valid = value in ("en", "de")
        elif key in ("microphone", "output"):
            valid = value is None or isinstance(value, str) or (type(value) is int and value >= 0)
        else:
            valid = True
        if not valid:
            raise ValueError(f"Invalid Dive setting '{key}' in {path}")
    return settings


def save_settings(path, settings):
    path.parent.mkdir(parents=True, mode=0o700, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=".settings-", dir=path.parent)
    try:
        with os.fdopen(fd, "w") as stream:
            json.dump(settings, stream, indent=2)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)
