#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
for prerequisite in uv gcc pkg-config wayland-scanner curl sha256sum hyprctl grim wtype tesseract quickshell systemctl; do
  command -v "$prerequisite" >/dev/null || { echo "Missing prerequisite: $prerequisite" >&2; exit 1; }
done
pkg-config --exists wayland-client xkbcommon || { echo "Missing Wayland or xkbcommon development files" >&2; exit 1; }
if [[ ! -x .venv/bin/python || ! -f artifacts/deixis/Deixis-0.8B-Q6_K.gguf ]]; then
  available=$(df -Pk . | awk 'NR==2{print $4}')
  if (( available < 3145728 )); then echo 'At least 3 GiB free disk space is needed for setup.' >&2; exit 1; fi
fi
export UV_CACHE_DIR="$PWD/.uv-cache"
[[ -x .venv/bin/python ]] || uv venv --python 3.12 .venv
if ! .venv/bin/python - <<'PYTHON'
from importlib.metadata import version, PackageNotFoundError
from pathlib import Path
try:
    for line in Path('requirements.txt').read_text().splitlines():
        name, expected = line.split('==', 1)
        if version(name) != expected:
            raise SystemExit(1)
except PackageNotFoundError:
    raise SystemExit(1)
PYTHON
then
    uv pip install --python .venv/bin/python -r requirements.txt
fi
uv pip check --python .venv/bin/python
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
fetch "$base/Deixis-0.8B-Q6_K.gguf" artifacts/deixis/Deixis-0.8B-Q6_K.gguf 544b719f0003c308c438dd71aa8e7d2fdec3b20a9e6f661526534148a3dd0d6c
fetch "$base/mmproj-Deixis-0.8B-F16.gguf" artifacts/deixis/mmproj-Deixis-0.8B-F16.gguf 9c95c816c443a52ad14aa3891b9783e3c96c69c585e1dbb3a8ece5aba03de614
PYTHONPATH=upstream/src .venv/bin/python - <<'PY'
from pathlib import Path
from localdive.voice.models import ensure_models
ensure_models(['tts-supertonic-3', 'vad-silero'],cache=Path('artifacts/voice'))
PY

small=artifacts/voice/sherpa-onnx-whisper-small
if [[ ! -f $small/small-decoder.int8.onnx || ! -f $small/small-encoder.int8.onnx || ! -f $small/small-tokens.txt ]]; then
  available=$(df -Pk . | awk 'NR==2{print $4}')
  (( available > 1572864 )) || { echo 'Whisper Small needs at least 1.5 GiB free disk space'; exit 1; }
  fetch https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/sherpa-onnx-whisper-small.tar.bz2 artifacts/voice/whisper-small.tar.bz2 486a46afbb7ba798507190ffe02fea2dd726049af212e774537efac6afb210a6
  tar -xjf artifacts/voice/whisper-small.tar.bz2 -C artifacts/voice sherpa-onnx-whisper-small/small-decoder.int8.onnx sherpa-onnx-whisper-small/small-encoder.int8.onnx sherpa-onnx-whisper-small/small-tokens.txt
  rm artifacts/voice/whisper-small.tar.bz2
fi
printf '%s  %s\n' \
  acad50b5c782696e91b55914cc5ab4f756f1532f76e22aa6fc615f39fb69a8ee "$small/small-decoder.int8.onnx" \
  4cbe7b22fa9026b843b60a68640c747de05bafb1a11b57edc0e66c232d9f33a9 "$small/small-encoder.int8.onnx" \
  b34b360dbb493e781e479794586d661700670d65564001f23024971d1f2fa126 "$small/small-tokens.txt" | sha256sum -c -
