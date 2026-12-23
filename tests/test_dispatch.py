"""Exercise real planning and native dispatch with controlled compositor changes."""
from threading import Event
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from PIL import Image

from dive import desktop
from dive.planner import execute, respond
from dive.task import TaskState


class DispatchTests(unittest.TestCase):
    def setUp(self):
        self.editor = dict(address="0x1", pid=1, title="Modified document", mapped=True,
                           at=[0, 0], size=[100, 100], **{"class": "Editor"})
        self.other = dict(self.editor, address="0x2", pid=2)
        self.active = self.editor
        self.clients = [self.editor]
        self.commands = []
        self.token = Event()
        self.enterContext(patch.object(desktop, "hypr", self.hypr))
        self.enterContext(patch.object(desktop, "run", self.run_command))

    def hypr(self, query):
        return {"activewindow": self.active, "clients": self.clients}[query]

    def run_command(self, *args, **kwargs):
        self.commands.append(args)
        return b""

    def test_focus_changes_during_planner_capture(self):
        def capture():
            self.active = self.other
            return desktop.Capture(Image.new("RGB", (100, 100)), (0, 0), (100, 100), self.active)

        call = {"id": "1", "function": {"name": "scroll", "arguments": '{"direction":"down","amount":1}'}}
        replies = iter([[call], []])
        brain = SimpleNamespace(stream_plan=lambda *_: SimpleNamespace(content="Done", tool_calls=next(replies, [])))
        context = SimpleNamespace(previous="0x1", snapshot=lambda refresh=False: {"active_window": self.active})
        messages = [{"role": "system", "content": ""}, {"role": "user", "content": "Scroll down"}]
        task = TaskState()
        list(respond(brain, messages, True, capture_screen=capture, context=context, task=task))
        self.assertIs(self.active, self.other)
        self.assertEqual(self.commands, [])
        self.assertEqual(task.status, "blocked")

    def test_close_approval_cannot_follow_replacement_editor(self):
        def approve(*_):
            self.clients = [self.other]
            return True

        result = execute("close_window", {"address": "Editor"}, True, approve, self.token)
        self.assertEqual(self.clients, [self.other])
        self.assertEqual(self.commands, [])
        self.assertIn("error", result)

    def test_cancel_during_drag_preparation_stops_before_button_press(self):
        with desktop.cancellable(self.token), patch.object(desktop, "move", side_effect=lambda *_: self.token.set()) as move:
            with self.assertRaisesRegex(RuntimeError, "Cancelled"):
                desktop.drag(10, 10, 50, 50, expected_window=self.editor)
        move.assert_called_once()
        self.assertEqual(self.commands, [])

    def test_pointer_motion_can_change_target_before_button_press(self):
        for change in ({"pid": 99}, {"at": [20, 30]}, {"address": "0x2"}, {}):
            def move(*_):
                self.active = dict(self.editor, **change)

            with self.subTest(change=change), patch.object(desktop, "move", move):
                self.commands.clear()
                if change:
                    with self.assertRaises(RuntimeError):
                        desktop.click(50, 50, expected_window=self.editor)
                    self.assertEqual(self.commands, [])
                else:
                    desktop.click(50, 50, expected_window=self.editor)
                    self.assertEqual(self.commands[0][-2:], ("click", "left"))
