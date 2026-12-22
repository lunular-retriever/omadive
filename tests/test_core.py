import unittest
from threading import Event
from unittest.mock import patch
from PIL import Image
from dive.desktop import Capture
from dive.planner import execute
from dive.grounding import Target, target_unchanged, parse_point


class GeometryTests(unittest.TestCase):
    def test_target_freshness_and_invalid_grounding(self):
        shot = Capture(Image.new("RGB", (100, 100), "white"), (0, 0), (100, 100))
        target = Target(50, 50, "test")
        self.assertTrue(target_unchanged(shot, shot, target))
        changed = Capture(Image.new("RGB", (100, 100), "black"), (0, 0), (100, 100))
        self.assertFalse(target_unchanged(shot, changed, target))
        self.assertIsNone(parse_point(shot, {"x": 1001, "y": 20}))
        self.assertIsNone(parse_point(shot, {"not_found": True}))

    def test_scaled_offset(self):
        shot = Capture(Image.new("RGB", (1280, 720)), (-100, 150), (2560, 1440))
        self.assertEqual(shot.to_desktop(640, 360), (1180, 870))
        with self.assertRaises(ValueError):
            shot.to_desktop(1280, 720)


class AuthorizationTests(unittest.TestCase):
    def test_explicit_action_cannot_finish_without_action_tool(self):
        from dive.planner import respond
        from types import SimpleNamespace

        class Brain:
            def __init__(self):
                self.selected = None

            def stream_plan(self, messages, schemas, cancelled, on_text, selected=None):
                self.selected = selected
                return SimpleNamespace(content="Done.", tool_calls=[])

        brain = Brain()
        result = "".join(
            respond(
                brain,
                [{"role": "system", "content": ""}, {"role": "user", "content": "Could you open Firefox?"}],
                True,
                lambda *_: self.fail("unexpected confirmation"),
                Event(),
            )
        )
        self.assertEqual(brain.selected, "launch")
        self.assertIn("I didn't perform that action", result)

    def test_guidance_mode_explains_that_explicit_actions_are_read_only(self):
        from dive.planner import respond
        from types import SimpleNamespace

        class Brain:
            def stream_plan(self, *args):
                raise AssertionError("Guidance should explain this without model planning")

        result = "".join(
            respond(
                Brain(),
                [{"role": "system", "content": ""}, {"role": "user", "content": "Open Firefox."}],
                False,
                lambda *_: False,
                Event(),
            )
        )
        self.assertIn("Guidance mode is read-only", result)

    def test_tool_error_cannot_be_followed_by_success_claim(self):
        from dive.planner import ACTION_TOOLS, respond
        from types import SimpleNamespace

        class Brain:
            def __init__(self):
                self.calls = 0

            def stream_plan(self, *args):
                self.calls += 1
                if self.calls == 1:
                    return SimpleNamespace(
                        content="",
                        tool_calls=[{
                            "id": "1",
                            "type": "function",
                            "function": {"name": "workspace", "arguments": '{"number":"0"}'},
                        }],
                    )
                return SimpleNamespace(content="Done.", tool_calls=[])

        def fail(**_):
            raise ValueError("Invalid workspace")

        with patch.dict(ACTION_TOOLS, {"workspace": (fail, ACTION_TOOLS["workspace"][1])}):
            result = "".join(
                respond(
                    Brain(),
                    [{"role": "system", "content": ""}, {"role": "user", "content": "Switch to workspace 0."}],
                    True,
                    lambda *_: self.fail("unexpected confirmation"),
                    Event(),
                )
            )
        self.assertIn("I couldn't complete the requested action", result)
        self.assertIn("Invalid workspace", result)

    def test_explicit_launch_and_typing_requests_select_native_tools(self):
        from dive.planner import respond
        from types import SimpleNamespace

        class Brain:
            def __init__(self):
                self.selected = None

            def stream_plan(self, messages, schemas, cancelled, on_text, selected=None):
                self.selected = selected
                return SimpleNamespace(content="", tool_calls=[])

        for request, expected in (
            ("Open Firefox", "launch"),
            ("Type hello into the focused field", "write_text"),
        ):
            brain = Brain()
            list(
                respond(
                    brain,
                    [{"role": "system", "content": ""}, {"role": "user", "content": request}],
                    True,
                    lambda *_: self.fail("unexpected confirmation"),
                    Event(),
                )
            )
            self.assertEqual(brain.selected, expected)

    def test_explicit_launch_uses_requested_name(self):
        from dive.planner import ACTION_TOOLS, respond
        from types import SimpleNamespace
        from threading import Event

        reply = SimpleNamespace(content="", tool_calls=[{"id": "1", "function": {"name": "launch", "arguments": '{"desktop_id":"invented.desktop"}'}}])
        brain = SimpleNamespace(stream_plan=lambda *_: reply)
        with patch.dict(ACTION_TOOLS, {"launch": (lambda desktop_id: {"launched": desktop_id, "verified": True}, ACTION_TOOLS["launch"][1])}):
            result = "".join(respond(brain, [{"role": "system", "content": ""}, {"role": "user", "content": "Please open Calculator."}], True, lambda *_: False, Event()))
        self.assertEqual(result, "Opened Calculator.")

    def test_guidance_denial(self):
        self.assertIn(
            "error",
            execute("workspace", {"number": "3"}, False, lambda *_: True, Event()),
        )

    def test_ordinary_native_action_without_confirmation(self):
        from dive.planner import ACTION_TOOLS

        with patch.dict(
            ACTION_TOOLS,
            {"workspace": (lambda number: {"workspace": int(number)}, None)},
        ):
            self.assertEqual(
                execute(
                    "workspace",
                    {"number": "3"},
                    True,
                    lambda *_: self.fail("unexpected confirmation"),
                    Event(),
                ),
                {"workspace": 3},
            )

    def test_consequential_policy(self):
        from dive.authorization import requires_confirmation

        safe = Target(10, 10, "AT-SPI")
        self.assertFalse(
            requires_confirmation(
                "click_target", {"target": "Settings"}, {"class": "fixture"}, safe
            )
        )
        self.assertTrue(
            requires_confirmation(
                "click_target", {"target": "Delete item"}, {"class": "fixture"}, safe
            )
        )
        self.assertTrue(
            requires_confirmation(
                "click_target", {"target": "OK"}, {"class": "fixture"}, safe
            )
        )
        self.assertFalse(
            requires_confirmation(
                "click_target",
                {"target": "Settings"},
                {"class": "fixture"},
                Target(10, 10, "Deixis"),
            )
        )
        self.assertTrue(
            requires_confirmation(
                "write_text", {"text": "ordinary"}, {"sensitive_input": True}
            )
        )

    def test_cancel_prevents_queued_actions(self):
        from dive.planner import ACTION_TOOLS, respond
        from types import SimpleNamespace

        event = Event()
        calls = []

        def action(number):
            calls.append(number)
            event.set()
            return {"workspace": number}

        class Brain:
            def stream_plan(self, *_):
                return SimpleNamespace(
                    content="",
                    tool_calls=[
                        {
                            "id": str(n),
                            "type": "function",
                            "function": {
                                "name": "workspace",
                                "arguments": f'{{"number":"{n}"}}',
                            },
                        }
                        for n in (3, 4)
                    ],
                )

        with patch.dict(
            ACTION_TOOLS, {"workspace": (action, ACTION_TOOLS["workspace"][1])}
        ):
            list(
                respond(
                    Brain(),
                    [
                        {"role": "system", "content": ""},
                        {"role": "user", "content": "Switch workspace"},
                    ],
                    True,
                    lambda *_: self.fail("unexpected confirmation"),
                    event,
                )
            )
        self.assertEqual(calls, ["3"])


class ConfigurationTests(unittest.TestCase):
    def test_explicit_credential_override(self):
        from dive.reasoning import credential

        with patch.dict("os.environ", {"OMARCHY_DIVE_API_KEY": "test-only"}):
            self.assertEqual(credential(), "test-only")

    def test_managed_bindings_block(self):
        import importlib.util
        from pathlib import Path

        path = Path(__file__).resolve().parents[1] / "packaging/install.py"
        spec = importlib.util.spec_from_file_location("dive_installer", path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        original = "-- user binding\n"
        text = original + "\n" + module.START + "\ncontent\n" + module.END + "\n"
        self.assertEqual(module.remove_block(text), original)
        with self.assertRaises(RuntimeError):
            module.remove_block(module.START + "\n")

    def test_ptt_binding_avoids_omarchy_dictation_chord(self):
        from pathlib import Path

        root = Path(__file__).resolve().parents[1]
        binding = (root / "packaging/omarchy-dive.lua").read_text()
        launcher = (root / "omarchy-dive").read_text()
        self.assertIn("SUPER + CTRL + ALT + V", binding)
        self.assertNotIn("SUPER + CTRL + ALT + SPACE", binding)
        self.assertIn("SUPER + CTRL + ALT + V", launcher)


if __name__ == "__main__":
    unittest.main()
