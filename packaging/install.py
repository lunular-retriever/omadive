"""Install or remove user-scoped desktop integration without touching Strata."""

import argparse
import os
from pathlib import Path
import shutil
import subprocess
import time

ROOT = Path(__file__).resolve().parents[1]
CONFIG = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config"))
STATE = (
    Path(os.environ.get("XDG_STATE_HOME", Path.home() / ".local/state"))
    / "omarchy-dive"
)
UNIT = CONFIG / "systemd/user"
BINDINGS = CONFIG / "hypr/bindings.lua"
BIN = Path.home() / ".local/bin/omarchy-dive"
APPLICATION = Path.home() / ".local/share/applications/omarchy-dive.desktop"
START = "-- BEGIN OMARCHY DIVE"
END = "-- END OMARCHY DIVE"


def call(*args):
    subprocess.run(args, check=True)


def remove_block(text):
    if START not in text:
        return text
    if text.count(START) != 1 or text.count(END) != 1:
        raise RuntimeError("Invalid managed bindings block")
    before, rest = text.split(START, 1)
    _, after = rest.split(END, 1)
    return before.rstrip() + "\n" + after.lstrip("\n")


def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)


def setup():
    STATE.mkdir(parents=True, exist_ok=True)
    backup = STATE / f"bindings-{time.time_ns()}.lua"
    shutil.copy2(BINDINGS, backup)
    block = (ROOT / "packaging/omarchy-dive.lua").read_text()
    write(BINDINGS, remove_block(BINDINGS.read_text()).rstrip() + "\n\n" + block)
    try:
        call("hyprctl", "reload")
        errors = subprocess.check_output(["hyprctl", "configerrors"], text=True).strip()
        if errors:
            raise RuntimeError(errors)
    except Exception:
        shutil.copy2(backup, BINDINGS)
        call("hyprctl", "reload")
        raise
    for name in ("omarchy-dive.service", "omarchy-dive-grounding.service"):
        write(
            UNIT / name,
            (ROOT / "packaging" / name).read_text().replace("@ROOT@", str(ROOT)),
        )
    if BIN.exists() and BIN.resolve() != ROOT / "omarchy-dive":
        raise RuntimeError("Launcher path already occupied")
    BIN.parent.mkdir(parents=True, exist_ok=True)
    if not BIN.exists():
        BIN.symlink_to(ROOT / "omarchy-dive")
    write(
        APPLICATION,
        "[Desktop Entry]\nType=Application\nName=Omarchy Dive\nExec=omarchy-dive toggle\nIcon=computer\nTerminal=false\nCategories=Utility;\n",
    )
    call("systemctl", "--user", "daemon-reload")
    call("systemctl", "--user", "start", "omarchy-dive.service")
    print("Installed; backup:", backup)


def uninstall():
    subprocess.run(
        ["systemctl", "--user", "disable", "--now", "omarchy-dive.service"], check=False
    )
    subprocess.run(
        ["systemctl", "--user", "stop", "omarchy-dive-grounding.service"], check=False
    )
    if BINDINGS.exists():
        write(BINDINGS, remove_block(BINDINGS.read_text()))
    for path in (
        UNIT / "omarchy-dive.service",
        UNIT / "omarchy-dive-grounding.service",
        APPLICATION,
    ):
        path.unlink(missing_ok=True)
    if BIN.is_symlink() and BIN.resolve() == ROOT / "omarchy-dive":
        BIN.unlink()
    call("systemctl", "--user", "daemon-reload")
    call("hyprctl", "reload")
    call("hyprctl", "configerrors")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["setup", "uninstall"])
    args = parser.parse_args()
    (setup if args.action == "setup" else uninstall)()
