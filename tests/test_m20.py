import unittest
from unittest.mock import patch

from dive.highlight import Highlight


class PresentationTests(unittest.TestCase):
    def test_scaled_negative_offset_and_bounded_annotations(self):
        overlay = Highlight()
        monitor = {"name": "left", "x": -800, "y": -100, "width": 1200,
                   "height": 1600, "transform": 1, "scale": 2}
        with patch("dive.desktop.hypr", return_value=[monitor]), patch.object(overlay, "publish") as publish:
            overlay.show(-20, 480, annotations=[
                {"kind": "rectangle", "x": -30, "y": 470, "w": 90, "h": 90},
                {"kind": "ring", "x": 10, "y": 480},
                {"kind": "invalid", "x": -20, "y": 480},
            ])
            state = publish.call_args.args[0]
            self.assertEqual((state["monitor"], state["x"], state["y"]), ("left", 780, 580))
            self.assertEqual(state["annotations"], [
                {"kind": "rectangle", "x": 770, "y": 570, "w": 30, "h": 30, "label": ""}
            ])

    def test_clear_keeps_connection_and_process(self):
        overlay = Highlight()
        with patch.object(overlay, "publish") as publish:
            overlay.connection = object()
            overlay.key = ("active",)
            overlay.clear()
            publish.assert_called_once_with({"annotations": [], "text": ""}, start=False)
            self.assertIsNone(overlay.key)
            self.assertIsNotNone(overlay.connection)


if __name__ == "__main__":
    unittest.main()
