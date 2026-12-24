import unittest
from beacon_probe import FreshBeacon


class BeaconTest(unittest.TestCase):
    def test_only_own_fresh_report(self):
        state = FreshBeacon('test')
        state.identify('/cached', {'UUIDs': ['test'], 'RSSI': -20})
        self.assertEqual(state.readings, [])
        state.observe('/other', {'UUIDs': ['another'], 'RSSI': -30})
        self.assertEqual(state.readings, [])
        state.observe('/cached', {'RSSI': -78})
        self.assertEqual(state.readings, [-78])
        state.observe('/new', {'UUIDs': ['test'], 'RSSI': -67})
        self.assertEqual(state.readings, [-78, -67])
        state.observe('/new', {'UUIDs': ['another'], 'RSSI': -50})
        self.assertEqual(state.readings, [-78, -67])


if __name__ == '__main__':
    unittest.main()
