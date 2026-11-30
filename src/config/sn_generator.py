"""
设备序列号自动生成器
格式: {地区代码}{类型}{IP标识}[ifindex]
IP标识:
- IPv4: 去掉点号的数字串，如文档地址 198.51.100.10 -> 1985110010
- IPv6: "v6" + IPv6 地址 MD5 的前 10 位十六进制
示例（占位值）: TJM0000000001
"""

import re
from typing import Dict, List, Optional
from .env_loader import env

class SnGenerator:
    """设备序列号生成器"""
    
    def __init__(self):
        self.region_mapping = env.get_region_mapping()
        self.type_mapping = env.get_type_mapping()
        self.default_region = env.get_default_region()
    
    def extract_region_code(self, name: str) -> str:
        """
        从设备名称中提取地区码
        
        Args:
            name: 设备名称，如 "TJ-node-a-backup"
            
        Returns:
            地区码，如 "TJ"
        """
        if not name:
            return self.default_region
        
        name_upper = name.upper()
        
        # 遍历地区映射表，查找匹配的关键词
        for region_code, keywords in self.region_mapping.items():
            for keyword in keywords:
                if keyword.upper() in name_upper:
                    return region_code
        
        # 如果没有找到匹配，尝试从名称开头提取
        # 匹配模式：XX- 或 XX_ 格式的地区码
        match = re.match(r'^([A-Z]{2})[_\-]', name_upper)
        if match:
            potential_code = match.group(1)
            if potential_code in self.region_mapping:
                return potential_code
        
        # 都没找到，返回默认地区码
        return self.default_region
    
    def get_type_code(self, device_type: str) -> str:
        """
        获取设备类型码
        
        Args:
            device_type: 设备类型，如 "main", "EDGE-C", "other"
            
        Returns:
            类型码，如 "M", "B", "O"
        """
        return self.type_mapping.get(device_type, "O")
    
    def clean_ip(self, ip: str) -> str:
        """
        清理IP地址，支持IPv4、IPv6和UDP6格式
        
        Args:
            ip: IP地址，支持格式：
                - IPv4: "198.51.100.10"
                - IPv6: "2001:db8::1"
                - UDP6: "udp6:[2001:db8::1]"
                
        Returns:
            清理后的IP字符串，用于SN生成
        """
        # 处理UDP6格式: udp6:[IPv6] - 提取IPv6地址部分
        if ip.startswith("udp6:[") and ip.endswith("]"):
            # 提取IPv6地址部分
            start = ip.find("[") + 1
            end = ip.rfind("]")
            if start > 0 and end > start:
                ipv6_addr = ip[start:end]
                # IPv6地址哈希化处理，避免过长
                import hashlib
                ip_hash = hashlib.md5(ipv6_addr.encode()).hexdigest()[:10]
                return f"v6{ip_hash}"
        
        # 处理纯IPv6地址
        elif ":" in ip and "." not in ip:
            # IPv6地址哈希化处理，避免过长
            import hashlib
            ip_hash = hashlib.md5(ip.encode()).hexdigest()[:10]
            return f"v6{ip_hash}"
        
        # 处理IPv4地址（原逻辑）
        else:
            return ip.replace(".", "")
    
    def generate(self, target_ip: str, name: str, device_type: str, ifindex: str = "") -> str:
        """
        生成设备序列号
        
        Args:
            target_ip: 目标IP地址
            name: 设备名称
            device_type: 设备类型
            ifindex: 接口索引，支持多端口区分
            
        Returns:
            设备序列号，如 "TJM0000000013" (包含ifindex)
        """
        region_code = self.extract_region_code(name)
        type_code = self.get_type_code(device_type)
        ip_clean = self.clean_ip(target_ip)
        
        # v1.1.0: 新增ifindex支持，用于区分同一设备的不同端口
        if ifindex:
            sn = f"{region_code}{type_code}{ip_clean}{ifindex}"
        else:
            # 向后兼容：如果没有ifindex，保持原格式
            sn = f"{region_code}{type_code}{ip_clean}"
        
        return sn
    
    def validate_sn(self, sn: str) -> bool:
        """
        验证设备序列号格式是否正确
        
        Args:
            sn: 设备序列号
            
        Returns:
            是否有效
        """
        if not sn or len(sn) < 5:
            return False
        
        # v1.1.0: 支持新格式验证：地区码(2位) + 类型码(1位) + IP数字 + [ifindex]
        # 兼容格式：TJM0000000001 (旧格式) 或 TJM0000000013 (新格式带ifindex)
        pattern = r'^[A-Z]{2}[MBO]\d+$'
        return bool(re.match(pattern, sn))
    
    def parse_sn(self, sn: str) -> Optional[Dict[str, str]]:
        """
        解析设备序列号，提取组成部分
        
        Args:
            sn: 设备序列号（格式见模块文档）
            
        Returns:
            解析结果字典或None，字段包括 region_code / type_code /
            ip_numbers / ifindex / reconstructed_ip
        """
        if not self.validate_sn(sn):
            return None
        
        region_code = sn[:2]
        type_code = sn[2]
        ip_numbers = sn[3:]
        
        # 尝试重构IP地址（假设是标准的4段IP）
        if len(ip_numbers) >= 4:
            # 简单重构：每段最多3位数字
            ip_parts = []
            remaining = ip_numbers
            
            # 尝试标准分割方式
            if len(remaining) == 9:  # 如 123456789 -> 123.45.67.89
                ip_parts = [remaining[0:3], remaining[3:5], remaining[5:7], remaining[7:9]]
            elif len(remaining) == 10:  # 10 位数字串按 3/2/2/3 还原为 IPv4
                ip_parts = [remaining[0:3], remaining[3:5], remaining[5:7], remaining[7:10]]
            elif len(remaining) == 11:  # 如 12345678901 -> 123.45.67.8901 (不太可能)
                ip_parts = [remaining[0:3], remaining[3:5], remaining[5:7], remaining[7:11]]
            else:
                # 其他情况，尝试平均分割
                part_len = len(remaining) // 4
                extra = len(remaining) % 4
                start = 0
                for i in range(4):
                    end = start + part_len + (1 if i < extra else 0)
                    ip_parts.append(remaining[start:end])
                    start = end
            
            # 验证IP段是否合理（0-255）
            try:
                int_parts = [int(part) for part in ip_parts if part]
                if len(int_parts) == 4 and all(0 <= part <= 255 for part in int_parts):
                    reconstructed_ip = '.'.join(ip_parts)
                else:
                    reconstructed_ip = f"未知IP({ip_numbers})"
            except ValueError:
                reconstructed_ip = f"无效IP({ip_numbers})"
        else:
            reconstructed_ip = f"IP过短({ip_numbers})"
        
        return {
            'region_code': region_code,
            'type_code': type_code,
            'ip_numbers': ip_numbers,
            'reconstructed_ip': reconstructed_ip
        }

# 创建全局实例
sn_generator = SnGenerator()


def generate_sn(target_ip: str, name: str, device_type: str, ifindex: str = "") -> str:
    """
    便捷函数：生成设备序列号
    
    Args:
        target_ip: 目标IP地址
        name: 设备名称  
        device_type: 设备类型
        ifindex: 接口索引（v1.1.0新增）
        
    Returns:
        设备序列号
    """
    return sn_generator.generate(target_ip, name, device_type, ifindex)


def parse_sn(sn: str) -> Optional[Dict[str, str]]:
    """
    便捷函数：解析设备序列号
    
    Args:
        sn: 设备序列号
        
    Returns:
        解析结果或None
    """
    return sn_generator.parse_sn(sn)