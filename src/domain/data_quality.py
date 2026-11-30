import threading
from datetime import datetime, timedelta
from typing import Any, Dict, Optional


class DataQualityTracker:
    """数据质量追踪器 - 记录5分钟窗口内的采集成功/失败状态"""

    def __init__(self, repair_config: Optional[Dict[str, Any]] = None):
        self.window_history = {}  # {sn: {minute_point: success_boolean}}
        self.lock = threading.RLock()
        self.repair_config = dict(repair_config or {})

    def track_collection_result(self, sn: str, minute_point: datetime, success: bool):
        """记录每分钟采集结果"""
        with self.lock:
            if sn not in self.window_history:
                self.window_history[sn] = {}
            self.window_history[sn][minute_point] = success

            # 只保留最近10个时间点（覆盖2个5分钟窗口）
            if len(self.window_history[sn]) > 10:
                oldest_key = min(self.window_history[sn].keys())
                del self.window_history[sn][oldest_key]

    def generate_missing_point_field(self, sn: str, window_start: datetime) -> str:
        """生成missing_point字段"""
        with self.lock:
            missing_points = []

            for i in range(1, 6):
                minute_point = window_start + timedelta(minutes=i)
                success = self.window_history.get(sn, {}).get(minute_point, False)

                if not success:
                    missing_points.append(str(i))

            return "".join(missing_points)

    def analyze_failure_pattern(self, missing_point_str: str) -> Dict[str, Any]:
        """分析失败模式，区分网络丢包vs设备故障"""
        if not missing_point_str:
            return {
                "pattern_type": "none",
                "confidence": "high",
                "is_likely_device_fault": False,
                "max_consecutive": 0,
                "description": "no_missing_data",
            }

        missing_points = [int(x) for x in missing_point_str]
        total_missing = len(missing_points)

        max_consecutive = 1
        current_consecutive = 1

        for i in range(1, len(missing_points)):
            if missing_points[i] == missing_points[i - 1] + 1:
                current_consecutive += 1
                max_consecutive = max(max_consecutive, current_consecutive)
            else:
                current_consecutive = 1

        if max_consecutive >= 3:
            pattern_type = "consecutive"
            is_likely_device_fault = True
            confidence = "low"
            description = f"consecutive_failure_{max_consecutive}_points"
        elif max_consecutive >= 2:
            pattern_type = "consecutive"
            is_likely_device_fault = total_missing >= 3
            confidence = "medium"
            description = f"partial_consecutive_{max_consecutive}_points"
        else:
            pattern_type = "scattered"
            is_likely_device_fault = False
            confidence = "high"
            description = "scattered_network_loss"

        return {
            "pattern_type": pattern_type,
            "confidence": confidence,
            "is_likely_device_fault": is_likely_device_fault,
            "max_consecutive": max_consecutive,
            "description": description,
        }

    def calculate_data_repair(
        self,
        sn: str,
        window_start: datetime,
        original_service_size: int,
        original_cache_size: int,
    ) -> Dict[str, Any]:
        """计算数据修复策略"""
        missing_point_str = self.generate_missing_point_field(sn, window_start)
        failure_analysis = self.analyze_failure_pattern(missing_point_str)

        enable_repair = self.repair_config.get("enable_repair", True)
        min_points_for_repair = self.repair_config.get("min_points_for_repair", 2)
        max_missing_points = self.repair_config.get("max_missing_points", 3)
        repair_method_name = self.repair_config.get("repair_method", "average_x5")
        skip_device_fault_repair = self.repair_config.get("skip_device_fault_repair", True)

        collected_points = 5 - len(missing_point_str)
        missing_points = len(missing_point_str)

        should_repair = (
            enable_repair
            and missing_points > 0
            and collected_points >= min_points_for_repair
            and missing_points <= max_missing_points
            and (original_service_size > 0 or original_cache_size > 0)
            and not (skip_device_fault_repair and failure_analysis["is_likely_device_fault"])
        )

        if should_repair:
            repaired_service_size = int((original_service_size / collected_points) * 5) if original_service_size > 0 else 0
            repaired_cache_size = int((original_cache_size / collected_points) * 5) if original_cache_size > 0 else 0
            repair_method = f"{repair_method_name} (base_on_{collected_points}_points, {failure_analysis['confidence']}_confidence)"
        else:
            repaired_service_size = original_service_size
            repaired_cache_size = original_cache_size
            repair_method = "none"

            if missing_points == 0:
                repair_method = "none (no_missing_data)"
            elif collected_points < min_points_for_repair:
                repair_method = f"none (insufficient_points_{collected_points}<{min_points_for_repair})"
            elif missing_points > max_missing_points:
                repair_method = f"none (too_many_missing_{missing_points}>{max_missing_points})"
            elif original_service_size == 0 and original_cache_size == 0:
                repair_method = "none (no_valid_data)"
            elif failure_analysis["is_likely_device_fault"] and skip_device_fault_repair:
                repair_method = f"none (likely_device_fault_{failure_analysis['description']})"
            elif not enable_repair:
                repair_method = "none (disabled_by_config)"

        return {
            "should_repair": should_repair,
            "repair_method": repair_method,
            "repaired_service_size": repaired_service_size,
            "repaired_cache_size": repaired_cache_size,
            "collected_points": collected_points,
            "missing_points": missing_points,
            "original_service_size": original_service_size,
            "original_cache_size": original_cache_size,
            "failure_analysis": failure_analysis,
        }
