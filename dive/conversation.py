"""Bounded local endpointing for explicitly opened conversation turns."""

from collections import deque

from localdive.voice.vad import WINDOW_SIZE


class Endpoint:
    def __init__(self, detector, silence=0.8):
        self.detector = detector
        self.silence = silence
        self.before = deque(maxlen=16)  # 512 ms pre-roll
        self.audio = []
        self.quiet = 0
        self.voiced = 0

    @property
    def speaking(self):
        return bool(self.audio)

    def feed(self, block):
        speech = self.detector.is_speech(block)
        if not self.audio:
            self.before.append(block)
            if speech:
                self.audio = list(self.before)
                self.before.clear()
                self.voiced = WINDOW_SIZE
            return None
        self.audio.append(block)
        if speech:
            self.voiced += WINDOW_SIZE
            self.quiet = 0
        else:
            self.quiet += WINDOW_SIZE
        if self.quiet >= self.silence * 16000 or len(self.audio) * WINDOW_SIZE >= 30 * 16000:
            audio = self.audio if self.voiced >= 0.096 * 16000 else []
            self.audio = []
            self.quiet = self.voiced = 0
            self.detector.reset()
            return audio
        return None
