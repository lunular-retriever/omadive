"""Endpoint and spoken presentation regressions without an audio server."""
import unittest
import numpy as np
from dive.conversation import Endpoint, session_command, spoken_sentences


class Detector:
    def is_speech(self, block):
        return bool(block[0])

    def reset(self):
        pass


class ConversationTests(unittest.TestCase):
    def setUp(self):
        self.endpoint = Endpoint(Detector())
        self.quiet = np.zeros(512, dtype=np.float32)
        self.speech = np.ones(512, dtype=np.float32)

    def feed(self, block, count):
        return [result for _ in range(count) if (result := self.endpoint.feed(block)) is not None]

    def test_idle_short_command_and_pause(self):
        self.assertEqual(self.feed(self.quiet, 100), [])
        self.assertEqual(len(self.endpoint.before), 16)
        self.assertEqual(self.feed(self.speech, 5), [])
        self.assertTrue(self.endpoint.speaking)
        self.assertEqual(self.feed(self.quiet, 20), [])
        self.assertEqual(self.feed(self.speech, 5), [])
        turns = self.feed(self.quiet, 25)
        self.assertEqual(len(turns), 1)
        self.assertTrue(np.array_equal(turns[0][0], self.quiet))
        self.assertFalse(self.endpoint.speaking)
        self.assertEqual(self.feed(self.quiet, 100), [])

    def test_short_accidental_sound_and_max_duration(self):
        self.feed(self.speech, 2)
        self.assertEqual(self.feed(self.quiet, 25), [[]])
        turns = self.feed(self.speech, 938)
        self.assertEqual(len(turns), 1)
        self.assertLessEqual(len(turns[0]) * 512, 30 * 16000 + 512)

    def test_session_commands_preserve_questions(self):
        self.assertEqual(session_command("That's all. Stop listening."), "end")
        self.assertEqual(session_command("Gespräch beenden"), "end")
        self.assertEqual(session_command("Stop doing that."), "interrupt")
        self.assertIsNone(session_command("Wait, what does that option actually do?"))
        self.assertIsNone(session_command("Stop playing music"))

    def test_spoken_answer_omits_markup(self):
        self.assertEqual(spoken_sentences('**Open Settings.** Then click Audio.\n```json\n{}\n```', 'en'),
                         ['Open Settings.', 'Then click Audio.'])
        self.assertEqual(spoken_sentences('```json\n{}\n```', 'de'), ['Die Details stehen im Fenster.'])
