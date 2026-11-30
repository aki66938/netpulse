import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock

from src.adapters.file_aggregate_sink import FileAggregateSink
from src.adapters.file_state_store import FileStateStore
from src.adapters.multi_aggregate_sink import MultiAggregateSink
from src.adapters.postgres_aggregate_sink import PostgresAggregateSink


class FileStateStoreTests(unittest.TestCase):
    def test_round_trip_last_info(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = FileStateStore(Path(tmp))
            payload = {
                "last_dt": "2026-04-20 10:00:00",
                "last_service": {"48": 1},
                "last_cache": {"48": 2},
            }

            self.assertTrue(store.write("TJM0000000001", payload))
            self.assertEqual(store.read("TJM0000000001"), payload)


class FileAggregateSinkTests(unittest.TestCase):
    def test_write_appends_json_lines_to_daily_log(self):
        with tempfile.TemporaryDirectory() as tmp:
            sink = FileAggregateSink(Path(tmp))
            payload = [
                {
                    "service_size": 100,
                    "cache_size": 20,
                    "sn": "TJM0000000001",
                    "create_time": "2026-04-20 10:00:00",
                }
            ]

            self.assertTrue(sink.write(payload, date_str="20260420"))

            lines = (Path(tmp) / "20260420.log").read_text(encoding="utf-8").strip().splitlines()
            self.assertEqual(len(lines), 1)
            self.assertEqual(json.loads(lines[0]), payload[0])


class MultiAggregateSinkTests(unittest.TestCase):
    def test_write_calls_all_child_sinks(self):
        payload = [{"sn": "TJM0000000001", "create_time": "2026-04-20 10:00:00"}]
        sink_a = Mock()
        sink_a.write.return_value = True
        sink_b = Mock()
        sink_b.write.return_value = True

        sink = MultiAggregateSink([sink_a, sink_b])

        self.assertTrue(sink.write(payload, date_str="20260420"))
        sink_a.write.assert_called_once_with(payload, date_str="20260420")
        sink_b.write.assert_called_once_with(payload, date_str="20260420")


class PostgresAggregateSinkTests(unittest.TestCase):
    def test_write_executes_upsert_with_records(self):
        payload = [
            {
                "service_size": 100,
                "cache_size": 20,
                "type": "main",
                "sn": "TJM0000000001",
                "device_name": "TJ-edge-01",
                "create_time": "2026-04-20 10:00:00",
                "sys_name": "EdgeSwitch-48",
                "target_ip": "192.0.2.100",
                "missing_point": "",
            }
        ]
        executed = {}

        class FakeCursor:
            def execute(self, sql, params):
                executed["sql"] = sql
                executed["params"] = params

            def __enter__(self):
                return self

            def __exit__(self, exc_type, exc, tb):
                return False

        class FakeConnection:
            def __init__(self):
                self.committed = False

            def cursor(self):
                return FakeCursor()

            def commit(self):
                self.committed = True

            def __enter__(self):
                return self

            def __exit__(self, exc_type, exc, tb):
                return False

        holder = {}

        def connect(**kwargs):
            holder["kwargs"] = kwargs
            conn = FakeConnection()
            holder["conn"] = conn
            return conn

        sink = PostgresAggregateSink(
            config={
                "host": "127.0.0.1",
                "port": 5432,
                "database": "netpulse",
                "schema": "netpulse",
                "user": "netpulse_rw",
                "password": "secret",
                "application_name": "netpulse",
            },
            connect_fn=connect,
        )

        self.assertTrue(sink.write(payload))
        self.assertIn("INSERT INTO netpulse.five_min_traffic", executed["sql"])
        self.assertIn("ON CONFLICT (sn, window_start) DO UPDATE", executed["sql"])
        self.assertEqual(executed["params"][0][0], "2026-04-20 10:00:00")
        self.assertEqual(executed["params"][0][1], "TJM0000000001")
        self.assertTrue(holder["conn"].committed)
        self.assertEqual(holder["kwargs"]["database"], "platform")

    def test_write_returns_false_when_connection_fails(self):
        sink = PostgresAggregateSink(
            config={"database": "netpulse", "schema": "netpulse"},
            connect_fn=lambda **kwargs: (_ for _ in ()).throw(RuntimeError("db down")),
        )

        self.assertFalse(sink.write([{"sn": "TJM0000000001", "create_time": "2026-04-20 10:00:00"}]))


if __name__ == "__main__":
    unittest.main()
