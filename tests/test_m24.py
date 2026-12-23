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

    def test_integration_rerun_and_removal_preserve_user_files(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            bindings = root / 'bindings.lua'
            bindings.write_text('-- personal binding\n')
            units = root / 'units'
            launcher = root / 'bin' / 'omadive'
            application = root / 'applications' / 'omarchy-dive.desktop'
            state = root / 'state'
            personal = root / 'settings.json'
            personal.write_text('{"confirm_consequential": false}')
            with patch.multiple(installer, BINDINGS=bindings, UNIT=units, BIN=launcher,
                                APPLICATION=application, STATE=state), patch.object(installer, 'call'), patch.object(installer.subprocess, 'check_output', return_value=''), patch.object(installer.subprocess, 'run'):
                installer.setup()
                first = bindings.read_text()
                installer.setup()
                self.assertEqual(bindings.read_text(), first)
                self.assertEqual(first.count(installer.START), 1)
                self.assertEqual(first.count(installer.END), 1)
                self.assertTrue(launcher.is_symlink())
                self.assertEqual(launcher.resolve(), installer.ROOT / "omadive")
                self.assertIn("Exec=omadive toggle", application.read_text())
                backups = list(state.glob('integration-*'))
                self.assertEqual(len(backups), 2)
                self.assertTrue(any((backup / 'omarchy-dive.service').is_file() for backup in backups))
                installer.uninstall()
                self.assertEqual(bindings.read_text(), '-- personal binding\n')
                self.assertFalse(launcher.exists())
                self.assertFalse(application.exists())
                self.assertFalse((units / 'omarchy-dive.service').exists())
                self.assertEqual(personal.read_text(), '{"confirm_consequential": false}')

    def test_symlinked_bindings_survive_reload_failure_setup_and_removal(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            target = root / 'dotfiles.lua'
            personal = b'-- personal\r\n-- second line  \r\n'
            target.write_bytes(personal)
            target.chmod(0o640)
            bindings = root / 'bindings.lua'
            bindings.symlink_to(target.name)
            with patch.multiple(installer, BINDINGS=bindings, UNIT=root / 'units', BIN=root / 'bin/omadive',
                                APPLICATION=root / 'app.desktop', STATE=root / 'state'), \
                    patch.object(installer, 'call'), patch.object(installer.subprocess, 'run'), \
                    patch.object(installer.subprocess, 'check_output', side_effect=['invalid config', '', '']):
                with self.assertRaisesRegex(RuntimeError, 'invalid config'):
                    installer.setup()
                self.assertTrue(bindings.is_symlink())
                self.assertEqual(target.read_bytes(), personal)
                installer.setup()
                installed = target.read_bytes()
                self.assertTrue(installed.startswith(personal))
                self.assertNotIn(b'\n', installed.replace(b'\r\n', b''))
                installer.setup()
                self.assertEqual(target.read_bytes(), installed)
                self.assertEqual(target.read_text().count(installer.START), 1)
                installer.uninstall()
                self.assertEqual(bindings.readlink(), Path(target.name))
                self.assertEqual(target.read_bytes(), personal)
                self.assertEqual(target.stat().st_mode & 0o777, 0o640)

    def test_managed_block_validation(self):
        block = installer.START + '\nmanaged\n' + installer.END
        text = 'before\n' + block + '\nafter\n'
        self.assertEqual(installer.remove_block(text), 'before\nafter\n')
        for malformed in (installer.END, installer.START, installer.END + installer.START, block + block):
            with self.assertRaises(RuntimeError):
                installer.remove_block(malformed)
