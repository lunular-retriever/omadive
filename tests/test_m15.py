"""Regressions for actual M15 failures."""
import unittest
from unittest.mock import patch
from PIL import Image
from dive import desktop
from dive.authorization import confirmation_reason
from dive.grounding import parse_point


class M15Tests(unittest.TestCase):
    def test_native_window_crop_transforms(self):
        monitor = {"id": 0, "name": "DP-1", "activeWorkspace": {"id": 4}, "specialWorkspace": {"id": 0}}
        left = {"address": "0x1", "class": "calc", "workspace": {"id": 4}, "monitor": 0, "at": [0, 0], "size": [1000, 800]}
        right = {"address": "0x2", "class": "folio", "workspace": {"id": 4}, "monitor": 0, "at": [1000, 0], "size": [1000, 800]}
        full = desktop.Capture(Image.new("RGB", (4000, 1600)), (0, 0), (2000, 800))
        with patch("dive.desktop.resolve_window", return_value="0x2"), patch("dive.desktop.windows", return_value=[left, right]), patch("dive.desktop.hypr", side_effect=lambda q: [monitor] if q == "monitors" else left), patch("dive.desktop.capture", return_value=full):
            shot = desktop.capture_window("0x2")
            self.assertEqual(shot.image.size, (2000, 1600))
            crop = desktop.region_capture(shot, 200, 200, 600, 600)
            self.assertEqual((parse_point(crop, {"x": 500, "y": 500}).x, parse_point(crop, {"x": 500, "y": 500}).y), (1400, 320))
            right["workspace"] = {"id": 5}
            with self.assertRaisesRegex(ValueError, "invisible"):
                desktop.capture_window("0x2")
            right["workspace"] = {"id": 4}
            left["size"] = [1100, 800]
            with self.assertRaisesRegex(ValueError, "occluded"):
                desktop.capture_window("0x2")

    def test_contextual_keyboard(self):
        self.assertIsNone(confirmation_reason("shortcut", {"keys": "Return"}, {"class": "omacalc"}))
        nav = {"effect": "ordinary_dialog", "nearby": "Search the web"}
        self.assertIsNone(confirmation_reason("shortcut", {"keys": "Return"}, {"class": "firefox"}, evidence=nav))
        self.assertIsNotNone(confirmation_reason("shortcut", {"keys": "Return"}, {"class": "firefox"}, evidence={"effect": "ordinary_dialog", "nearby": "Confirm payment"}))
        self.assertIsNotNone(confirmation_reason("shortcut", {"keys": "Return"}, {"class": "foot"}, evidence=nav))
        self.assertIsNotNone(confirmation_reason("shortcut", {"keys": "Return"}, {"class": "firefox", "sensitive_input": True}, evidence=nav))

    def test_app_alias_resolution(self):
        entries = {"tidal-hifi.desktop": {"name": "TIDAL Hi-Fi", "generic": "Music", "class": "tidal-hifi", "executable": "tidal-hifi"},
                   "folio.desktop": {"name": "Files", "generic": "File Manager", "class": "folio", "executable": "folio"}}
        with patch("dive.desktop.application_entries", return_value=entries):
            self.assertEqual(desktop.resolve_application("Tidal")[0], "tidal-hifi.desktop")
            self.assertEqual(desktop.resolve_application("file manager")[0], "folio.desktop")
            self.assertEqual(desktop.resolve_application("Folio")[0], "folio.desktop")
