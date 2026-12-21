"""Metadata-only discovery in explicitly named ordinary user locations."""

import os
from pathlib import Path
import subprocess
import time


def directory(location):
    home = Path.home().resolve()
    if location.casefold() in ('downloads', 'documents', 'desktop', 'pictures', 'music', 'videos'):
        try:
            value = subprocess.check_output(['xdg-user-dir', {'downloads': 'DOWNLOAD', 'documents': 'DOCUMENTS', 'desktop': 'DESKTOP', 'pictures': 'PICTURES', 'music': 'MUSIC', 'videos': 'VIDEOS'}[location.casefold()]], timeout=2, text=True).strip()
            path = Path(value)
        except (OSError, subprocess.SubprocessError):
            path = home / location.title()
    else:
        path = Path(location).expanduser()
    if not path.is_absolute():
        raise ValueError('Specify an ordinary user folder or absolute directory')
    path = path.resolve()
    if not path.is_relative_to(home) or path == home or any(part.startswith('.') for part in path.relative_to(home).parts):
        raise ValueError('Choose a specific non-hidden folder under your home directory')
    if not path.is_dir():
        raise ValueError('Directory does not exist')
    return path


def find_files(location, query, recursive):
    """Return newest matching files by modification time with bounded traversal."""
    if len(query) > 200 or type(recursive) is not bool:
        raise ValueError('Invalid file search')
    root = directory(location)
    found = []
    scanned = 0
    truncated = False
    deadline = time.monotonic() + 4
    for folder, dirs, names in os.walk(root, followlinks=False):
        scanned += 1
        if scanned > 5000 or time.monotonic() > deadline:
            truncated = True
            break
        visible_dirs = [d for d in dirs if not d.startswith('.') and not (Path(folder) / d).is_symlink()]
        dirs[:] = visible_dirs if recursive else []
        for name in names + (visible_dirs if not query else []):
            scanned += 1
            if scanned > 5000 or time.monotonic() > deadline:
                truncated = True
                break
            if name.startswith('.') or query.casefold() not in name.casefold():
                continue
            path = Path(folder) / name
            if path.is_symlink():
                continue
            try:
                stat = path.stat()
                if path.is_file() or path.is_dir():
                    found.append({'path': str(path), 'modified_timestamp': stat.st_mtime, 'bytes': stat.st_size, 'kind': 'directory' if path.is_dir() else 'file'})
            except OSError:
                continue
        if truncated:
            break
    found.sort(key=lambda item: item['modified_timestamp'], reverse=True)
    return {'directory': str(root), 'order': 'newest modification time first', 'matches': found[:20], 'truncated': truncated or len(found) > 20}
