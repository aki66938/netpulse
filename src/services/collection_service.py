from datetime import datetime
from typing import Dict, Optional, Tuple

from src.collector.snmp.algorithm import SnmpSample
from src.collector.snmp.log import get_logger


class CollectionService:
    def __init__(self, transport, log_file: Optional[str] = None):
        self.transport = transport
        self.log_file = log_file

    def collect_device(
        self,
        device: Dict,
        collect_time: datetime,
        system_info_cache: Optional[Dict] = None,
    ) -> Tuple[Optional[SnmpSample], Dict]:
        sn = str(device.get("sn") or device.get("name"))
        logger = get_logger(device.get("name", "snmp"), log_file=self.log_file)

        try:
            logger.info(f"[{sn}] 开始并发采集")
            in_octets, out_octets = self.transport.collect_octets(device, logger=logger)

            if in_octets and out_octets:
                system_info = None
                if system_info_cache is None or sn not in system_info_cache:
                    system_info = self.transport.get_system_info(device, logger=logger)
                    if system_info.get("sys_name"):
                        logger.info(f"[{sn}] 获取系统信息: sys_name='{system_info.get('sys_name')}'")
                else:
                    system_info = system_info_cache[sn]

                logger.info(f"[{sn}] 采集成功: in={in_octets}, out={out_octets}")
                curr_sample = SnmpSample(in_octets, out_octets, timestamp=collect_time.timestamp())

                return curr_sample, {
                    "device": device,
                    "logger": logger,
                    "success": True,
                    "system_info": system_info,
                }

            logger.error(f"[{sn}] get traffic_info (service: {in_octets}, cache: {out_octets}) failed, not output")
            return None, {
                "device": device,
                "logger": logger,
                "success": False,
                "error": f"数据不完整: in={len(in_octets)}项, out={len(out_octets)}项",
            }
        except Exception as e:
            logger.error(f"[{sn}] 采集失败: {e}")
            return None, {
                "device": device,
                "logger": logger,
                "success": False,
                "error": str(e),
            }
