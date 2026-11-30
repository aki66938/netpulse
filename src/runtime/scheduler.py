import time
from datetime import datetime, timedelta


class MinuteBoundaryScheduler:
    def wait_for_next_cycle(self, logger, immediate_start: bool = False) -> bool:
        if immediate_start:
            return False

        now = datetime.now()
        next_minute = (now + timedelta(minutes=1)).replace(second=0, microsecond=0)
        sleep_seconds = (next_minute - now).total_seconds()

        if sleep_seconds > 0:
            logger.info(f"等待下一分钟开始采集，等待时间: {sleep_seconds:.1f}秒 (下次采集: {next_minute.strftime('%H:%M:%S')})")
            time.sleep(sleep_seconds)

        return False

    def normalize_collect_time(self, now_after_wait: datetime) -> datetime:
        collect_time = now_after_wait.replace(second=0, microsecond=0)
        if now_after_wait.second > 30:
            collect_time = collect_time + timedelta(minutes=1)
        return collect_time

    def get_window_start(self, now: datetime, window: int = 5) -> datetime:
        minute = (now.minute // window) * window
        return now.replace(minute=minute, second=0, microsecond=0)
