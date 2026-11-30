from typing import Dict, Optional, Tuple

from src.collector.snmp.snmp_client import SnmpClient
from src.ports.snmp_transport import SnmpTransport


class CliSnmpTransport(SnmpTransport):
    def __init__(self, timeout: int = 2, retries: int = 1):
        self.timeout = timeout
        self.retries = retries

    def _build_client(self, device, logger=None) -> SnmpClient:
        return SnmpClient(device, logger=logger, timeout=self.timeout, retries=self.retries)

    def collect_octets(self, device, logger=None) -> Tuple[Dict[str, int], Dict[str, int]]:
        client = self._build_client(device, logger=logger)
        in_octets_raw = client.get_interface_octets("in")
        out_octets_raw = client.get_interface_octets("out")
        in_octets = {k: v for k, v in in_octets_raw.items() if v is not None}
        out_octets = {k: v for k, v in out_octets_raw.items() if v is not None}
        return in_octets, out_octets

    def get_system_info(self, device, logger=None) -> Dict[str, Optional[str]]:
        client = self._build_client(device, logger=logger)
        return client.get_system_info()
