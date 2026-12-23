"""Focused regressions for contextual routing, state and exact visual labels."""

import unittest
from threading import Event
from unittest.mock import patch
from PIL import Image

from dive.context import DesktopContext
from dive.desktop import Capture, active_capture
from dive.grounding import locate, Target
from dive.planner import initial_tool, informational
from dive.task import TaskState, budget_for, SIMPLE, ORDINARY


class ContextTests(unittest.TestCase):
    def test_cancelled_preparation_cannot_publish_metadata(self):
        manager = DesktopContext()
        manager._event_connected = True
        cancelled = Event()
        with patch("dive.desktop.windows", return_value=[]), patch("dive.desktop.hypr", side_effect=[{}, []]):
            cancelled.set()
            manager.snapshot(cancelled=cancelled)
            self.assertIsNone(manager._snapshot)
        with patch("dive.desktop.windows", return_value=[]), patch("dive.desktop.hypr", side_effect=[{}, []]):
            result = manager.snapshot()
            self.assertIs(manager.snapshot(), result)
            manager.discard_metadata()
            self.assertIsNone(manager._snapshot)

    def test_activation_preserves_previous_application(self):
        manager = DesktopContext()
        with patch("dive.desktop.hypr", return_value={"address": "0x1", "class": "papers"}):
            self.assertEqual(manager.remember(), "0x1")
        with patch("dive.desktop.hypr", return_value={"address": "0x2", "class": "omarchy-dive"}):
            self.assertEqual(manager.remember(), "0x1")

    def test_simple_routing_does_not_force_multistep_launch(self):
        self.assertEqual(initial_tool("switch to workspace 3.", True), "workspace")
        self.assertEqual(budget_for("switch to workspace 3.", "workspace"), SIMPLE)
        self.assertEqual(initial_tool("disable force breeze theme.", True), "click_target")
        self.assertIsNone(initial_tool("disable force breeze theme and open firefox.", True))
        self.assertEqual(initial_tool("open about:preferences in firefox", True), "open_location")
        request = "open calculator and move it to workspace 4"
        self.assertIsNone(initial_tool(request, True))
        self.assertEqual(budget_for(request, None), ORDINARY)
        self.assertTrue(informational("What am I looking at?"))
        self.assertFalse(informational("What is my latest PDF? Open it."))

    def test_active_crop_and_role_suffix(self):
        shot = Capture(Image.new("RGB", (1000, 800)), (0, 0), (2000, 1600),
                       {"at": [200, 400], "size": [800, 600]})
        crop = active_capture(shot)
        self.assertEqual(crop.origin, (200, 400))
        self.assertEqual(crop.logical_size, (800, 600))
        self.assertEqual(crop.image.size, (400, 300))
        target = Target(400, 500, "AT-SPI", "Settings")
        with patch("dive.grounding.accessibility_target",
                   side_effect=lambda _, label, alternatives=(): target if "Settings" in (label, *alternatives) else None):
            self.assertEqual(locate(shot, "Settings button in the current window"), target)

    def test_interrupted_task_continuity(self):
        task = TaskState()
        task.begin("Open PDF on workspace 4", True)
        task.record("workspace", {"number": "4"}, {"workspace": 4})
        task.status = "cancelled"
        previous = task.begin("Actually, use workspace 5", True)
        self.assertEqual(previous["status"], "cancelled")
        self.assertEqual(task.root_objective, "Open PDF on workspace 4")
        self.assertEqual(len(task.results), 1)
        task.begin("What time is it?", False)
        self.assertEqual(task.results, [])


if __name__ == "__main__":
    unittest.main()
