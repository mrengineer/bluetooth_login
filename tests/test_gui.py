import unittest
from bluetooth_login_gui import make_command

class GuiTests(unittest.TestCase):
    def test_beacon_diagnostic_never_locks(self):
        cmd = make_command('BLE маяк (тест)', '12345678-1234-4234-8234-123456789abc', 20, False, '')
        self.assertIn('--uuid', cmd)
        self.assertNotIn('--lock', cmd)
        with self.assertRaises(ValueError):
            make_command('BLE маяк (тест)', '12345678-1234-4234-8234-123456789abc', 20, True, '')

    def test_connected_default_is_dry_run(self):
        cmd = make_command('Спаренное устройство', 'AA:BB:CC:DD:EE:FF', 20, False, '')
        self.assertNotIn('--lock', cmd)
        with self.assertRaises(ValueError):
            make_command('Спаренное устройство', 'invalid', 20, False, '')

if __name__ == '__main__':
    unittest.main()


class AutostartTests(unittest.TestCase):
    def test_owned_autostart_only(self):
        import tempfile
        from pathlib import Path
        from bluetooth_login_gui import set_autostart, autostart_enabled, autostart_path
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            launcher = root / 'launcher'
            launcher.write_text('#!/bin/sh\nexit 0\n')
            launcher.chmod(0o700)
            self.assertFalse(autostart_enabled(root))
            set_autostart(True, root, launcher)
            self.assertTrue(autostart_enabled(root))
            content = autostart_path(root).read_text()
            self.assertNotIn('--lock', content)
            set_autostart(False, root, launcher)
            self.assertFalse(autostart_enabled(root))
            autostart_path(root).write_text('unrelated')
            with self.assertRaises(ValueError): set_autostart(True, root, launcher)
            self.assertEqual(autostart_path(root).read_text(), 'unrelated')


class PairedDeviceTests(unittest.TestCase):
    def test_names_and_unique_addresses(self):
        from bluetooth_login_gui import parse_paired_devices
        self.assertEqual(parse_paired_devices(
            'Device 00:11:22:33:44:55 Мои часы\n'
            'Device 00:11:22:33:44:56 Мои часы\n'
            'Device invalid Phone\n'
            'Device 00:11:22:33:44:55 Мои часы\n'),
            [('00:11:22:33:44:55', 'Мои часы'), ('00:11:22:33:44:56', 'Мои часы')])
