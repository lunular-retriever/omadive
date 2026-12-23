#!/usr/bin/env bash
# Exercise the production Python paths without touching a desktop installation.
set -euo pipefail
cd "$(dirname "$0")/.."
scratch=$(mktemp -d)
trap 'rm -rf -- "$scratch"' EXIT
export XDG_CONFIG_HOME="$scratch/config" XDG_STATE_HOME="$scratch/state"
export XDG_DATA_HOME="$scratch/data" XDG_CACHE_HOME="$scratch/cache"
export QT_QPA_PLATFORM=offscreen PYTHONPATH="$PWD:$PWD/upstream/src"
unset HYPRLAND_INSTANCE_SIGNATURE WAYLAND_DISPLAY DISPLAY

bash -n omadive
bash -n packaging/bootstrap.sh
python -m unittest discover -s tests
python tests/m12_lifecycle.py
python tests/agent_steering.py
