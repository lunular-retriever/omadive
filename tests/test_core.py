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
    def test_guidance_denial(self):
        self.assertIn("error", execute("click", {}, False, lambda *_: True, Event()))

    def test_cancel_during_confirmation(self):
        cancelled = Event()

        def confirm(*_):
            cancelled.set()
            return True

        self.assertIn("error", execute("click", {}, True, confirm, cancelled))

    def test_denial(self):
        self.assertIn("error", execute("click", {}, True, lambda *_: False, Event()))


class ConfigurationTests(unittest.TestCase):
    def test_explicit_credential_override(self):
        from dive.reasoning import credential
        with patch.dict('os.environ',{'OMARCHY_DIVE_API_KEY':'test-only'}):
            self.assertEqual(credential(),'test-only')

    def test_managed_bindings_block(self):
        import importlib.util
        from pathlib import Path
        path=Path(__file__).resolve().parents[1]/'packaging/install.py'
        spec=importlib.util.spec_from_file_location('dive_installer',path)
        module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
        original='-- user binding\n'
        text=original+'\n'+module.START+'\ncontent\n'+module.END+'\n'
        self.assertEqual(module.remove_block(text),original)
        with self.assertRaises(RuntimeError):module.remove_block(module.START+'\n')


if __name__ == "__main__":
    unittest.main()
