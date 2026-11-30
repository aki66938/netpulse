from dataclasses import dataclass
from typing import Any, Dict, List


@dataclass(frozen=True)
class RuntimeSnapshot:
    version: int
    hosts: List[Dict[str, Any]]
    snmp: Dict[str, Any]
    recovery: Dict[str, Any]
    logging: Dict[str, Any]
