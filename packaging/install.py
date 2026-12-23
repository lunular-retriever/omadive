"""Install or remove user-scoped desktop integration without touching Strata."""

import argparse
import os
from pathlib import Path
import shutil
import subprocess
import time
import tempfile

ROOT = Path(__file__).resolve().parents[1]
CONFIG = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config"))
STATE = (
    Path(os.environ.get("XDG_STATE_HOME", Path.home() / ".local/state"))
    / "omarchy-dive"
)
UNIT = CONFIG / "systemd/user"
BINDINGS = CONFIG / "hypr/bindings.lua"
BIN = Path.home() / ".local/bin/omadive"
APPLICATION = Path.home() / ".local/share/applications/omarchy-dive.desktop"
START = "-- BEGIN OMARCHY DIVE"
END = "-- END OMARCHY DIVE"


def call(*args):
    subprocess.run(args, check=True)


def remove_block(text):
    if START not in text and END not in text:
        return text
    if text.count(START) != 1 or text.count(END) != 1:
        raise RuntimeError("Invalid managed bindings block")
    before, rest = text.split(START, 1)
    if END not in rest:
        raise RuntimeError("Invalid managed bindings block order")
    _, after = rest.split(END, 1)
    # Remove only the managed separator and the end marker's line break.
    if before.endswith("\r\n\r\n"):
        before = before[:-2]
    elif before.endswith("\n\n"):
        before = before[:-1]
    return before + after.removeprefix("\r\n" if after.startswith("\r\n") else "\n")


def personal_bindings(path):
    with path.open(encoding="utf-8", newline="") as stream:
        return remove_block(stream.read())


def write(path, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    # Preserve the existing file mode and replace only after a complete write.
    with tempfile.NamedTemporaryFile(mode="wb", dir=path.parent, delete=False) as stream:
        temporary = Path(stream.name)
        try:
            stream.write(content.encode("utf-8") if isinstance(content, str) else content)
            stream.flush()
            os.fsync(stream.fileno())
            if path.exists():
                temporary.chmod(path.stat().st_mode & 0o777)
            temporary.replace(path)
        finally:
            temporary.unlink(missing_ok=True)


def backup_integration():
    directory = STATE / f"integration-{time.time_ns()}"
    directory.mkdir(parents=True, mode=0o700)
    for path in (BINDINGS, UNIT / "omarchy-dive.service", UNIT / "omarchy-dive-grounding.service", APPLICATION):
        if path.is_file():
            shutil.copy2(path, directory / path.name)
    return directory


def setup():
    if not BINDINGS.is_file():
        raise RuntimeError(f"Missing Omarchy bindings: {BINDINGS}")
    if (BIN.exists() or BIN.is_symlink()) and BIN.resolve() != ROOT / "omadive":
        raise RuntimeError("Launcher path already occupied")
    # Atomic replacement must update the dotfile, preserving any user-managed link.
    bindings = BINDINGS.resolve(strict=True)
    original = personal_bindings(bindings)
    directory = backup_integration()
    backup = directory / BINDINGS.name
    block = (ROOT / "packaging/omarchy-dive.lua").read_text()
    newline = "\r\n" if original.endswith("\r\n") else "\n"
    if original and not original.endswith("\n"):
        original += newline
    separator = newline if original else ""
    write(bindings, original + separator + block.replace("\n", newline))
    try:
        call("hyprctl", "reload")
        errors = subprocess.check_output(["hyprctl", "configerrors"], text=True).strip()
        if errors:
            raise RuntimeError(errors)
    except Exception:
        write(bindings, backup.read_bytes())
        call("hyprctl", "reload")
        raise
    for name in ("omarchy-dive.service", "omarchy-dive-grounding.service"):
        write(
            UNIT / name,
            (ROOT / "packaging" / name).read_text().replace("@ROOT@", str(ROOT)),
        )
    BIN.parent.mkdir(parents=True, exist_ok=True)
    if not BIN.exists():
        BIN.symlink_to(ROOT / "omadive")
    write(
        APPLICATION,
        "[Desktop Entry]\nType=Application\nName=omadive\nExec=omadive toggle\nIcon=computer\nTerminal=false\nCategories=Utility;\n",
    )
    call("systemctl", "--user", "daemon-reload")
    call("systemctl", "--user", "start", "omarchy-dive.service")
    print("Installed; backup:", backup)


def uninstall():
    bindings = BINDINGS.resolve(strict=True) if BINDINGS.exists() else None
    original = personal_bindings(bindings) if bindings else None
    backup_integration()
    subprocess.run(
        ["systemctl", "--user", "disable", "--now", "omarchy-dive.service"], check=False
    )
    subprocess.run(
        ["systemctl", "--user", "stop", "omarchy-dive-grounding.service"], check=False
    )
    if bindings:
        write(bindings, original)
    for path in (
        UNIT / "omarchy-dive.service",
        UNIT / "omarchy-dive-grounding.service",
        APPLICATION,
    ):
        path.unlink(missing_ok=True)
    for launcher in (BIN, BIN.with_name("omarchy-dive")):
        if launcher.is_symlink() and launcher.resolve() == ROOT / "omadive":
            launcher.unlink()
    call("systemctl", "--user", "daemon-reload")
    call("hyprctl", "reload")
    call("hyprctl", "configerrors")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["setup", "uninstall"])
    args = parser.parse_args()
    (setup if args.action == "setup" else uninstall)()
