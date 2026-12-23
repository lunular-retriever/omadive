"""Endpoint and spoken presentation regressions without an audio server."""
import unittest
import numpy as np
from dive.conversation import Endpoint, guided_followup, session_command, spoken_sentences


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
        self.assertEqual(self.feed(self.quiet, 25), [])
        turns = self.feed(self.quiet, 8)
        self.assertEqual(len(turns), 1)
        self.assertTrue(np.array_equal(turns[0][0], self.quiet))
        self.assertFalse(self.endpoint.speaking)
        self.assertEqual(self.feed(self.quiet, 100), [])

    def test_short_endpoint_and_long_hesitation(self):
        self.feed(self.speech, 12)
        self.assertEqual(self.feed(self.quiet, 20), [])
        self.assertEqual(len(self.feed(self.quiet, 1)), 1)
        self.feed(self.speech, 70)
        self.assertEqual(self.feed(self.quiet, 30), [])
        self.feed(self.speech, 8)
        self.assertEqual(len(self.feed(self.quiet, 33)), 1)

    def test_incomplete_partial_only_extends_endpoint(self):
        self.feed(self.speech, 34)
        self.endpoint.note_partial("Could you explain?")
        self.assertEqual(self.feed(self.quiet, 30), [])
        self.feed(self.speech, 10)
        self.endpoint.note_partial("Could you explain why?")
        self.assertEqual(len(self.feed(self.quiet, 33)), 1)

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

    def test_guided_homophone_is_read_only_and_contextual(self):
        self.assertEqual(guided_followup("Y", "en", "Click 7."), "Why?")
        self.assertEqual(guided_followup("Y", "en", ""), "Y")
        self.assertEqual(guided_followup("Type Y", "en", "Click 7."), "Type Y")
        self.assertEqual(guided_followup("Y", "de", "Klicke auf 7."), "Y")

    def test_spoken_answer_omits_markup(self):
        self.assertEqual(spoken_sentences('One sentence. Another sentence.', 'en', limit=13),
                         ['One sentence.', 'More details are in the window.'])
        self.assertEqual(spoken_sentences('**Open Settings.** Then click Audio.\n```json\n{}\n```', 'en'),
                         ['Open Settings.', 'Then click Audio.'])
        self.assertEqual(spoken_sentences('```json\n{}\n```', 'de'), ['Die Details stehen im Fenster.'])
