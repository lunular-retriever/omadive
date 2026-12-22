"""Local CPU speech with explicit PTT and conversation capture."""

import queue
import time
from pathlib import Path

import numpy as np
from localdive.voice.vad import SpeechDetector
from dive.conversation import Endpoint

from localdive.voice.audio import AudioPlayer, Microphone, resolve_device
from localdive.voice.models import model_path
from localdive.voice.stt import SherpaSTT, whisper_language
import sherpa_onnx
from localdive.voice.tts import load_tts

CACHE = Path(__file__).resolve().parents[1] / "artifacts/voice"
SMALL = CACHE / "sherpa-onnx-whisper-small"


class SmallSTT(SherpaSTT):
    def transcribe(self, audio, sample_rate):
        stream = self._recognizer.create_stream()
        stream.set_option("max_tokens_per_second", "12")
        stream.set_option("max_context_tokens", "256")
        stream.accept_waveform(
            sample_rate, np.asarray(audio, dtype=np.float32).reshape(-1)
        )
        self._recognizer.decode_stream(stream)
        return str(stream.result.text or "").strip()


def load_small(language):
    paths = [
        SMALL / name
        for name in (
            "small-encoder.int8.onnx",
            "small-decoder.int8.onnx",
            "small-tokens.txt",
        )
    ]
    if not all(path.is_file() for path in paths):
        raise RuntimeError("Whisper Small missing; run setup")
    return SmallSTT(
        sherpa_onnx.OfflineRecognizer.from_whisper(
            encoder=str(paths[0]),
            decoder=str(paths[1]),
            tokens=str(paths[2]),
            language=whisper_language(language),
            task="transcribe",
            num_threads=4,
            provider="cpu",
        )
    )


class Voice:
    def __init__(self, language="en", microphone=None, output=None):
        self.language = language
        self.microphone = microphone
        self.output = output
        self.recognizer = None
        self.speaker = None
        self.player = None
        self.mic = None
        self.samples = []
        self.count = 0
        self.level = 0.0
        self.detector = None
        self.endpoint = None
        self.blocks = None
        self.first_audio = None
        self.last_used = time.monotonic()

    def start_conversation(self, silence):
        self.last_used = time.monotonic()
        path = model_path("vad-silero", cache=CACHE)
        if not path:
            raise RuntimeError("Silero VAD missing; run setup")
        if self.detector is None:
            self.detector = SpeechDetector(path)
        self.detector.reset()
        self.endpoint = Endpoint(self.detector, silence)
        blocks = self.blocks = queue.Queue(maxsize=64)
        self.last_block = time.monotonic()
        self.overrun = False

        def on_block(block):
            self.last_block = time.monotonic()
            try:
                blocks.put_nowait(block)
            except queue.Full:
                self.overrun = True

        self.mic = Microphone(on_block, resolve_device(self.microphone, kind="input"))
        self.mic.open()

    def poll_conversation(self):
        if self.overrun or time.monotonic() - self.last_block > 3:
            raise RuntimeError("Microphone stream interrupted")
        for _ in range(64):
            try:
                block = self.blocks.get_nowait()
            except queue.Empty:
                break
            self.level = float(np.sqrt(np.mean(np.square(block))))
            audio = self.endpoint.feed(block)
            if audio is not None:
                return audio
        return None

    def close_conversation(self):
        try:
            self.close_mic()
        finally:
            self.endpoint = self.blocks = None
            self.last_used = time.monotonic()

    def start(self):
        self.last_used = time.monotonic()
        self.samples = []
        self.count = 0
        self.level = 0.0

        def on_block(block):
            if self.count < 16000 * 30:
                self.level = float(np.sqrt(np.mean(np.square(block))))
                self.samples.append(block.copy())
                self.count += len(block)

        self.mic = Microphone(on_block, resolve_device(self.microphone, kind="input"))
        self.mic.open()

    def close_mic(self):
        mic, self.mic = self.mic, None
        if mic:
            mic.close()

    def take_audio(self):
        try:
            self.close_mic()
        finally:
            audio, self.samples = self.samples, []
        return audio

    def transcribe(self, audio=None):
        if audio is None:
            audio = self.take_audio()
        if not audio:
            return ""
        samples = np.concatenate(audio)
        if np.max(np.abs(samples)) < 0.002:
            return ""
        peak = float(np.max(np.abs(samples)))
        if peak < 0.20:
            samples = samples * min(3.0, 0.20 / peak)
        samples = np.pad(samples, (1600, 2400))
        if self.recognizer is None:
            self.recognizer = load_small(self.language)
        try:
            return self.recognizer.transcribe(samples, 16000)
        finally:
            self.last_used = time.monotonic()

    def speak(self, sentences):
        self.first_audio = None
        if self.speaker is None:
            def on_play(block, rate):
                if self.first_audio is None and np.any(block):
                    self.first_audio = time.monotonic()

            if not model_path("tts-supertonic-3", cache=CACHE):
                raise RuntimeError("Speech model missing; run setup")
            self.player = AudioPlayer(resolve_device(self.output, kind="output"), on_play=on_play)
            self.speaker = load_tts(
                "tts-supertonic-3",
                cache=CACHE,
                num_threads=4,
                language=self.language,
                player=self.player,
            )
        try:
            self.speaker.speak(sentences)
        finally:
            # Playback stops immediately, but the upstream synthesis worker can
            # still be inside ONNX. Keep this request alive until it unwinds.
            # This also prevents a new CPU speech turn contending with it.
            worker = getattr(self.speaker, "_worker", None)
            if worker:
                worker.join()
            self.last_used = time.monotonic()

    def release_idle(self, idle_seconds=300):
        """Called by the UI only when no voice or planner turn is active."""
        if self.mic or time.monotonic() - self.last_used < idle_seconds:
            return False
        worker = getattr(self.speaker, "_worker", None)
        if worker and worker.is_alive():
            return False
        had_models = any(model is not None for model in (self.recognizer, self.speaker, self.detector))
        if self.player:
            self.player.close()
            self.player = None
        if had_models:
            self.recognizer = self.speaker = self.detector = None
        self.samples = []
        return had_models

    def stop(self):
        try:
            self.close_conversation()
        finally:
            self.samples = []
            if self.speaker:
                self.speaker.stop()
