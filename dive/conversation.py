"""Bounded local endpointing for explicitly opened conversation turns."""

from collections import deque
import re

from localdive.voice.vad import WINDOW_SIZE


class Endpoint:
    def __init__(self, detector, silence=0.8):
        self.detector = detector
        self.silence = silence
        self.before = deque(maxlen=16)  # 512 ms pre-roll
        self.audio = []
        self.quiet = 0
        self.voiced = 0
        self.paused = False
        self.unfinished = False

    @property
    def speaking(self):
        return self.voiced >= 3 * WINDOW_SIZE

    @property
    def silence_limit(self):
        # A short, uninterrupted utterance can finish sooner. Longer speech
        # and a previous hesitation get more time to complete the thought.
        if self.unfinished:
            return min(2.2, self.silence * 1.5)
        if self.paused or self.voiced >= 2 * 16000:
            return min(2.2, self.silence * 1.3)
        if self.voiced <= .8 * 16000 and self.speaking:
            return max(.4, self.silence * .84)
        return self.silence

    def note_partial(self, text):
        # A provisional phrase can justify extra listening time only. Whisper
        # can invent punctuation and revise words as more audio arrives.
        words = re.findall(r"\w+", text.casefold())
        self.unfinished = bool(words and (
            words[-1] in {"and", "or", "the", "a", "to", "with", "because",
                          "und", "oder", "der", "die", "das", "mit", "weil", "zu"}
            or " ".join(words) in {
                "could you explain", "can you explain", "could you tell me",
                "can you tell me", "how do i", "what if", "i want to",
                "kannst du mir erklären", "kannst du mir sagen", "ich möchte",
            }
        ))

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
            if self.quiet >= .25 * 16000:
                self.paused = True
            self.voiced += WINDOW_SIZE
            self.quiet = 0
        else:
            self.quiet += WINDOW_SIZE
        if self.quiet >= self.silence_limit * 16000 or len(self.audio) * WINDOW_SIZE >= 30 * 16000:
            audio = self.audio if self.voiced >= 0.096 * 16000 else []
            self.audio = []
            self.quiet = self.voiced = 0
            self.paused = False
            self.unfinished = False
            self.detector.reset()
            return audio
        return None


# These are explicit session commands. Longer contextual questions continue to
# the planner, even when they start with "wait" or mention stopping.
END_COMMANDS = {
    "stop listening", "that s all stop listening", "thats all stop listening",
    "please stop listening", "okay stop listening", "that is all stop listening",
    "end conversation", "stop conversation", "hör auf zuzuhören",
    "bitte hör auf zuzuhören", "gespräch beenden", "beende das gespräch",
}
INTERRUPT_COMMANDS = {
    "stop", "cancel", "stop doing that", "cancel the task", "stop the task",
    "wait", "please stop", "stopp", "warte", "abbrechen",
}


def session_command(text):
    command = " ".join(re.findall(r"\w+", text.casefold()))
    if command in END_COMMANDS:
        return "end"
    if command in INTERRUPT_COMMANDS:
        return "interrupt"
    return None


def guided_followup(text, language, instruction):
    """Resolve the observed English Y/why homophone only in a guided exchange."""
    if language == "en" and instruction and re.fullmatch(r"y[.!?]?", text.strip(), re.I):
        return "Why?"
    return text


def spoken_sentences(text, language, limit=800):
    """Keep the verified written answer intact and omit markup from playback."""
    text = re.sub(r"```[\s\S]*?```|```[\s\S]*$", "", text)
    text = re.sub(r"\[([^]]+)\]\([^)]*\)", r"\1", text)
    text = re.sub(r"(?m)^\s*(?:#{1,6}\s+|[-*]\s+|\d+\.\s+)", "", text)
    text = re.sub(r"[\*`#_]", "", text)
    text = " ".join(text.split())
    if text.startswith(("{", "[")) or not text:
        return ["Die Details stehen im Fenster." if language == "de" else "The details are in the window."]
    sentences = re.split(r"(?<=[.!?])\s+", text)
    result = []
    length = 0
    for sentence in sentences:
        if length + len(sentence) > limit and (result or len(sentence) > 800):
            result.append("Weitere Details stehen im Fenster." if language == "de" else "More details are in the window.")
            break
        # A long sentence with a natural clause boundary can start audio sooner.
        # Short sentences retain their original prosody.
        if len(sentence) > 230 and (boundary := re.search(r"[,;:]\s+", sentence[90:200])):
            split = 90 + boundary.end()
            result.extend((sentence[:split].strip(), sentence[split:].strip()))
        else:
            result.append(sentence)
        length += len(sentence)
    return result
