"""M22 preview isolation and output gating regressions."""

import threading
import unittest
from unittest.mock import patch

import numpy as np

from dive.voice import GatedPlayer, Voice


class VoiceTests(unittest.TestCase):
    def test_preview_cancel_and_final_use_one_recognizer(self):
        voice = Voice()
        entered = threading.Event()
        release = threading.Event()
        blocks = [np.full(512, .2, dtype=np.float32)] * 42

        class Recognizer:
            def transcribe(self, audio, rate):
                if not entered.is_set():
                    entered.set()
                    release.wait(2)
                    return "obsolete partial"
                return "final instruction"

        voice.recognizer = Recognizer()
        voice.start_preview()
        voice.prepare_preview(blocks, 0)
        self.assertTrue(entered.wait(1))
        voice.stop_preview()
        self.assertFalse(voice.release_idle(0))
        voice.start_preview()
        voice.prepare_preview(blocks, 0)
        self.assertEqual(voice.partial_text(), "")
        release.set()
        voice.preview_worker.join(2)
        self.assertEqual(voice.partial_text(), "")
        voice.stop_preview()
        self.assertEqual(voice.transcribe(blocks), "final instruction")

    def test_first_audio_waits_for_capture_gate(self):
        player = GatedPlayer()
        player._rate = 16000
        cancelled = threading.Event()
        gates = []
        samples = np.ones(512, dtype=np.float32)
        player.prepare(lambda: not cancelled.is_set(), lambda: gates.append("closed") or True)
        player.begin()
        with patch.object(player, "_open"):
            player.enqueue(samples, 16000)
            player.enqueue(samples, 16000)
            self.assertEqual(gates, ["closed"])
            self.assertEqual(len(player._chunks), 2)
            cancelled.set()
            player.enqueue(samples, 16000)
            output = np.empty((512, 1), dtype=np.float32)
            player._fill(output, 512, None, None)
            self.assertFalse(np.any(output))
            player.stop()
            self.assertEqual(len(player._chunks), 0)

    def test_cancel_during_capture_gate_never_enqueues(self):
        player = GatedPlayer()
        cancelled = threading.Event()
        player.prepare(lambda: not cancelled.is_set(), lambda: cancelled.set() or True)
        player.begin()
        with patch.object(player, "_open") as open_stream:
            player.enqueue(np.ones(512, dtype=np.float32), 16000)
            open_stream.assert_not_called()
            self.assertFalse(player._chunks)
