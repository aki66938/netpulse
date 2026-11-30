from typing import Dict, Optional, Tuple


class SnmpTransport:
    def collect_octets(self, device, logger=None) -> Tuple[Dict[str, int], Dict[str, int]]:
        raise NotImplementedError

    def get_system_info(self, device, logger=None) -> Dict[str, Optional[str]]:
        raise NotImplementedError
