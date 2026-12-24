import subprocess
import unittest
from unittest.mock import patch

from bluetooth_login import LockState, Presence, get_presence, lock_local_session, parse_device_info, main


ADDR = 'AA:BB:CC:DD:EE:FF'


def info(connected='yes', paired='yes', trusted='yes'):
    return f'Device {ADDR} (public)\n\tPaired: {paired}\n\tTrusted: {trusted}\n\tConnected: {connected}\n'


class PresenceTests(unittest.TestCase):
    def test_known_pair(self):
        self.assertIs(parse_device_info(ADDR, info()), Presence.PRESENT)
        self.assertIs(parse_device_info(ADDR, info('no')), Presence.ABSENT)

    def test_untrusted_or_missing_is_unknown(self):
        self.assertIs(parse_device_info(ADDR, info(trusted='no')), Presence.UNKNOWN)
        self.assertIs(parse_device_info(ADDR, info(paired='no')), Presence.UNKNOWN)
        self.assertIs(parse_device_info(ADDR, 'Device not available'), Presence.UNKNOWN)
        self.assertIs(parse_device_info(ADDR, info().replace(ADDR, '00:00:00:00:00:00')), Presence.UNKNOWN)

    @patch('bluetooth_login.subprocess.run', side_effect=subprocess.TimeoutExpired('bluetoothctl', 5))
    def test_bluez_timeout(self, _):
        self.assertIs(get_presence(ADDR), Presence.UNKNOWN)


class StateTests(unittest.TestCase):
    def test_startup_absent_does_not_lock(self):
        state = LockState(10)
        self.assertFalse(state.observe(Presence.ABSENT, 0))
        self.assertFalse(state.observe(Presence.UNKNOWN, 100))

    def test_one_lock_per_departure_and_never_unlocks(self):
        state = LockState(10)
        self.assertFalse(state.observe(Presence.PRESENT, 0))
        self.assertFalse(state.observe(Presence.ABSENT, 1))
        self.assertFalse(state.observe(Presence.UNKNOWN, 10.9))
        self.assertTrue(state.observe(Presence.UNKNOWN, 11))
        state.mark_locked()
        self.assertFalse(state.observe(Presence.ABSENT, 12))
        self.assertFalse(state.observe(Presence.PRESENT, 13))
        self.assertFalse(state.observe(Presence.ABSENT, 14))
        self.assertTrue(state.observe(Presence.ABSENT, 24))

    def test_brief_disconnection(self):
        state = LockState(10)
        state.observe(Presence.PRESENT, 0)
        self.assertFalse(state.observe(Presence.ABSENT, 1))
        self.assertFalse(state.observe(Presence.PRESENT, 5))
        self.assertFalse(state.observe(Presence.ABSENT, 6))
        self.assertFalse(state.observe(Presence.ABSENT, 15))
        self.assertTrue(state.observe(Presence.ABSENT, 16))


class LockTests(unittest.TestCase):
    @patch('bluetooth_login.valid_local_session', return_value=False)
    @patch('bluetooth_login.subprocess.run')
    def test_never_lock_foreign_session(self, run, _):
        self.assertFalse(lock_local_session('c99'))
        run.assert_not_called()

    @patch('bluetooth_login.valid_local_session', return_value=True)
    @patch('bluetooth_login.subprocess.run')
    def test_only_lock_command(self, run, _):
        run.return_value.returncode = 0
        self.assertTrue(lock_local_session('c1'))
        self.assertEqual(run.call_args.args[0], ['loginctl', 'lock-session', 'c1'])

    @patch('bluetooth_login.get_presence', return_value=Presence.PRESENT)
    @patch('bluetooth_login.lock_local_session')
    def test_once_never_locks(self, lock, _):
        self.assertEqual(main(['--device', ADDR, '--once']), 0)
        lock.assert_not_called()


if __name__ == '__main__':
    unittest.main()
