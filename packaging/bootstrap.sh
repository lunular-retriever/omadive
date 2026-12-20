#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
if [[ ! -x .venv/bin/python || ! -f artifacts/deixis/Deixis-0.8B-Q4_K_M.gguf ]]; then
  available=$(df -Pk . | awk 'NR==2{print $4}')
  if (( available < 3145728 )); then echo 'At least 3 GiB free disk space is needed for setup.' >&2; exit 1; fi
fi
export UV_CACHE_DIR="$PWD/.uv-cache"
[[ -x .venv/bin/python ]] || uv venv --python 3.12 .venv
uv pip install --python .venv/bin/python -r requirements.txt
native/build.sh
mkdir -p artifacts/llama artifacts/deixis
fetch() {
  local url=$1 path=$2 digest=$3
  if [[ ! -f $path ]]; then
    curl -fsSL --retry 2 -o "$path.part" "$url"
    printf '%s  %s\n' "$digest" "$path.part" | sha256sum -c -
    mv "$path.part" "$path"
  fi
  printf '%s  %s\n' "$digest" "$path" | sha256sum -c -
}
fetch https://github.com/ggml-org/llama.cpp/releases/download/b13547/llama-b13547-bin-ubuntu-x64.tar.gz artifacts/llama/runtime.tar.gz def176c2c32f622a9a1eab3b02a07f73d213533294aa42ef840aefb1eaa41c56
[[ -x artifacts/llama/llama-b13547/llama-server ]] || tar -xzf artifacts/llama/runtime.tar.gz -C artifacts/llama
base=https://huggingface.co/eschatialabs/Deixis-0.8B-GGUF/resolve/2c9f0741a5cc6bccd43f8b0600f1bfb6c1f94aa2
fetch "$base/Deixis-0.8B-Q4_K_M.gguf" artifacts/deixis/Deixis-0.8B-Q4_K_M.gguf bb1a5330b13f2731e3e4629ba6aa53fabe8d14d3cb6edc0911a19157d74b7254
fetch "$base/mmproj-Deixis-0.8B-F16.gguf" artifacts/deixis/mmproj-Deixis-0.8B-F16.gguf 9c95c816c443a52ad14aa3891b9783e3c96c69c585e1dbb3a8ece5aba03de614
PYTHONPATH=upstream/src .venv/bin/python - <<'PY'
from pathlib import Path
from localdive.voice.models import ensure_models
ensure_models(['stt-whisper-tiny','tts-supertonic-3'],cache=Path('artifacts/voice'))
PY
