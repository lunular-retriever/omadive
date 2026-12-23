"""Qt conversation turn and interruption test with simulated audio and reasoning."""
import os
import tempfile
import threading
import time
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

runtime = tempfile.TemporaryDirectory(prefix='dive-conversation-')
os.environ['XDG_RUNTIME_DIR'] = runtime.name
os.environ['XDG_CONFIG_HOME'] = str(Path(runtime.name, 'config'))
os.environ['QT_QPA_PLATFORM'] = 'offscreen'
from PySide6.QtWidgets import QApplication
from dive.ui import Assistant
from dive.guidance import GuidedSession

app = QApplication([])
Path(runtime.name, 'omarchy-dive').mkdir()
window = Assistant()


class FakeVoice:
    level = 0.1
    speaker = None
    first_audio = None

    def __init__(self):
        self.open = False
        self.endpoint = SimpleNamespace(speaking=False)
        self.audio = None
        self.transcript = ''
        self.playing = threading.Event()
        self.release = threading.Event()
        self.block_speech = False
        self.block_synthesis = False
        self.synthesizing = threading.Event()
        self.fail = False

    def start_conversation(self, silence):
        assert not self.open
        self.open = True
        self.endpoint.speaking = False

    def poll_conversation(self):
        if self.fail:
            raise RuntimeError('simulated disconnect')
        audio, self.audio = self.audio, None
        return audio

    def partial_text(self):
        return "Provisional text"

    def poll_ptt_preview(self):
        pass

    def close_conversation(self):
        self.open = False
        self.endpoint.speaking = False

    def start(self):
        assert not self.open
        self.open = True

    def take_audio(self):
        self.open = False
        return ['ptt']

    def transcribe(self, audio):
        assert not self.open
        return self.transcript

    def speak(self, sentences, *, permitted, before_play):
        for sentence in sentences:
            if self.block_synthesis:
                self.synthesizing.set()
                while permitted() and self.block_synthesis:
                    time.sleep(.005)
                self.synthesizing.clear()
            if not permitted() or not before_play():
                return
            assert not self.open
            self.playing.set()
            if self.block_speech:
                assert self.release.wait(3)
            self.playing.clear()

    def stop(self):
        self.close_conversation()
        self.release.set()


class Brain:
    def close(self):
        pass


voice = window.voice = FakeVoice()
requests = []
action_dispatched = threading.Event()
interrupted_reasoning = threading.Event()
queued_action = threading.Event()


def response(brain, history, action, confirm, cancelled, capture, mark, chunk, status, **kwargs):
    requests.append(history)
    if history[-1]["content"] == 'Staged action':
        assert action
        action_dispatched.set()
        if cancelled.wait(2):
            interrupted_reasoning.set()
            return
        queued_action.set()
    answer = 'Verified answer.'
    chunk(answer)
    yield answer


def wait_for(test, seconds=3):
    end = time.monotonic() + seconds
    while not test() and time.monotonic() < end:
        app.processEvents()
        time.sleep(.01)
    assert test()


def utterance(text):
    assert voice.open
    voice.transcript = text
    voice.audio = ['simulated']
    window.poll_conversation()
    assert not voice.open


with patch('dive.ui.ensure_strata'), patch('dive.ui.StrataBrain', Brain), patch('dive.ui.respond', response):
    window.toggle_conversation()
    assert window.conversation and voice.open and window.speak.isChecked()
    window.toggle_mute()
    assert not voice.open and window.conversation_muted
    window.toggle_mute()
    wait_for(lambda: voice.open)
    utterance('First question')
    wait_for(lambda: voice.open and not window.busy)
    utterance('Follow-up question')
    wait_for(lambda: voice.open and not window.busy)
    assert len(requests) == 2 and 'First question' in str(requests[1])
    voice.block_synthesis = True
    utterance('Preparing answer')
    wait_for(lambda: voice.synthesizing.is_set() and voice.open)
    assert voice.open and window.busy and not voice.playing.is_set()
    obsolete = window.cancelled
    voice.endpoint.speaking = True
    window.poll_conversation()
    assert obsolete.is_set() and voice.open
    assert window.compact_query.toolTip().startswith("Partial:")
    voice.block_synthesis = False
    voice.endpoint.speaking = False
    utterance('Wait')
    wait_for(lambda: voice.open and not window.busy)
    assert len(requests) == 3 and not voice.playing.is_set()
    # A typed redirection also discards a live provisional voice instruction.
    voice.endpoint.speaking = True
    window.poll_conversation()
    assert window.compact_query.toolTip().startswith("Partial:")
    window.start_request("What is the current state?")
    wait_for(lambda: voice.open and not window.busy)
    assert len(requests) == 4 and next(
        entry["content"] for entry in reversed(requests[-1]) if entry["role"] == "user"
    ) == "What is the current state?"
    assert not window.compact_query.toolTip().startswith("Partial:")
    voice.block_speech = True
    voice.release.clear()
    utterance('Long answer')
    wait_for(voice.playing.is_set)
    assert not voice.open  # own TTS cannot reach the conversational detector
    start = time.monotonic()
    voice.transcript = 'Wait'
    window.start_ptt()
    window.end_ptt()
    wait_for(lambda: voice.open and not window.busy)
    print(f'Simulated PTT interruption/handoff: {time.monotonic() - start:.2f}s')
    assert len(requests) == 5
    voice.block_speech = False
    window.mode.setCurrentText('Action')
    utterance('Staged action')
    wait_for(action_dispatched.is_set)
    wait_for(lambda: voice.open and window.busy)
    # Detect a new utterance while the previous task is reasoning, before TTS.
    start = time.monotonic()
    voice.endpoint.speaking = True
    window.poll_conversation()
    wait_for(interrupted_reasoning.is_set)
    assert not queued_action.is_set() and voice.open
    print(f'Simulated speech-onset cancellation: {time.monotonic() - start:.2f}s')
    voice.endpoint.speaking = False
    utterance('Stop doing that')
    wait_for(lambda: voice.open and not window.busy)
    assert len(requests) == 6 and not queued_action.is_set()
    window.mode.setCurrentText('Guidance')
    session = GuidedSession('Configure setting', {'address': '0x1'})
    window.task.guidance = session
    session.status = 'Waiting'
    hold = threading.Event()
    window.cancelled = threading.Event()
    window.hide_for_capture(hold)
    window.poll_conversation()
    assert not window.compact.isVisible()
    window.capture_done(window.cancelled)
    assert window.compact.isVisible()
    voice.endpoint.speaking = True
    window.poll_conversation()
    with patch.object(window, 'start_request') as start_request:
        window.guidance_sample(session, None, window.cancelled)
        start_request.assert_not_called()
        assert session.status == 'Waiting'
    voice.endpoint.speaking = False
    window.conversation_speaking = False
    utterance('Stop listening')
    wait_for(lambda: not window.conversation and not window.busy)
    assert not voice.open and session.status == 'Paused'
    window.toggle_conversation()
    window.conversation_last -= 2000
    window.poll_conversation()
    assert not voice.open and not window.conversation
    window.toggle_conversation()
    voice.fail = True
    window.poll_conversation()
    assert not voice.open and not window.conversation
    voice.fail = False
    window.toggle_conversation()
    window.cancel()
    assert not voice.open and not window.conversation and window.task.guidance is None
window.server.close()
runtime.cleanup()
print('Session lifecycle, turn serialization, context, muted capture, PTT interruption, guided suppression, voice end, timeout and disconnect passed')
