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


class DirectionTest(unittest.TestCase):
    def test_direction_and_missing_samples(self):
        from beacon_probe import direction
        self.assertEqual(direction([(0, -65), (1, -67), (2, -78), (3, -80)]), 'departing')
        self.assertEqual(direction([(0, -80), (1, -78), (2, -67), (3, -65)]), 'approaching')
        self.assertEqual(direction([(0, -65), (1, -80), (2, -66), (3, -66)]), 'stable')
        self.assertEqual(direction([(0, -65), (1, -66), (6, -81), (7, -82)]), 'insufficient')
        self.assertEqual(direction([(0, -65), (0.1, -66), (0.2, -81), (0.3, -82)]), 'insufficient')
