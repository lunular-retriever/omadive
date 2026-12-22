"""Regressions for observed named-row and small-control failures."""
import unittest
import sys
import time
from threading import Event, Timer
from types import SimpleNamespace
from unittest.mock import patch
from PIL import Image, ImageDraw
from dive import desktop
from dive.grounding import Target, accessibility_target, target_unchanged
from dive.planner import explicit_checked
from dive.highlight import Highlight


def element(name, box, checked=False):
    x, y, w, h = box
    return SimpleNamespace(name=name, role='checkbox', checked=checked, expanded=None,
                           enabled=True, visible=True, box=box, center=(x+w//2, y+h//2))


class M16Tests(unittest.TestCase):
    def test_named_row_resolves_physical_switch_in_detail_crop(self):
        row = element("Force KDE's Breeze theme when Easy Effects starts", (100, 50, 538, 77))
        switch = element('', (584, 78, 42, 21), checked=True)
        other = element('', (584, 165, 42, 21))
        window = {'address': '0x1', 'pid': 42, 'at': [0, 0], 'size': [700, 300]}
        shot = desktop.Capture(Image.new('RGB', (700, 300)), (0, 0), (700, 300), window)
        crop = desktop.region_capture(shot, 780, 200, 980, 380)
        with patch('localdive.a11y.atspi.AtspiSource.snapshot', return_value=SimpleNamespace(elements=[row, switch, switch, other])):
            point = accessibility_target(crop, 'Force Breeze Theme switch')
            self.assertEqual((point.x, point.y, point.checked), (605, 88, True))
            self.assertEqual(point.bounds, switch.box)

    def test_distinct_matching_state_rows_are_ambiguous(self):
        window = {'address': '0x1', 'pid': 42, 'at': [0, 0], 'size': [700, 300]}
        shot = desktop.Capture(Image.new('RGB', (700, 300)), (0, 0), (700, 300), window)
        rows = [element('Force Breeze theme', (100, 50, 538, 77)), element('Force Breeze theme', (100, 150, 538, 77))]
        with patch('localdive.a11y.atspi.AtspiSource.snapshot', return_value=SimpleNamespace(elements=rows)):
            self.assertIsNone(accessibility_target(shot, 'Force Breeze theme'))

    def test_desired_state_long_accessible_label(self):
        label = "Force KDE's Breeze theme when Easy Effects starts"
        self.assertIs(explicit_checked('Enable Force Breeze Theme.', label, label), True)
        self.assertIs(explicit_checked('Turn Force Breeze Theme off.', 'Force Breeze Theme switch', label), False)
        self.assertIsNone(explicit_checked("Don't enable Force Breeze Theme.", 'Force Breeze Theme', label))
        self.assertIsNone(explicit_checked('Click the switch.', label, label))

    def test_small_switch_change_invalidates_target(self):
        image = Image.new('RGB', (100, 100), 'white')
        before = desktop.Capture(image, (0, 0), (100, 100))
        changed = image.copy()
        ImageDraw.Draw(changed).rectangle((48, 47, 53, 52), fill='black')
        after = desktop.Capture(changed, (0, 0), (100, 100))
        self.assertFalse(target_unchanged(before, after, Target(50, 50, 'AT-SPI')))

    def test_fractional_crop_maps_both_edges(self):
        shot = desktop.Capture(Image.new('RGB', (1250, 750)), (-800, 17), (1000, 600))
        crop = desktop.pixel_crop(shot, (3, 3, 8, 8))
        self.assertEqual(crop.origin, (-798, 19))
        self.assertEqual(crop.logical_size, (4, 4))

    def test_subprocess_input_cancellation(self):
        cancelled = Event()
        timer = Timer(.1, cancelled.set)
        timer.start()
        started = time.monotonic()
        try:
            with desktop.cancellable(cancelled), self.assertRaisesRegex(RuntimeError, 'Cancelled'):
                desktop.run(sys.executable, '-c', 'import time; time.sleep(10)', input_data=b'x' * 1000000)
            self.assertLess(time.monotonic() - started, 1.5)
        finally:
            timer.cancel()

    def test_one_off_reply_preserves_live_marker(self):
        highlight = Highlight()
        highlight.process = SimpleNamespace(poll=lambda: None)
        highlight.key = (30, 40, 6, '#fff', '', '#000', '#fff', True, 'DIVE')
        with patch.object(highlight, 'show') as show:
            self.assertTrue(highlight.show_marked_reply('Select the switch.'))
            show.assert_called_once_with(30, 40, 6, '#fff', 'Select the switch.', '#000', '#fff', marker=True, header='DIVE')
