import re
from typing import Optional, Dict
import time

# v1.1.2: 对齐旧架构，主要使用64位计数器
# 保留32位常量以确保向后兼容性，但实际不再使用
MAX_32 = 2 ** 32  # 已废弃，保留兼容性
MAX_64 = 18446744073709551615

# v1.1.2: 简化计数器算法，对齐旧架构
# 保留溢出检测相关常量以确保向后兼容性
OVERFLOW_THRESHOLD_RATIO = 0.8  # 当差值超过最大值80%时认为可能溢出（已废弃）

class SnmpSample:
    def __init__(self, in_octets: Dict[str, int], out_octets: Dict[str, int], timestamp: Optional[float] = None):
        self.in_octets = in_octets
        self.out_octets = out_octets
        self.timestamp = timestamp if timestamp is not None else time.time()

    def __repr__(self):
        return f"<SnmpSample in={self.in_octets} out={self.out_octets} ts={self.timestamp}>"

def detect_counter_overflow(curr_value: int, prev_value: int, max_counter: int = MAX_64) -> bool:
    """
    v1.0.6: 检测SNMP计数器是否发生溢出
    
    Args:
        curr_value: 当前计数器值
        prev_value: 前一次计数器值  
        max_counter: 计数器最大值
        
    Returns:
        True表示检测到溢出，False表示正常
    """
    if curr_value < prev_value:
        # 当前值小于前值，可能是计数器回绕或设备重启
        diff_magnitude = prev_value - curr_value
        overflow_threshold = max_counter * OVERFLOW_THRESHOLD_RATIO
        
        # 如果差值超过阈值，认为是溢出
        return diff_magnitude > overflow_threshold
    return False

def handle_counter_overflow(curr_value: int, prev_value: int, max_counter: int = MAX_64) -> int:
    """
    v1.1.2: 真正对齐旧架构，使用纯64位减法
    
    旧架构使用纯64位减法，无溢出检测，依赖64位计数器永不溢出。
    负值情况交由上层累计算法处理，不在此处归零。
    
    Args:
        curr_value: 当前计数器值
        prev_value: 前一次计数器值
        max_counter: 计数器最大值（保留兼容性）
        
    Returns:
        纯减法结果（可能为负值）
    """
    # 真正对齐旧版采集器：纯64位减法，不处理负值
    return curr_value - prev_value

def calc_diff(prev: SnmpSample, curr: SnmpSample, prev_diff: Optional[Dict[str, Dict[str, int]]] = None, max_counter=MAX_64, interval: int = 60) -> Dict[str, Dict[str, int]]:
    """
    计算每端口的字节diff，添加计数器溢出处理：
    diff = curr - prev + prev_diff（仅在间隔正好60秒时累加，否则为0）
    v1.1.2: 简化计数器算法，对齐旧架构，避免复杂溢出检测的误判。
    """
    if prev_diff is None:
        prev_diff = {k: {"diff_in": 0, "diff_out": 0} for k in curr.in_octets.keys()}
    dt = int(curr.timestamp - prev.timestamp)
    result = {}
    for idx in curr.in_octets:
        # 如果前一个采集没有该端口的数据，跳过差值计算
        if idx not in prev.in_octets:
            result[idx] = {"diff_in": 0, "diff_out": 0}
            continue
            
        prev_in = prev.in_octets.get(idx, 0)
        curr_in = curr.in_octets.get(idx, 0)
        
        # 如果前一个采集没有out数据，只处理in数据
        if idx not in prev.out_octets or idx not in curr.out_octets:
            # 只计算in，out设为0
            # v1.1.2: 完全对齐旧架构 - 只在60秒时计算和累加
            if dt == interval:
                diff_in = handle_counter_overflow(curr_in, prev_in, max_counter)
                diff_in += prev_diff.get(idx, {}).get("diff_in", 0)
            else:
                diff_in = 0  # 完全对齐旧版采集器：非60秒直接为0
                
            result[idx] = {"diff_in": diff_in, "diff_out": 0}
            continue
            
        prev_out = prev.out_octets.get(idx, 0)
        curr_out = curr.out_octets.get(idx, 0)
        
        # v1.1.2: 完全对齐旧架构 - 只在60秒时计算和累加
        if dt == interval:
            diff_in = handle_counter_overflow(curr_in, prev_in, max_counter)
            diff_out = handle_counter_overflow(curr_out, prev_out, max_counter)
            diff_in += prev_diff.get(idx, {}).get("diff_in", 0)
            diff_out += prev_diff.get(idx, {}).get("diff_out", 0)
        else:
            diff_in = 0  # 完全对齐旧版采集器：非60秒直接为0
            diff_out = 0
        result[idx] = {"diff_in": diff_in, "diff_out": diff_out}
    return result

def calc_rate(prev: SnmpSample, curr: SnmpSample, max_counter=MAX_64) -> Dict[str, Dict[str, float]]:
    dt = curr.timestamp - prev.timestamp
    if dt <= 0:
        return {}
    in_diff = calc_diff(prev, curr)
    out_diff = calc_diff(prev, curr)
    rates = {}
    for idx in in_diff:
        in_rate = in_diff[idx]["diff_in"] * 8 / dt  # bps
        out_rate = out_diff[idx]["diff_out"] * 8 / dt
        rates[idx] = {
            "in_rate_bps": in_rate,
            "out_rate_bps": out_rate,
            "in_rate_kbps": in_rate / 1000,
            "out_rate_kbps": out_rate / 1000,
            "interval": dt,
            "diff_in": in_diff[idx]["diff_in"],
            "diff_out": out_diff[idx]["diff_out"]
        }
    return rates

def calc_total(curr: SnmpSample) -> Dict[str, int]:
    """
    计算当前所有端口的累计总量（字节），直接返回octets和。
    """
    total_in = sum(curr.in_octets.values())
    total_out = sum(curr.out_octets.values())
    return {"service_size": total_in, "cache_size": total_out}

def format_device_model(dev_model_str: Optional[str]) -> Optional[str]:
    """
    从原始dev_model字符串中提取并格式化设备型号。
    规则：
    1. 提取品牌 (Huawei/FutureMatrix)。
    2. 提取括号中的型号信息 (如 S6720)。
    3. 组合成 [品牌][型号] 格式。
    """
    if not dev_model_str:
        return None

    brand = None
    model = None

    # 1. 提取品牌
    if "Huawei" in dev_model_str or "HUAWEI" in dev_model_str:
        brand = "Huawei"
    elif "FutureMatrix" in dev_model_str:
        brand = "FutureMatrix"

    # 2. 提取括号内的型号
    match = re.search(r'\((S\w+)', dev_model_str)
    if match:
        model = match.group(1)

    if brand and model:
        return f"[{brand}][{model}]"
    elif model:
        return model
    
    # 如果上述规则都无法匹配，尝试提取最后一个词作为备用型号
    words = dev_model_str.split()
    if words:
        last_word = words[-1]
        if last_word.startswith('S') or last_word.startswith('CE'):
            return last_word
            
    return dev_model_str # 返回原始字符串作为兜底 