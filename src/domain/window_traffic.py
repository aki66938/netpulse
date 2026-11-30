import threading
from typing import Tuple


class WindowTrafficTracker:
    """5分钟窗口流量追踪器 - 分离窗口累积和原始计数器值"""

    def __init__(self):
        self.window_traffic = {}  # {sn: {idx: accumulated_traffic}}
        self.lock = threading.RLock()

    def add_minute_traffic(self, sn: str, idx: str, minute_traffic: int):
        """添加分钟流量到当前窗口累积"""
        with self.lock:
            if sn not in self.window_traffic:
                self.window_traffic[sn] = {}
            if idx not in self.window_traffic[sn]:
                self.window_traffic[sn][idx] = 0
            self.window_traffic[sn][idx] += minute_traffic

    def get_window_total(self, sn: str) -> Tuple[int, int]:
        """获取窗口总流量（不重置）"""
        with self.lock:
            if sn not in self.window_traffic:
                return 0, 0

            all_service = sum(
                traffic for idx, traffic in self.window_traffic[sn].items() if not idx.endswith("_cache")
            )
            all_cache = sum(
                traffic for idx, traffic in self.window_traffic[sn].items() if idx.endswith("_cache")
            )

            return all_service, all_cache

    def reset_window_traffic(self, sn: str):
        """重置指定设备的窗口累积流量"""
        with self.lock:
            if sn in self.window_traffic:
                self.window_traffic[sn] = {}

    def reset_all_window_traffic(self):
        """重置所有设备的窗口累积流量"""
        with self.lock:
            self.window_traffic = {}
