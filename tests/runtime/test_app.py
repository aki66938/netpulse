import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from src.adapters.file_aggregate_sink import FileAggregateSink
from src.adapters.multi_aggregate_sink import MultiAggregateSink
from src.adapters.postgres_aggregate_sink import PostgresAggregateSink
from src.runtime.app import build_app


class BuildAppTests(unittest.TestCase):
    def test_build_app_uses_file_sink_when_postgres_disabled(self):
        with tempfile.TemporaryDirectory() as tmp:
            with patch("src.runtime.app.ConfigHotLoader") as config_loader:
                config = Mock()
                config_loader.return_value = config

                with patch("src.runtime.app.get_logger", return_value=Mock()), \
                    patch("src.runtime.app.env.get_config_path", return_value="config.json"), \
                    patch("src.runtime.app.env.get_device_config_dir", return_value=str(Path(tmp) / "conf")), \
                    patch("src.runtime.app.env.get_check_interval", return_value=5), \
                    patch("src.runtime.app.env.get_log_dir", return_value=tmp), \
                    patch("src.runtime.app.env.get", side_effect=lambda section, key, default=None: False if (section, key) == ("postgres", "enabled") else ("cloud_5m" if (section, key) == ("logging", "cloud_5m_dir") else default)), \
                    patch("src.runtime.app.env.get_section", return_value={}):
                    app = build_app()

        self.assertIsInstance(app.aggregate_sink, FileAggregateSink)

    def test_build_app_wraps_file_and_postgres_sinks_when_enabled(self):
        with tempfile.TemporaryDirectory() as tmp:
            with patch("src.runtime.app.ConfigHotLoader") as config_loader:
                config = Mock()
                config_loader.return_value = config

                def get_value(section, key, default=None):
                    if (section, key) == ("postgres", "enabled"):
                        return True
                    if (section, key) == ("logging", "cloud_5m_dir"):
                        return "cloud_5m"
                    return default

                def get_section(section):
                    if section == "postgres":
                        return {
                            "enabled": True,
                            "host": "127.0.0.1",
                            "port": 5432,
                            "database": "netpulse",
                            "schema": "netpulse",
                            "user": "netpulse_rw",
                            "password": "secret",
                        }
                    return {}

                with patch("src.runtime.app.get_logger", return_value=Mock()), \
                    patch("src.runtime.app.env.get_config_path", return_value="config.json"), \
                    patch("src.runtime.app.env.get_device_config_dir", return_value=str(Path(tmp) / "conf")), \
                    patch("src.runtime.app.env.get_check_interval", return_value=5), \
                    patch("src.runtime.app.env.get_log_dir", return_value=tmp), \
                    patch("src.runtime.app.env.get", side_effect=get_value), \
                    patch("src.runtime.app.env.get_section", side_effect=get_section):
                    app = build_app()

        self.assertIsInstance(app.aggregate_sink, MultiAggregateSink)
        self.assertEqual(len(app.aggregate_sink.sinks), 2)
        self.assertIsInstance(app.aggregate_sink.sinks[0], FileAggregateSink)
        self.assertIsInstance(app.aggregate_sink.sinks[1], PostgresAggregateSink)


if __name__ == "__main__":
    unittest.main()
