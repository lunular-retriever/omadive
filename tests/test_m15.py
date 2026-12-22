"""Regressions for actual M15 failures."""
import io
import unittest
from unittest.mock import patch
from types import SimpleNamespace
from PIL import Image
from dive import desktop
from dive.authorization import confirmation_reason
from dive.grounding import parse_point, accessibility_target, inspect_accessibility


class M15Tests(unittest.TestCase):
    def test_native_window_crop_transforms(self):
        monitor = {"id": 0, "name": "DP-1", "activeWorkspace": {"id": 4}, "specialWorkspace": {"id": 0},
                   "x": 0, "y": 0, "width": 4000, "height": 1600, "transform": 0, "scale": 2}
        left = {"address": "0x1", "class": "calc", "workspace": {"id": 4}, "monitor": 0, "at": [0, 0], "size": [1000, 800]}
        right = {"address": "0x2", "class": "folio", "workspace": {"id": 4}, "monitor": 0, "at": [1000, 0], "size": [1000, 800]}
        ppm = io.BytesIO()
        Image.new("RGB", (2000, 1600)).save(ppm, format="PPM")
        with patch("dive.desktop.resolve_window", return_value="0x2"), patch("dive.desktop.windows", return_value=[left, right]), patch("dive.desktop.hypr", side_effect=lambda q: [monitor] if q == "monitors" else left), patch("dive.desktop.run", return_value=ppm.getvalue()) as run:
            shot = desktop.capture_window("0x2")
            run.assert_called_once_with("grim", "-t", "ppm", "-s", "2", "-g", "1000,0 1000x800", "-")
            self.assertEqual(shot.image.size, (2000, 1600))
            crop = desktop.region_capture(shot, 200, 200, 600, 600)
            self.assertEqual((parse_point(crop, {"x": 500, "y": 500}).x, parse_point(crop, {"x": 500, "y": 500}).y), (1400, 320))
            right["workspace"] = {"id": 5}
            with self.assertRaisesRegex(ValueError, "invisible"):
                desktop.capture_window("0x2")
            right["workspace"] = {"id": 4}
            left["size"] = [1100, 800]
            partial = desktop.capture_window("0x2")
            self.assertTrue(partial.window["overlap_masked"])
            self.assertEqual(partial.image.getpixel((10, 10)), (66, 66, 66))
            left["size"] = [2000, 800]
            with self.assertRaisesRegex(ValueError, "occluded"):
                desktop.capture_window("0x2")

    def test_contextual_keyboard(self):
        self.assertIsNone(confirmation_reason("shortcut", {"keys": "Return"}, {"class": "omacalc"}))
        nav = {"effect": "ordinary_dialog", "nearby": "Search the web"}
        self.assertIsNone(confirmation_reason("shortcut", {"keys": "Return"}, {"class": "firefox"}, evidence=nav))
        self.assertIsNotNone(confirmation_reason("shortcut", {"keys": "Return"}, {"class": "firefox"}, evidence={"effect": "ordinary_dialog", "nearby": "Confirm payment"}))
        self.assertIsNotNone(confirmation_reason("shortcut", {"keys": "Return"}, {"class": "foot"}, evidence=nav))
        self.assertIsNotNone(confirmation_reason("shortcut", {"keys": "Return"}, {"class": "firefox", "sensitive_input": True}, evidence=nav))

    def test_verified_navigation_does_not_bypass_consequential_confirmation(self):
        window = {"class": "firefox", "title": "Browser"}
        evidence = {"matches": True, "label": "Continue", "effect": "navigation", "nearby": "Continue to next page"}
        self.assertIsNone(confirmation_reason("click_target", {"target": "Continue"}, window, request="Navigate to next page", evidence=evidence))
        self.assertIsNotNone(confirmation_reason("click_target", {"target": "Continue"}, window, request="Navigate to next page",
                                                evidence=dict(evidence, nearby="Continue to Confirm payment")))
        self.assertIsNotNone(confirmation_reason("click_target", {"target": "Allow"}, window, request="Navigate to next page", evidence=evidence))
        self.assertIsNotNone(confirmation_reason("click_target", {"target": "Continue"}, window, request="Navigate to next page",
                                                evidence=dict(evidence, matches=False)))

    def test_app_alias_resolution(self):
        entries = {"tidal-hifi.desktop": {"name": "TIDAL Hi-Fi", "generic": "Music", "class": "tidal-hifi", "executable": "tidal-hifi"},
                   "folio.desktop": {"name": "Files", "generic": "File Manager", "class": "folio", "executable": "folio"}}
        with patch("dive.desktop.application_entries", return_value=entries):
            self.assertEqual(desktop.resolve_application("Tidal")[0], "tidal-hifi.desktop")
            self.assertEqual(desktop.resolve_application("file manager")[0], "folio.desktop")
            self.assertEqual(desktop.resolve_application("Folio")[0], "folio.desktop")

    def test_dense_qml_menu_is_actionable(self):
        window = {"address": "0x1", "class": "app", "title": "Preferences", "pid": 42, "at": [0, 0], "size": [1000, 800]}
        controls = [SimpleNamespace(role="slider", name=f"Level {i}", visible=True, enabled=True,
                     focused=False, checked=None, selected=None, expanded=None, box=(0, 100, 30, 30),
                     center=(15, 115)) for i in range(256)]
        controls.append(SimpleNamespace(role="other", name="More Actions", visible=True, enabled=True,
                        focused=False, checked=False, selected=None, expanded=None,
                        box=(945, 5, 30, 30), center=(960, 20)))
        shot = desktop.Capture(Image.new("RGB", (1000, 800)), (0, 0), (1000, 800), window)
        with patch("localdive.a11y.atspi.AtspiSource.snapshot", return_value=SimpleNamespace(elements=controls, note="")) as snapshot:
            target = accessibility_target(shot, "hamburger menu button")
            self.assertEqual((target.x, target.y, target.label), (960, 20, "More Actions"))
            self.assertEqual(snapshot.call_args.kwargs["max_elements"], 400)
            self.assertEqual(inspect_accessibility(window)["elements"][0]["name"], "More Actions")
            self.assertIsNone(accessibility_target(shot, "Settings in the hamburger menu"))
            controls.append(SimpleNamespace(role="menu item", name="Settings", visible=True, enabled=True,
                            checked=None, expanded=None, box=(860, 110, 125, 30), center=(922, 125)))
            target = accessibility_target(shot, "Settings in the hamburger menu", alternatives=("Settings",))
            self.assertEqual((target.x, target.y, target.label), (922, 125, "Settings"))
