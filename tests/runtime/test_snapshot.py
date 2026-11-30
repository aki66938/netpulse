import threading
import unittest

from src.config.hot_loader import ConfigHotLoader
from src.runtime.snapshot import RuntimeSnapshot


class RuntimeSnapshotTests(unittest.TestCase):
    def test_snapshot_is_immutable(self):
        snapshot = RuntimeSnapshot(
            version=3,
            hosts=[{"sn": "TJM0000000001"}],
            snmp={"timeout": 2, "retries": 1, "max_workers": 10, "collect_timeout": 45},
            recovery={"max_reset_interval": 600},
            logging={"log_dir": "./log"},
        )

        self.assertEqual(snapshot.version, 3)
        self.assertEqual(snapshot.hosts[0]["sn"], "TJM0000000001")
        self.assertEqual(snapshot.snmp["timeout"], 2)

        with self.assertRaises(AttributeError):
            snapshot.version = 4

    def test_hot_loader_builds_snapshot_from_stable_config(self):
        loader = ConfigHotLoader.__new__(ConfigHotLoader)
        loader._lock = threading.RLock()
        loader._config_version = 7
        loader._stable_config = {
            "snmp": {
                "hosts": [{"sn": "stable-device"}],
                "timeout": 2,
                "retries": 1,
                "max_workers": 10,
                "collect_timeout": 45,
            },
            "recovery": {"max_reset_interval": 600},
            "logging": {"log_dir": "./stable-log"},
        }
        loader._config = {
            "snmp": {
                "hosts": [{"sn": "live-device"}],
                "timeout": 9,
                "retries": 4,
                "max_workers": 99,
                "collect_timeout": 120,
            },
            "recovery": {"max_reset_interval": 999},
            "logging": {"log_dir": "./live-log"},
        }

        snapshot = loader.get_runtime_snapshot()

        self.assertEqual(snapshot.version, 7)
        self.assertEqual(snapshot.hosts, [{"sn": "stable-device"}])
        self.assertEqual(
            snapshot.snmp,
            {"timeout": 2, "retries": 1, "max_workers": 10, "collect_timeout": 45},
        )
        self.assertEqual(snapshot.recovery, {"max_reset_interval": 600})
        self.assertEqual(snapshot.logging, {"log_dir": "./stable-log"})


if __name__ == "__main__":
    unittest.main()
