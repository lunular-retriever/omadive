import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from dive.settings import load_settings, save_settings

spec = importlib.util.spec_from_file_location('dive_install', Path(__file__).resolve().parents[1] / 'packaging/install.py')
installer = importlib.util.module_from_spec(spec)
spec.loader.exec_module(installer)


class SettingsTests(unittest.TestCase):
    def test_existing_settings_and_atomic_failure(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'settings.json'
            defaults = {'confirm_consequential': True, 'endpoint_ms': 800}
            original = {'confirm_consequential': False, 'future_key': 'keep'}
            save_settings(path, original)
            self.assertEqual(load_settings(path, defaults), defaults | original)
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)
            with patch('dive.settings.os.replace', side_effect=OSError):
                with self.assertRaises(OSError):
                    save_settings(path, defaults)
            self.assertEqual(json.loads(path.read_text()), original)
            self.assertEqual(list(path.parent.iterdir()), [path])
            save_settings(path, {'confirm_consequential': 'false'})
            with self.assertRaisesRegex(ValueError, 'confirm_consequential'):
                load_settings(path, defaults)

    def test_managed_block_validation(self):
        block = installer.START + '\nmanaged\n' + installer.END
        text = 'before\n' + block + '\nafter\n'
        self.assertEqual(installer.remove_block(text), 'before\nafter\n')
        for malformed in (installer.END, installer.START, installer.END + installer.START, block + block):
            with self.assertRaises(RuntimeError):
                installer.remove_block(malformed)
