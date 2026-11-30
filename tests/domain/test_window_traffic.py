import unittest

from src.domain.window_traffic import WindowTrafficTracker


class WindowTrafficTrackerTests(unittest.TestCase):
    def test_window_total_sums_service_and_cache_streams(self):
        tracker = WindowTrafficTracker()

        tracker.add_minute_traffic("device-a", "48", 100)
        tracker.add_minute_traffic("device-a", "48_cache", 25)
        tracker.add_minute_traffic("device-a", "49", 200)
        tracker.add_minute_traffic("device-a", "49_cache", 30)

        self.assertEqual(tracker.get_window_total("device-a"), (300, 55))

    def test_reset_window_traffic_clears_one_device(self):
        tracker = WindowTrafficTracker()
        tracker.add_minute_traffic("device-a", "48", 100)

        tracker.reset_window_traffic("device-a")

        self.assertEqual(tracker.get_window_total("device-a"), (0, 0))


if __name__ == "__main__":
    unittest.main()
