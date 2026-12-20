"""One short bilingual quality/resource check for the upgraded recognizer."""

from pathlib import Path
from time import monotonic
import numpy as np
import sherpa_onnx
from dive.voice import load_small, CACHE
from localdive.voice.models import get, model_path
from localdive.voice.tts import build_tts


def stats():
    info = Path("/proc/meminfo").read_text().splitlines()
    vm = Path("/proc/vmstat").read_text().splitlines()
    print(
        [x for x in info if x.startswith("MemAvailable:")],
        [x for x in vm if x.startswith(("pswpin ", "pswpout "))],
        Path("/proc/pressure/memory").read_text().splitlines()[0],
        flush=True,
    )


stats()
tts = build_tts(
    get("tts-supertonic-3"), model_path("tts-supertonic-3", cache=CACHE), num_threads=4
)
for lang, text in [
    ("en", "Open Firefox and switch to workspace three."),
    ("de", "Öffne Firefox und wechsle zu Arbeitsfläche drei."),
]:
    r = load_small(lang)
    config = sherpa_onnx.GenerationConfig()
    config.extra = {"lang": lang}
    config.sid = 0
    config.num_steps = 5
    audio = tts.generate(text, config)
    s = np.asarray(audio.samples, dtype=np.float32)
    s = np.interp(
        np.arange(round(len(s) * 16000 / audio.sample_rate))
        * audio.sample_rate
        / 16000,
        np.arange(len(s)),
        s,
    ).astype(np.float32)
    stats()
    t = monotonic()
    print(
        lang,
        r.transcribe(s, 16000),
        "warm seconds",
        round(monotonic() - t, 2),
        flush=True,
    )
    stats()
    del r
