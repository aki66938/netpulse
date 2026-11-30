from typing import List


class AggregateSink:
    def write(self, data_list: List[dict], date_str: str = None) -> bool:
        raise NotImplementedError
