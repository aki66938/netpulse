import subprocess
from typing import Dict, Any, Optional, List, Union
from .log import get_logger

def parse_snmp_value(result: str) -> Optional[int]:
    try:
        # 兼容Counter32/Counter64格式
        value = result.split(':')[-1].strip()
        return int(value)
    except Exception:
        return None

def parse_snmp_string(result: str) -> Optional[str]:
    """
    解析SNMP字符串值，支持多种格式：
    - SNMPv2-MIB::sysName.0 = STRING: "hostname"
    - sysName.0 = STRING: hostname  
    - :sysName.0 = STRING: HN-S6720S-S24S28X-A
    """
    try:
        if not result:
            return None
            
        # 查找 "STRING:" 关键字
        if "STRING:" in result:
            # 提取STRING:后面的内容
            parts = result.split("STRING:", 1)
            if len(parts) >= 2:
                value = parts[1].strip()
                # 去除引号（如果存在）
                if value.startswith('"') and value.endswith('"'):
                    value = value[1:-1]
                return value.strip() if value else None
        
        # 兜底：使用原有逻辑处理其他格式
        if ':' in result:
            value = result.split(':', 1)[-1].strip()
            # 去除引号
            if value.startswith('"') and value.endswith('"'):
                value = value[1:-1]
            return value.strip() if value else None
            
        return None
    except Exception:
        return None

class SnmpClient:
    def __init__(self, device: Dict[str, Any], logger=None, timeout: int = 2, retries: int = 1):
        self.device = device
        self.logger = logger or get_logger(device.get('name', 'snmp'))
        self.timeout = timeout
        self.retries = retries

    def snmpget(self, oid: str) -> Optional[str]:
        """
        执行snmpget命令，返回原始输出字符串
        """
        # 获取IP和端口
        target_ip = self.device.get('target_ip', self.device.get('ip', '127.0.0.1'))
        target_port = self.device.get('target_port', self.device.get('port', 161))
        
        # 调试日志
        self.logger.debug(f"原始target_ip: {target_ip}, target_port: {target_port}")
        
        # 处理UDP6格式：udp6:[IPv6] - 直接添加端口，不重复
        if target_ip.startswith("udp6:[") and target_ip.endswith("]"):
            snmp_address = f"{target_ip}:{target_port}"
        else:
            # IPv4或纯IPv6格式 - 直接拼接IP:端口
            snmp_address = f"{target_ip}:{target_port}"
        
        # 调试日志
        self.logger.debug(f"构建的snmp_address: {snmp_address}")
        
        cmd = [
            'snmpget',
            '-c', str(self.device.get('community', 'public')),
            '-v', str(self.device.get('version', '2c')),
            '-m', 'ALL',
            '-t', str(self.timeout),
            '-r', str(self.retries),
            snmp_address,
            oid
        ]
        try:
            self.logger.info(f"SNMP命令: {' '.join(cmd)}")
            result = subprocess.check_output(cmd, encoding='utf-8', stderr=subprocess.STDOUT)
            self.logger.info(f"SNMP原始返回: {result.strip()}")
            self.logger.debug(f"snmpget结果: {result.strip()}")
            return result.strip()
        except subprocess.CalledProcessError as e:
            self.logger.error(f"snmpget失败: {e.output.strip()}")
            return None
        except Exception as e:
            self.logger.error(f"snmpget异常: {e}")
            return None

    def get_interface_octets(self, direction: str = 'in') -> Dict[str, Optional[int]]:
        """
        支持多接口采集，返回{ifindex: value}字典
        direction: 'in' or 'out'
        按mode自动采集64位计数器OID，完全对齐旧架构。
        switch模式：in=6，out=10；server模式反之。
        v1.1.2: 对齐旧架构，专注64位计数器，不再降级32位。
        """
        ifindexes = self.device.get('ifindex')
        if not ifindexes:
            self.logger.error('未配置ifindex，无法采集接口流量')
            return {}
        if isinstance(ifindexes, (int, str)):
            ifindexes = [str(ifindexes)]
        elif isinstance(ifindexes, list):
            ifindexes = [str(idx) for idx in ifindexes]
        else:
            self.logger.error('ifindex类型不支持')
            return {}
        mode = self.device.get('mode', 'switch')
        result_dict = {}
        for idx in ifindexes:
            # 64位OID优先
            if mode == 'switch':
                oid_in = f"1.3.6.1.2.1.31.1.1.1.6.{idx}"   # ifHCInOctets
                oid_out = f"1.3.6.1.2.1.31.1.1.1.10.{idx}"  # ifHCOutOctets
            else:  # server
                oid_in = f"1.3.6.1.2.1.31.1.1.1.10.{idx}"
                oid_out = f"1.3.6.1.2.1.31.1.1.1.6.{idx}"
            oid = oid_in if direction == 'in' else oid_out
            result = self.snmpget(oid)
            value = parse_snmp_value(result) if result else None
            # v1.1.2: 对齐旧架构，移除32位降级功能
            # 现代设备应该都支持64位计数器，不再降级到32位
            # 如64位OID采集失败，降级采集32位 - 已废弃
            # if value is None:
            #     if direction == 'in':
            #         oid32 = f"1.3.6.1.2.1.2.2.1.10.{idx}"
            #     else:
            #         oid32 = f"1.3.6.1.2.1.2.2.1.16.{idx}"
            #     result32 = self.snmpget(oid32)
            #     value = parse_snmp_value(result32) if result32 else None
            result_dict[idx] = value
        return result_dict

    def get_interface_in_octets(self) -> Optional[int]:
        """
        获取接口入流量（ifInOctets），需配置ifindex
        """
        ifindex = self.device.get('ifindex')
        if not ifindex:
            self.logger.error('未配置ifindex，无法采集接口流量')
            return None
        oid = f"1.3.6.1.2.1.2.2.1.10.{ifindex}"
        result = self.snmpget(oid)
        if result:
            try:
                # 解析返回格式: IF-MIB::ifInOctets.74 = Counter32: 123456
                value = result.split(':')[-1].strip()
                return int(value)
            except Exception as e:
                self.logger.error(f"解析ifInOctets失败: {e}")
        return None

    def get_interface_out_octets(self) -> Optional[int]:
        """
        获取接口出流量（ifOutOctets），需配置ifindex
        """
        ifindex = self.device.get('ifindex')
        if not ifindex:
            self.logger.error('未配置ifindex，无法采集接口流量')
            return None
        oid = f"1.3.6.1.2.1.2.2.1.16.{ifindex}"
        result = self.snmpget(oid)
        if result:
            try:
                value = result.split(':')[-1].strip()
                return int(value)
            except Exception as e:
                self.logger.error(f"解析ifOutOctets失败: {e}")
        return None

    def get_system_info(self) -> Dict[str, Optional[str]]:
        """
        获取SNMP系统信息
        返回包含sys_name的字典
        """
        system_info = {
            "sys_name": None
        }
        
        # 获取系统名称 (sysName)
        sys_name_oid = "1.3.6.1.2.1.1.5.0"
        result = self.snmpget(sys_name_oid)
        if result:
            sys_name = parse_snmp_string(result)
            if sys_name:
                system_info["sys_name"] = sys_name
                self.logger.debug(f"获取系统名称: {sys_name}")
        
        return system_info 