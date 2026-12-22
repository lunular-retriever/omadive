"""Observation generations, pixel freshness and shared local derivations."""

import json
from threading import Event
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from PIL import Image

from dive.desktop import Capture
from dive.grounding import Target, ocr_target, read_ocr
from dive.guidance import GuidedSession, fingerprint, sample
from dive.planner import _respond
from dive.task import TaskState
from dive.observation import ObservationManager


class ObservationTests(unittest.TestCase):
    def setUp(self):
        self.manager = ObservationManager()
        self.token = Event()
        self.manager.begin(self.token)
        self.window = {"address": "0x1", "at": [0, 0], "size": [40, 40]}
        self.shot = Capture(Image.new("RGB", (40, 40)), (0, 0), (40, 40), self.window)
        self.key = "window", "0x1"

    def test_share_only_fresh_observations(self):
        with patch("dive.observation.time.monotonic", side_effect=[1, 1.2, 1.22, 3, 3.1]):
            with patch.object(self, "read", return_value=self.shot, create=True) as read:
                request = lambda **kwargs: self.manager.frame(self.token, self.key, self.window, read, **kwargs)
                self.assertFalse(request()[1])
                self.assertTrue(request()[1])
                self.assertFalse(request(force=True)[1])
                self.assertFalse(request()[1])
                self.manager.invalidate()
                self.assertFalse(request()[1])
                self.assertEqual(read.call_count, 4)

    def test_only_automatic_continuation_can_adopt_sample(self):
        self.manager.frame(self.token, self.key, self.window, lambda: self.shot)
        next_token = Event()
        self.manager.begin(next_token, continuing=True)
        self.assertTrue(self.manager.frame(next_token, self.key, self.window, self.fail)[1])
        self.manager.end(self.token)
        self.assertTrue(self.manager.frame(next_token, self.key, self.window, self.fail)[1])
        next_token.set()
        self.manager.end(next_token)
        with self.assertRaisesRegex(RuntimeError, "cancelled"):
            self.manager.frame(next_token, self.key, self.window, self.fail)
        self.assertFalse(self.manager.frame(Event(), self.key, self.window, lambda: self.shot)[1])

    def test_reject_frame_from_different_geometry(self):
        moved = dict(self.window, at=[40, 40])
        with self.assertRaisesRegex(RuntimeError, "Window changed"):
            self.manager.frame(self.token, self.key, moved, lambda: self.shot)

    def test_ocr_localization_and_read_share_one_run(self):
        tsv = "block_num\tpar_num\tline_num\tleft\ttop\twidth\theight\tconf\ttext\n1\t1\t1\t10\t20\t20\t20\t98\tSettings\n"
        with self.manager.use(self.token), patch("dive.grounding.run_ocr", return_value=tsv) as run:
            self.assertEqual(read_ocr(self.shot), "Settings")
            target = ocr_target(self.shot, "Settings")
            self.assertEqual((target.x, target.y), (10, 15))
            run.assert_called_once()


    def test_visible_progress_skips_redundant_accessibility_scan(self):
        window = dict(self.window, pid=42, workspace={"id": 4}, **{"class": "fixture"})
        before = Capture(self.shot.image, self.shot.origin, self.shot.logical_size, window)
        after = Capture(Image.new("RGB", self.shot.image.size, "white"), before.origin, before.logical_size, window)
        guide = GuidedSession("Open menu", window)
        target = Target(10, 10, "AT-SPI", "Menu", expanded=False, bounds=(5, 5, 10, 10))
        baseline = fingerprint(before, clean=True)
        baseline.controls = None, False
        with patch("dive.desktop.hypr", return_value=window), patch("dive.grounding.accessibility_target") as accessibility:
            observed = sample(guide, target, lambda _: after, baseline=baseline)
            self.assertTrue(observed.differs(baseline))
            accessibility.assert_not_called()
            accessibility.return_value = Target(10, 10, "AT-SPI", "Menu", expanded=True, bounds=target.bounds)
            checked = sample(guide, target, lambda _: before, baseline=baseline)
            self.assertTrue(checked.differs(baseline))
            accessibility.assert_called_once_with(before, "Menu", fresh=True)

    def test_bundled_guide_checks_target_before_publishing(self):
        window = dict(self.window, pid=42, workspace={"id": 4}, **{"class": "fixture"})
        shot = Capture(self.shot.image, self.shot.origin, self.shot.logical_size, window)
        context = SimpleNamespace(previous="0x1", snapshot=lambda refresh=False: {"active_window": window})
        target = Target(10, 10, "AT-SPI", "Settings")
        step = dict(instruction="Click Settings.", expected="Settings opens", completion="Settings is open",
                    progress="", uncertainty="", status="waiting", target="Settings")
        tool_call = {"id": "guide", "type": "function",
                     "function": {"name": "guide_step", "arguments": json.dumps(step)}}
        for unchanged in (True, False):
            with self.subTest(unchanged=unchanged):
                task = TaskState(guidance=GuidedSession("Open Settings", window))
                plans = iter([[tool_call], []])
                brain = SimpleNamespace(stream_plan=lambda *_: SimpleNamespace(
                    content="", tool_calls=next(plans, [])))
                marks = []
                messages = [{"role": "system", "content": ""}, {"role": "user", "content": "Open Settings"}]
                with patch("dive.desktop.hypr", return_value=window), patch("dive.planner.locate", return_value=target), patch(
                    "dive.planner.target_unchanged", return_value=unchanged
                ):
                    result = "".join(_respond(
                        brain, messages, capture_screen=lambda: shot, highlight=lambda *args: marks.append(args),
                        context=context, task=task, trace=SimpleNamespace(emit=lambda *_, **__: None, tool=lambda *_: None)))
                if unchanged:
                    self.assertEqual(marks, [(target, "Settings")])
                    self.assertEqual(result, "Click Settings.")
                    self.assertEqual(task.guidance_update["status"], "waiting")
                else:
                    self.assertFalse(marks)
                    self.assertIsNone(task.guidance_update)
