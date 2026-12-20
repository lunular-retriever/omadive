"""CPU speech models, loaded only when used; microphone opens only during PTT."""

from pathlib import Path
import numpy as np

from localdive.voice.audio import AudioPlayer, Microphone, resolve_device
from localdive.voice.models import model_path
from localdive.voice.stt import load_stt
from localdive.voice.tts import load_tts

CACHE = Path(__file__).resolve().parents[1] / "artifacts/voice"


class Voice:
    def __init__(self, language="en", microphone=None, output=None):
        self.language = language
        self.microphone = microphone
        self.output = output
        self.recognizer = None
        self.speaker = None
        self.mic = None
        self.samples = []
        self.count = 0

    def start(self):
        self.samples = []
        self.count = 0

        def on_block(block):
            if self.count < 16000 * 30:
                self.samples.append(block.copy())
                self.count += len(block)

        self.mic = Microphone(on_block, resolve_device(self.microphone, kind="input"))
        self.mic.open()

    def close_mic(self):
        if self.mic:
            self.mic.close()
            self.mic = None

    def transcribe(self):
        self.close_mic()
        audio, self.samples = self.samples, []
        if not audio:
            return ""
        samples = np.concatenate(audio)
        if np.max(np.abs(samples)) < 0.002:
            return ""
        if self.recognizer is None:
            if not model_path("stt-whisper-tiny", cache=CACHE):
                raise RuntimeError("Speech model missing; run setup")
            self.recognizer = load_stt(
                "stt-whisper-tiny", cache=CACHE, num_threads=4, language=self.language
            )
        return self.recognizer.transcribe(samples, 16000)

    def speak(self, sentences):
        if self.speaker is None:
            if not model_path("tts-supertonic-3", cache=CACHE):
                raise RuntimeError("Speech model missing; run setup")
            self.speaker = load_tts(
                "tts-supertonic-3",
                cache=CACHE,
                num_threads=4,
                language=self.language,
                player=AudioPlayer(resolve_device(self.output, kind="output")),
            )
        self.speaker.speak(sentences)

    def stop(self):
        self.close_mic()
        self.samples = []
        if self.speaker:
            self.speaker.stop()
