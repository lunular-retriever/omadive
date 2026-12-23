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
    if not path.is_dir():
        raise ValueError('Directory does not exist')
    if path == home or any(part.startswith('.') for part in path.parts) or (not path.is_relative_to(home) and path.stat().st_uid != os.getuid()):
        raise ValueError('Choose a specific non-hidden user-owned folder')
    return path


def find_files(location, query, recursive, extension=None):
    """Return newest matching files by modification time with bounded traversal."""
    if len(query) > 200 or type(recursive) is not bool:
        raise ValueError('Invalid file search')
    if extension is not None and (not isinstance(extension, str) or not extension.lstrip(".").isalnum() or len(extension) > 20):
        raise ValueError("Specify a file extension such as pdf")
    from dive.desktop import check_cancelled
    root = directory(location)
    found = []
    scanned = 0
    truncated = False
    deadline = time.monotonic() + 4
    def incomplete(_):
        nonlocal truncated
        truncated = True

    for folder, dirs, names in os.walk(root, followlinks=False, onerror=incomplete):
        check_cancelled()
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
            if extension and (not path.is_file() or path.suffix.casefold() != "." + extension.lstrip(".").casefold()):
                continue
            if path.is_symlink():
                continue
            try:
                stat = path.stat()
                if path.is_file() or path.is_dir():
                    found.append({'path': str(path), 'modified_timestamp': stat.st_mtime, 'bytes': stat.st_size, 'kind': 'directory' if path.is_dir() else 'file'})
            except OSError:
                truncated = True
                continue
        if truncated:
            break
    found.sort(key=lambda item: (-item['modified_timestamp'], item['path']))
    return {'directory': str(root), 'order': 'newest modification time first', 'matches': found[:20], 'scan_complete': not truncated, 'truncated': truncated or len(found) > 20}
