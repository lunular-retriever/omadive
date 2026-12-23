"""Local readiness checks. Does not issue inference or capture private data."""

import argparse
import shutil
import httpx
from dive.reasoning import BASE_URL, credential, MODEL
from dive.voice import CACHE, SMALL
from localdive.voice.models import model_path
from localdive.voice.audio import list_devices

parser = argparse.ArgumentParser()
parser.add_argument(
    "--audio", action="store_true", help="List available input and output device IDs"
)
args = parser.parse_args()

for binary in ("hyprctl", "grim", "wtype", "tesseract", "quickshell"):
    print(binary, "OK" if shutil.which(binary) else "missing")
with httpx.Client(timeout=3, trust_env=False) as client:
    try:
        r = client.get(BASE_URL + "/models", headers={"Authorization": "Bearer " + credential()})
        alias_present = r.is_success and any(item.get("id") == MODEL for item in r.json().get("data", []))
        print("Strata:", r.status_code, MODEL if alias_present else "expected alias unavailable")
    except Exception as exc:
        print("Strata unavailable:", type(exc).__name__)
    try:
        r = client.get("http://127.0.0.1:18284/health")
        print("Deixis:", r.status_code)
    except Exception as exc:
        print("Deixis unavailable:", type(exc).__name__)
print(
    "stt-whisper-small",
    "OK"
    if all(
        (SMALL / name).is_file()
        for name in (
            "small-encoder.int8.onnx",
            "small-decoder.int8.onnx",
            "small-tokens.txt",
        )
    )
    else "missing",
)
for model in ("tts-supertonic-3", "vad-silero"):
    print(model, "OK" if model_path(model, cache=CACHE) else "missing")

if args.audio:
    for device in list_devices():
        print(
            device.index,
            device.name,
            device.host_api,
            "input" if device.inputs else "",
            "output" if device.outputs else "",
        )
