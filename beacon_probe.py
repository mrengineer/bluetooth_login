#!/usr/bin/env python3
"""Short diagnostic probe for one owner-configured BLE service UUID. Never locks/unlocks."""
import argparse
from dataclasses import dataclass, field
import json
import uuid
import time
import signal
from statistics import median


@dataclass
class FreshBeacon:
    target: str
    matching_paths: set = field(default_factory=set)
    readings: list = field(default_factory=list)

    def identify(self, path, properties):
        if 'UUIDs' in properties:
            uuids = {str(u).lower() for u in properties['UUIDs']}
            if self.target in uuids:
                self.matching_paths.add(str(path))
            else:
                self.matching_paths.discard(str(path))

    def observe(self, path, properties):
        self.identify(path, properties)
        if str(path) in self.matching_paths and 'RSSI' in properties:
            self.readings.append(int(properties['RSSI']))


def direction(samples):
    """Diagnostic only: fresh timestamped samples, not an authentication decision."""
    if len(samples) < 4 or samples[-1][0] - samples[0][0] < 2.0:
        return 'insufficient'
    if any(b[0] - a[0] > 3.0 for a, b in zip(samples, samples[1:])):
        return 'insufficient'
    change = median(v for _, v in samples[-2:]) - median(v for _, v in samples[:2])
    if change >= 8:
        return 'approaching'
    if change <= -8:
        return 'departing'
    return 'stable'


def probe(target, seconds, live=False, continuous=False):
    import dbus
    from dbus.mainloop.glib import DBusGMainLoop
    from gi.repository import GLib
    DBusGMainLoop(set_as_default=True)
    bus = dbus.SystemBus()
    manager = dbus.Interface(bus.get_object('org.bluez', '/'), 'org.freedesktop.DBus.ObjectManager')
    objects = manager.GetManagedObjects()
    adapters = [p for p, v in objects.items() if v.get('org.bluez.Adapter1', {}).get('Powered')]
    if len(adapters) != 1:
        raise RuntimeError('Expected one powered Bluetooth adapter')
    adapter = dbus.Interface(bus.get_object('org.bluez', adapters[0]), 'org.bluez.Adapter1')
    state = FreshBeacon(target)
    for path, interfaces in objects.items():
        state.identify(path, interfaces.get('org.bluez.Device1', {}))  # cached identity only; no cached RSSI
    loop = GLib.MainLoop()
    samples = []
    total = 0
    def report(previous):
        nonlocal total
        if len(state.readings) > previous:
            total += 1
            now = time.monotonic()
            samples.append((now, state.readings[-1]))
            samples[:] = [v for v in samples if now - v[0] <= 8]
            if len(state.readings) > 256:
                del state.readings[:-256]
            if live or continuous:
                print(json.dumps({'state': 'observed', 'fresh_reports': total,
                    'last_rssi_dbm': samples[-1][1], 'direction': direction(samples)}), flush=True)

    def heartbeat():
        if not samples or time.monotonic() - samples[-1][0] > 5:
            print(json.dumps({'state': 'not_observed', 'fresh_reports': total,
                'last_rssi_dbm': None, 'direction': 'insufficient'}), flush=True)
        return True

    def added(path, interfaces):
        if 'org.bluez.Device1' in interfaces:
            previous = len(state.readings)
            state.observe(path, interfaces['org.bluez.Device1'])
            report(previous)

    def changed(interface, properties, invalidated, path=None):
        if interface == 'org.bluez.Device1':
            previous = len(state.readings)
            state.observe(path, properties)
            report(previous)

    receivers = [
        bus.add_signal_receiver(added, signal_name='InterfacesAdded', dbus_interface='org.freedesktop.DBus.ObjectManager', bus_name='org.bluez'),
        bus.add_signal_receiver(changed, signal_name='PropertiesChanged', dbus_interface='org.freedesktop.DBus.Properties', bus_name='org.bluez', path_keyword='path'),
    ]
    started = False
    try:
        adapter.SetDiscoveryFilter(dbus.Dictionary({'UUIDs': dbus.Array([target], signature='s'), 'Transport': dbus.String('le'), 'DuplicateData': dbus.Boolean(True)}, signature='sv'))
        adapter.StartDiscovery()
        started = True
        if continuous:
            GLib.timeout_add(1000, heartbeat)
            for sig in (signal.SIGTERM, signal.SIGINT):
                GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, sig, lambda: (loop.quit(), False)[1])
        else:
            GLib.timeout_add(round(seconds * 1000), lambda: (loop.quit(), False)[1])
        loop.run()
    finally:
        try:
            if started:
                adapter.StopDiscovery()
        finally:
            adapter.SetDiscoveryFilter(dbus.Dictionary({}, signature='sv'))
            for receiver in receivers:
                receiver.remove()
    return {'state': 'observed' if state.readings else 'not_observed', 'fresh_reports': len(state.readings),
            'last_rssi_dbm': state.readings[-1] if state.readings else None,
            'direction': direction([v for v in samples if time.monotonic() - v[0] <= 8])}


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--uuid', required=True, help='Your own test advertiser service UUID (128-bit)')
    p.add_argument('--seconds', type=float, default=6.0)
    p.add_argument('--continuous', action='store_true', help='Monitor until explicitly stopped')
    p.add_argument('--live', action='store_true', help='Show diagnostic fresh events')
    a = p.parse_args(argv)
    try:
        target = str(uuid.UUID(a.uuid))
    except ValueError:
        p.error('Invalid UUID')
    if not 2 <= a.seconds <= 30:
        p.error('--seconds must be 2–30')
    try:
        result = probe(target, a.seconds, a.live, a.continuous)
        if not a.continuous: print(json.dumps(result), flush=True)
    except Exception as e:
        print(json.dumps({'state': 'error', 'reason': str(e)}), flush=True)
        return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
