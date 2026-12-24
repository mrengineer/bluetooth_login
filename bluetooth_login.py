#!/usr/bin/env python3
"""Lock your own desktop when a configured, paired Bluetooth device disconnects.

This program deliberately never unlocks a session or changes authentication.
"""
import argparse
from dataclasses import dataclass
from enum import Enum
import os
import re
import subprocess
import time


ADDRESS = re.compile(r'^(?:[0-9A-Fa-f]{2}:){5}[0-9A-Fa-f]{2}$')
SESSION_ID = re.compile(r'^[A-Za-z0-9_-]+$')
ANSI = re.compile(r'\x1b\[[0-?]*[ -/]*[@-~]')


class Presence(Enum):
    PRESENT = 'connected'
    ABSENT = 'disconnected'
    UNKNOWN = 'unknown'


def parse_device_info(address: str, output: str) -> Presence:
    """Only a known paired/trusted device's connection can arm the lock."""
    text = ANSI.sub('', output)
    if not re.search(r'^\s*Device\s+' + re.escape(address) + r'\b', text, re.M | re.I):
        return Presence.UNKNOWN
    properties = dict(re.findall(r'^\s*(Paired|Bonded|Trusted|Connected):\s*(yes|no)\s*$', text, re.M))
    if properties.get('Paired') != 'yes' or properties.get('Trusted') != 'yes':
        return Presence.UNKNOWN
    if properties.get('Bonded') == 'no':
        return Presence.UNKNOWN
    return {'yes': Presence.PRESENT, 'no': Presence.ABSENT}.get(properties.get('Connected'), Presence.UNKNOWN)


def get_presence(address: str) -> Presence:
    if not ADDRESS.fullmatch(address):
        raise ValueError('Expected a Bluetooth hardware address')
    try:
        proc = subprocess.run(['bluetoothctl', 'info', address], capture_output=True,
                              text=True, timeout=5, check=False,
                              env={**os.environ, 'LC_ALL': 'C'})
    except (OSError, subprocess.TimeoutExpired):
        return Presence.UNKNOWN
    if proc.returncode != 0:
        return Presence.UNKNOWN
    return parse_device_info(address, proc.stdout)


@dataclass
class LockState:
    grace_seconds: float
    armed: bool = False
    away_since: float | None = None
    locked_this_departure: bool = False

    def observe(self, presence: Presence, now: float) -> bool:
        """True when one screen-lock request is due. Never request unlock."""
        if presence is Presence.PRESENT:
            self.armed = True
            self.away_since = None
            self.locked_this_departure = False
            return False
        if not self.armed or self.locked_this_departure:
            return False
        if self.away_since is None:
            self.away_since = now
        return now - self.away_since >= self.grace_seconds

    def mark_locked(self) -> None:
        self.locked_this_departure = True


def valid_local_session(session: str) -> bool:
    if not SESSION_ID.fullmatch(session):
        return False
    try:
        proc = subprocess.run(['loginctl', 'show-session', session, '-p', 'User', '-p', 'Remote', '-p', 'Type', '-p', 'Class'],
                              capture_output=True, text=True, timeout=5, check=False)
    except (OSError, subprocess.TimeoutExpired):
        return False
    props = dict(line.split('=', 1) for line in proc.stdout.splitlines() if '=' in line)
    return (proc.returncode == 0 and props.get('User') == str(os.getuid())
            and props.get('Remote') == 'no' and props.get('Type') in {'wayland', 'x11'}
            and props.get('Class') == 'user')


def lock_local_session(session: str) -> bool:
    # Recheck ownership on every request. No sudo and no unlock operation.
    if not valid_local_session(session):
        return False
    try:
        return subprocess.run(['loginctl', 'lock-session', session], timeout=5,
                              check=False, capture_output=True).returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--device', required=True, help='Address of an already paired/trusted device')
    action = parser.add_mutually_exclusive_group()
    action.add_argument('--once', action='store_true', help='Read one connection state; never lock')
    action.add_argument('--lock', action='store_true', help='Enable automatic lock; default is dry-run')
    parser.add_argument('--session', default=os.environ.get('XDG_SESSION_ID', ''), help='Your local graphical login session ID')
    parser.add_argument('--grace', type=float, default=20.0, help='Seconds disconnected before lock (5–300)')
    parser.add_argument('--interval', type=float, default=3.0, help='Poll interval in seconds (1–30)')
    args = parser.parse_args(argv)
    if not ADDRESS.fullmatch(args.device):
        parser.error('--device must be a Bluetooth address in XX:XX:XX:XX:XX:XX format')
    if not (5 <= args.grace <= 300) or not (1 <= args.interval <= 30):
        parser.error('Invalid grace or interval')
    if args.lock and not valid_local_session(args.session):
        parser.error('--lock requires your own local graphical login session; run in a desktop terminal or specify --session')
    if args.once:
        print(get_presence(args.device).value, flush=True)
        return 0
    state = LockState(args.grace)
    previous = None
    print('Lock enabled' if args.lock else 'Dry-run (no screen locking)', flush=True)
    try:
        while True:
            presence = get_presence(args.device)
            if presence is not previous:
                print('Bluetooth state:', presence.value, flush=True)
                previous = presence
            if state.observe(presence, time.monotonic()):
                ok = lock_local_session(args.session) if args.lock else True
                print(('Screen lock requested' if args.lock else 'Would lock screen') if ok else 'Lock request failed; will retry', flush=True)
                if ok:
                    state.mark_locked()
            time.sleep(args.interval)
    except KeyboardInterrupt:
        return 0


if __name__ == '__main__':
    raise SystemExit(main())
