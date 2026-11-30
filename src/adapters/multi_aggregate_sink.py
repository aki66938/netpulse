from typing import Iterable, List, Optional

from src.ports.aggregate_sink import AggregateSink


class MultiAggregateSink(AggregateSink):
    def __init__(self, sinks: Iterable[AggregateSink]):
        self.sinks = list(sinks)

    def write(self, data_list: List[dict], date_str: Optional[str] = None) -> bool:
        overall_success = True
        for sink in self.sinks:
            success = sink.write(data_list, date_str=date_str)
            overall_success = overall_success and success
        return overall_success
