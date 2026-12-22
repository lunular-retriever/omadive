"""Regressions for observed named-row and small-control failures."""
import unittest
import json
import sys
import subprocess
import time
from threading import Event, Timer
from types import SimpleNamespace
from unittest.mock import patch
from PIL import Image, ImageDraw
from dive import desktop
from dive.grounding import Target, accessibility_target, locate, ocr_target, target_unchanged
from dive.planner import explicit_checked, respond
from dive.task import TaskState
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

    def test_same_observation_reuses_accessibility_and_ocr_for_label_alternatives(self):
        window = {'address': '0x1', 'pid': 42, 'at': [0, 0], 'size': [700, 300]}
        shot = desktop.Capture(Image.new('RGB', (700, 300)), (0, 0), (700, 300), window)
        row = element('Settings', (100, 50, 100, 30))
        with patch('localdive.a11y.atspi.AtspiSource.snapshot', return_value=SimpleNamespace(elements=[row])) as query:
            self.assertEqual(accessibility_target(shot, 'Settings button', alternatives=['Settings']).label, 'Settings')
            query.assert_called_once()
        tsv = 'block_num\tpar_num\tline_num\ttext\tconf\tleft\ttop\twidth\theight\n1\t1\t1\tSettings\t95\t200\t100\t200\t60\n'
        with patch('dive.grounding.run_ocr', return_value=tsv) as query:
            self.assertEqual(ocr_target(shot, 'Settings button', alternatives=['Settings']).label, 'Settings')
            query.assert_called_once()

    def test_already_satisfied_control_needs_no_click_or_image(self):
        window = {'address': '0x1', 'class': 'fixture', 'title': 'Settings', 'at': [0, 0], 'size': [700, 300]}
        shot = desktop.Capture(Image.new('RGB', (700, 300)), (0, 0), (700, 300), window)
        context = SimpleNamespace(previous='0x1', snapshot=lambda refresh=False: {'active_window': window})
        calls = [('click_target', {'target': 'Force Breeze Theme'}),
                 ('verify_outcome', {'achieved': True, 'evidence': 'Unchecked', 'reply': 'Already disabled.'})]

        def plan(messages, schemas, *_):
            name, args = calls.pop(0)
            self.assertFalse(any(isinstance(m.get('content'), list) for m in messages))
            self.assertIn(name, [schema['function']['name'] for schema in schemas])
            return SimpleNamespace(content='', tool_calls=[{'id': name, 'function': {'name': name, 'arguments': json.dumps(args)}}])

        brain = SimpleNamespace(stream_plan=plan)
        task = TaskState()
        target = Target(150, 100, 'AT-SPI', 'Force Breeze Theme', False, role='checkbox')
        with patch('dive.planner.locate', return_value=target), patch('dive.planner.accessibility_target', return_value=target), patch('dive.desktop.hypr', return_value=window), patch('dive.desktop.click') as click:
            reply = ''.join(respond(brain, [{'role': 'system', 'content': ''}, {'role': 'user', 'content': 'Disable Force Breeze Theme.'}], True, capture_screen=lambda: shot, context=context, task=task))
            self.assertEqual(task.status, 'completed')
            self.assertEqual(reply, 'Already disabled.')
            click.assert_not_called()

    def test_stale_already_satisfied_state_blocks_completion(self):
        window = {'address': '0x1', 'class': 'fixture', 'title': 'Settings', 'at': [0, 0], 'size': [700, 300]}
        shot = desktop.Capture(Image.new('RGB', (700, 300)), (0, 0), (700, 300), window)
        context = SimpleNamespace(previous='0x1', snapshot=lambda refresh=False: {'active_window': window})
        calls = iter([('click_target', {'target': 'Force Breeze Theme'}),
                      ('verify_outcome', {'achieved': True, 'evidence': 'Unchecked', 'reply': 'Already disabled.'})])

        def plan(*_):
            call = next(calls, None)
            if call is None:
                return SimpleNamespace(content='Done.', tool_calls=[])
            name, args = call
            return SimpleNamespace(content='', tool_calls=[{'id': name, 'function': {'name': name, 'arguments': json.dumps(args)}}])

        task = TaskState()
        original = Target(150, 100, 'AT-SPI', 'Force Breeze Theme', False, role='checkbox')
        changed = Target(150, 100, 'AT-SPI', 'Force Breeze Theme', True, role='checkbox')
        with patch('dive.planner.locate', return_value=original), patch('dive.planner.accessibility_target', return_value=changed), patch('dive.desktop.hypr', return_value=window), patch('dive.desktop.click') as click:
            reply = ''.join(respond(SimpleNamespace(stream_plan=plan), [{'role': 'system', 'content': ''}, {'role': 'user', 'content': 'Disable Force Breeze Theme.'}], True, capture_screen=lambda: shot, context=context, task=task))
            self.assertNotEqual(task.status, 'completed')
            self.assertNotEqual(reply, 'Already disabled.')
            click.assert_not_called()

    def test_localization_ocr_timeout_falls_back_to_visual_grounding(self):
        shot = desktop.Capture(Image.new('RGB', (100, 100)), (0, 0), (100, 100))
        with patch('dive.grounding.accessibility_target', return_value=None), patch('dive.grounding.ocr_target', side_effect=subprocess.TimeoutExpired('tesseract', 3)), patch('dive.grounding.run_cancellable', return_value='{"x":500,"y":500}'):
            self.assertEqual(locate(shot, 'Plus button'), Target(50, 50, 'Deixis'))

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

    def test_subprocess_large_input_survives_communication_polling(self):
        data = b'x' * 1000000
        with desktop.cancellable(Event()):
            result = desktop.run(sys.executable, '-c', 'import sys,time; time.sleep(.25); print(len(sys.stdin.buffer.read()))', input_data=data, timeout=2)
        self.assertEqual(result.strip(), b'1000000')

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
