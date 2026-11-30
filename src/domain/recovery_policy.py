from dataclasses import dataclass
from typing import Any, Dict


@dataclass(frozen=True)
class RecoveryPolicy:
    max_normal_interval: int = 180
    max_recovery_interval: int = 600
    max_reset_interval: int = 600
    enable_last_info_reset: bool = True

    @classmethod
    def from_mapping(cls, config: Dict[str, Any]) -> "RecoveryPolicy":
        return cls(
            max_normal_interval=config.get("max_normal_interval", 180),
            max_recovery_interval=config.get("max_recovery_interval", 600),
            max_reset_interval=config.get("max_reset_interval", 600),
            enable_last_info_reset=config.get("enable_last_info_reset", True),
        )
