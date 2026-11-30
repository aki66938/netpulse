import unittest
from datetime import datetime

from src.services.collection_service import CollectionService


class FakeTransport:
    def collect_octets(self, device, logger=None):
        return {"48": 100}, {"48": 20}

    def get_system_info(self, device, logger=None):
        return {"sys_name": "EdgeSwitch-48S6Q-HI"}


class IncompleteTransport:
    def collect_octets(self, device, logger=None):
        return {"48": 100}, {}

    def get_system_info(self, device, logger=None):
        return {}


class CollectionServiceTests(unittest.TestCase):
    def test_collect_one_device_returns_sample_and_metadata(self):
        service = CollectionService(FakeTransport())

        sample, metadata = service.collect_device(
            {"sn": "TJM0000000001", "name": "tj-device"},
            datetime(2026, 4, 20, 10, 0, 0),
            {},
        )

        self.assertIsNotNone(sample)
        self.assertTrue(metadata["success"])
        self.assertEqual(metadata["system_info"]["sys_name"], "EdgeSwitch-48S6Q-HI")

    def test_collect_device_uses_cached_system_info(self):
        service = CollectionService(FakeTransport())

        _, metadata = service.collect_device(
            {"sn": "TJM0000000001", "name": "tj-device"},
            datetime(2026, 4, 20, 10, 0, 0),
            {"TJM0000000001": {"sys_name": "cached-name"}},
        )

        self.assertEqual(metadata["system_info"]["sys_name"], "cached-name")

    def test_collect_device_marks_incomplete_octets_as_failure(self):
        service = CollectionService(IncompleteTransport())

        sample, metadata = service.collect_device(
            {"sn": "TJM0000000001", "name": "tj-device"},
            datetime(2026, 4, 20, 10, 0, 0),
            {},
        )

        self.assertIsNone(sample)
        self.assertFalse(metadata["success"])


if __name__ == "__main__":
    unittest.main()
