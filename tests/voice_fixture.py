from pathlib import Path
from time import monotonic
import numpy as np
import sherpa_onnx
from localdive.voice.models import get, model_path
from localdive.voice.stt import load_stt
from localdive.voice.tts import build_tts

cache = Path("artifacts/voice")
stt = load_stt("stt-whisper-tiny", cache=cache, num_threads=4, language="en")
model = build_tts(
    get("tts-supertonic-3"), model_path("tts-supertonic-3", cache=cache), num_threads=4
)
config = sherpa_onnx.GenerationConfig()
config.extra = {"lang": "en"}
config.sid = 0
config.num_steps = 5
start = monotonic()
audio = model.generate("Hello, the local assistant is ready.", config)
print(
    "TTS seconds",
    round(monotonic() - start, 2),
    "audio duration",
    round(len(audio.samples) / audio.sample_rate, 2),
)
start = monotonic()
samples = np.asarray(audio.samples, dtype=np.float32)
resampled = np.interp(
    np.arange(round(len(samples) * 16000 / audio.sample_rate))
    * audio.sample_rate
    / 16000,
    np.arange(len(samples)),
    samples,
).astype(np.float32)
print("STT", stt.transcribe(resampled, 16000), "seconds", round(monotonic() - start, 2))
