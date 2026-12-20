import unittest
from threading import Event
from unittest.mock import patch
from PIL import Image
from dive.desktop import Capture
from dive.planner import execute


class GeometryTests(unittest.TestCase):
    def test_scaled_offset(self):
        shot = Capture(Image.new('RGB',(1280,720)),(-100,150),(2560,1440))
        self.assertEqual(shot.to_desktop(640,360),(1180,870))
        with self.assertRaises(ValueError):
            shot.to_desktop(1280,720)


class AuthorizationTests(unittest.TestCase):
    def test_guidance_denial(self):
        self.assertIn('error',execute('click',{},False,lambda *_:True,Event()))

    def test_cancel_during_confirmation(self):
        cancelled = Event()
        def confirm(*_):
            cancelled.set()
            return True
        self.assertIn('error',execute('click',{},True,confirm,cancelled))

    def test_denial(self):
        self.assertIn('error',execute('click',{},True,lambda *_:False,Event()))


if __name__ == '__main__':
    unittest.main()
