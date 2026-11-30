from typing import Dict


class StateStore:
    def read(self, sn: str) -> Dict:
        raise NotImplementedError

    def write(self, sn: str, data: Dict) -> bool:
        raise NotImplementedError
