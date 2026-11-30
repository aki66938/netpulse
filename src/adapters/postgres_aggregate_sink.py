import logging
from typing import Callable, Dict, List, Optional, Sequence, Tuple

from src.ports.aggregate_sink import AggregateSink


class PostgresAggregateSink(AggregateSink):
    def __init__(
        self,
        config: Dict[str, object],
        connect_fn: Optional[Callable[..., object]] = None,
        logger: Optional[logging.Logger] = None,
    ):
        self.config = config
        self.connect_fn = connect_fn or self._default_connect
        self.logger = logger or logging.getLogger(__name__)

    def _default_connect(self, **kwargs):
        import psycopg

        if "database" in kwargs and "dbname" not in kwargs:
            kwargs["dbname"] = kwargs.pop("database")
        else:
            kwargs.pop("database", None)
        return psycopg.connect(**kwargs)

    def _table_name(self) -> str:
        schema = str(self.config.get("schema", "netpulse"))
        return f"{schema}.five_min_traffic"

    def _connect_kwargs(self) -> Dict[str, object]:
        kwargs = {
            "host": self.config.get("host", "127.0.0.1"),
            "port": int(self.config.get("port", 5432)),
            "database": self.config.get("database", "platform"),
            "user": self.config.get("user", "netpulse_rw"),
            "password": self.config.get("password", ""),
            "connect_timeout": int(self.config.get("connect_timeout", 5)),
            "application_name": self.config.get("application_name", "netpulse"),
        }
        statement_timeout = int(self.config.get("statement_timeout", 10))
        kwargs["options"] = f"-c statement_timeout={statement_timeout * 1000}"
        return kwargs

    def _build_records(self, data_list: List[dict]) -> List[Tuple[object, ...]]:
        records = []
        source_host = self.config.get("source_host", "")
        source_app = self.config.get("source_app", "netpulse")

        for data in data_list:
            records.append(
                (
                    data.get("create_time"),
                    data.get("sn"),
                    data.get("device_name"),
                    data.get("target_ip"),
                    data.get("sys_name"),
                    data.get("type"),
                    int(data.get("service_size", 0) or 0),
                    int(data.get("cache_size", 0) or 0),
                    data.get("missing_point", "") or "",
                    source_host,
                    source_app,
                )
            )

        return records

    def write(self, data_list: List[dict], date_str: Optional[str] = None) -> bool:
        if not data_list:
            return True

        sql = f"""
INSERT INTO {self._table_name()} (
    window_start,
    sn,
    device_name,
    target_ip,
    sys_name,
    traffic_role,
    service_size,
    cache_size,
    missing_point,
    source_host,
    source_app
) VALUES (
    %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s
)
ON CONFLICT (sn, window_start) DO UPDATE SET
    device_name = EXCLUDED.device_name,
    target_ip = EXCLUDED.target_ip,
    sys_name = EXCLUDED.sys_name,
    traffic_role = EXCLUDED.traffic_role,
    service_size = EXCLUDED.service_size,
    cache_size = EXCLUDED.cache_size,
    missing_point = EXCLUDED.missing_point,
    source_host = EXCLUDED.source_host,
    source_app = EXCLUDED.source_app,
    created_at = NOW()
""".strip()

        records = self._build_records(data_list)

        try:
            with self.connect_fn(**self._connect_kwargs()) as conn:
                with conn.cursor() as cursor:
                    if hasattr(cursor, "executemany"):
                        cursor.executemany(sql, records)
                    else:
                        cursor.execute(sql, records)
                conn.commit()
            return True
        except Exception as exc:
            self.logger.error(f"PostgreSQL aggregate write failed: {exc}")
            return False
