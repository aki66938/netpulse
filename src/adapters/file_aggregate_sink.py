import json
import os
import time
from datetime import datetime
from pathlib import Path
from typing import List, Optional

from src.ports.aggregate_sink import AggregateSink


class FileAggregateSink(AggregateSink):
    def __init__(self, aggregate_dir: Path):
        self.aggregate_dir = Path(aggregate_dir)
        self.aggregate_dir.mkdir(parents=True, exist_ok=True)

    def write(self, data_list: List[dict], date_str: Optional[str] = None, max_retries: int = 3) -> bool:
        target_date = date_str or datetime.now().strftime("%Y%m%d")
        file_path = self.aggregate_dir / f"{target_date}.log"
        lines_to_write = [json.dumps(data, ensure_ascii=False) + "\n" for data in data_list]

        for attempt in range(max_retries):
            try:
                with open(file_path, "a", encoding="utf-8") as f:
                    f.writelines(lines_to_write)
                    f.flush()
                    os.fsync(f.fileno())
                return True
            except Exception:
                if attempt < max_retries - 1:
                    time.sleep(0.1 * (attempt + 1))

        return False
