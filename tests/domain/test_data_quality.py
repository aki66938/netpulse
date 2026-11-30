import unittest
from datetime import datetime, timedelta

from src.domain.data_quality import DataQualityTracker


class DataQualityTrackerTests(unittest.TestCase):
    def test_generate_missing_point_field_marks_missing_minutes(self):
        tracker = DataQualityTracker()
        window_start = datetime(2026, 4, 20, 10, 0, 0)

        tracker.track_collection_result("device-a", window_start + timedelta(minutes=1), True)
        tracker.track_collection_result("device-a", window_start + timedelta(minutes=2), False)
        tracker.track_collection_result("device-a", window_start + timedelta(minutes=3), True)
        tracker.track_collection_result("device-a", window_start + timedelta(minutes=4), False)
        tracker.track_collection_result("device-a", window_start + timedelta(minutes=5), True)

        self.assertEqual(tracker.generate_missing_point_field("device-a", window_start), "24")

    def test_analyze_failure_pattern_detects_consecutive_device_fault(self):
        tracker = DataQualityTracker()

        analysis = tracker.analyze_failure_pattern("345")

        self.assertEqual(analysis["pattern_type"], "consecutive")
        self.assertTrue(analysis["is_likely_device_fault"])
        self.assertEqual(analysis["max_consecutive"], 3)


if __name__ == "__main__":
    unittest.main()
