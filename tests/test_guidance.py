"""Focused M13 activation, scope and debouncing regressions."""

import unittest
from unittest.mock import patch

from PIL import Image, ImageDraw

from dive.guidance import GuidedSession, Observation, requested, sample


def window(address='0x1', workspace=4, title='Settings'):
    return {'address': address, 'class': 'test-settings', 'pid': 42,
            'workspace': {'id': workspace}, 'title': title}


def observation(rect=None, key=('0x1',)):
    image = Image.new('L', (256, 192))
    if rect:
        ImageDraw.Draw(image).rectangle(rect, fill=255)
    return Observation(key, image, Image.new('L', image.size, 255))


class GuidanceTests(unittest.TestCase):
    def test_explicit_activation(self):
        self.assertTrue(requested('Walk me through this'))
        self.assertTrue(requested('Help me configure the audio settings'))
        self.assertFalse(requested('What is this setting?'))
        self.assertFalse(requested('Highlight Settings'))

    def test_scope_and_sensitive_context(self):
        session = GuidedSession('Configure audio', window(), frozenset({'0x3'}))
        self.assertTrue(session.relevant(window('0x2')))
        self.assertFalse(session.relevant(window('0x3')))
        self.assertFalse(session.relevant(window(workspace=3)))
        self.assertFalse(session.relevant(window(title='Password')))
        with patch('dive.desktop.hypr', return_value=window(workspace=3)), patch('dive.desktop.capture_window') as capture:
            self.assertIsNone(sample(session))
            capture.assert_not_called()

    def test_stable_progress_and_noise(self):
        session = GuidedSession('Configure audio', window())
        blank = observation()
        change = observation((10, 10, 20, 20))
        self.assertFalse(session.observe(blank))
        self.assertFalse(session.observe(observation((0, 0, 1, 1))))
        self.assertFalse(session.observe(change))
        self.assertFalse(session.observe(blank))
        self.assertFalse(session.observe(change))
        self.assertTrue(session.observe(change))
        self.assertFalse(session.observe(change))

    def test_mask_and_dialog_change(self):
        before = observation()
        after = observation((10, 10, 20, 20))
        ImageDraw.Draw(after.mask).rectangle((10, 10, 20, 20), fill=0)
        self.assertFalse(after.differs(before))
        after.key = ('0x2',)
        self.assertTrue(after.differs(before))

    def test_existing_task_keeps_guided_objective_on_followup(self):
        from dive.task import TaskState
        task = TaskState(guidance=GuidedSession('Configure audio', window()))
        task.guidance.last_highlighted_control = 'Audio'
        task.begin('Why?', False)
        self.assertEqual(task.root_objective, 'Configure audio')
        self.assertEqual(task.context()['guidance']['objective'], 'Configure audio')
        self.assertEqual(task.context()['guidance']['last_highlighted_control'], 'Audio')

    def test_unique_dialog_parent_scope(self):
        modal = {**window('0x2'), 'class': 'dialog', 'floating': True}
        parent = window('0x1')
        session = GuidedSession.from_activation('Configure audio', modal, [modal, parent])
        self.assertTrue(session.relevant(parent))
        ambiguous = GuidedSession.from_activation('Configure audio', modal, [modal, parent, window('0x3')])
        self.assertFalse(ambiguous.relevant(parent))
        self.assertFalse(session.relevant({**parent, 'pid': 43}))
