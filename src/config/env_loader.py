"""
环境配置加载器
支持TOML格式的环境变量配置文件
"""

import os
import sys
from pathlib import Path
from typing import Any, Dict, Optional

def load_toml_simple(file_path: str) -> Dict[str, Any]:
    """
    简单的TOML解析器（仅支持基本格式，避免外部依赖）
    支持: [section], key = value, key = "string", key = number, key = boolean
    """
    config = {}
    current_section = None
    
    try:
        with open(file_path, 'r', encoding='utf-8') as f:
            for line_num, line in enumerate(f, 1):
                line = line.strip()
                
                # 跳过空行和注释
                if not line or line.startswith('#'):
                    continue
                
                # 处理节(section)
                if line.startswith('[') and line.endswith(']'):
                    section_name = line[1:-1].strip()
                    
                    # 处理嵌套section，如 [sn.region_mapping]
                    if '.' in section_name:
                        parts = section_name.split('.')
                        current_section = parts[0]
                        
                        # 确保主section存在
                        if current_section not in config:
                            config[current_section] = {}
                        
                        # 处理子section
                        target = config[current_section]
                        for part in parts[1:-1]:
                            if part not in target:
                                target[part] = {}
                            target = target[part]
                        
                        # 设置最终的嵌套section
                        final_key = parts[-1]
                        if final_key not in target:
                            target[final_key] = {}
                        
                        # 更新当前section指向嵌套位置
                        current_section = section_name
                    else:
                        current_section = section_name
                        if current_section not in config:
                            config[current_section] = {}
                    continue
                
                # 处理键值对
                if '=' in line:
                    # 移除行内注释
                    if '#' in line:
                        line = line[:line.index('#')].strip()
                    
                    key, value = line.split('=', 1)
                    key = key.strip()
                    value = value.strip()
                    
                    # 解析值
                    parsed_value = parse_value(value)
                    
                    # 存储到对应的section
                    if current_section:
                        if '.' in current_section:
                            # 嵌套section的处理
                            parts = current_section.split('.')
                            target = config[parts[0]]
                            for part in parts[1:]:
                                target = target[part]
                            target[key] = parsed_value
                        else:
                            config[current_section][key] = parsed_value
                    else:
                        config[key] = parsed_value
                        
    except Exception as e:
        raise Exception(f"TOML解析错误 (行 {line_num}): {e}")
    
    return config

def parse_value(value: str) -> Any:
    """解析TOML值"""
    # 移除首尾空格
    value = value.strip()
    
    # 数组值（方括号包围）
    if value.startswith('[') and value.endswith(']'):
        array_content = value[1:-1].strip()
        if not array_content:
            return []
        
        # 分割数组元素
        elements = []
        current_element = ""
        in_quotes = False
        quote_char = None
        
        for char in array_content:
            if char in ['"', "'"] and not in_quotes:
                in_quotes = True
                quote_char = char
                current_element += char
            elif char == quote_char and in_quotes:
                in_quotes = False
                current_element += char
                quote_char = None
            elif char == ',' and not in_quotes:
                elements.append(parse_value(current_element.strip()))
                current_element = ""
            else:
                current_element += char
        
        # 添加最后一个元素
        if current_element.strip():
            elements.append(parse_value(current_element.strip()))
        
        return elements
    
    # 字符串值（带引号）
    if (value.startswith('"') and value.endswith('"')) or \
       (value.startswith("'") and value.endswith("'")):
        return value[1:-1]
    
    # 布尔值
    if value.lower() == 'true':
        return True
    elif value.lower() == 'false':
        return False
    
    # 数字值
    try:
        if '.' in value:
            return float(value)
        else:
            return int(value)
    except ValueError:
        pass
    
    # 默认作为字符串返回
    return value

class EnvLoader:
    """环境配置加载器"""
    
    def __init__(self, settings_file: str = "settings.toml"):
        self.settings_file = Path(settings_file)
        self._config = {}
        self._load_settings()
    
    def _load_settings(self):
        """加载设置文件"""
        if not self.settings_file.exists():
            # 如果设置文件不存在，使用默认配置
            self._config = self._get_default_config()
            return
        
        try:
            self._config = load_toml_simple(str(self.settings_file))
            # 自动同步VERSION文件中的版本号
            self._sync_version_from_file()
        except Exception as e:
            print(f"警告: 设置文件加载失败 ({e})，使用默认配置")
            self._config = self._get_default_config()
    
    def _sync_version_from_file(self):
        """从VERSION文件同步版本号"""
        version_file = Path("VERSION")
        if version_file.exists():
            try:
                with open(version_file, 'r', encoding='utf-8') as f:
                    file_version = f.read().strip()
                
                # 更新配置中的版本号
                if "application" not in self._config:
                    self._config["application"] = {}
                
                self._config["application"]["version"] = file_version
                
            except Exception as e:
                print(f"警告: VERSION文件读取失败 ({e})，使用配置文件中的版本号")
    
    def _read_version_file(self) -> str:
        """读取VERSION文件中的版本号"""
        import sys
        import os
        
        # 尝试多个可能的VERSION文件位置
        possible_paths = [
            Path("VERSION"),  # 当前目录
            Path(__file__).parent.parent.parent / "VERSION",  # 源码根目录
            Path(sys.executable).parent / "VERSION",  # 二进制文件同目录
            Path(os.getcwd()) / "VERSION",  # 工作目录
        ]
        
        # 如果是Nuitka编译的二进制文件，尝试从内置资源读取
        if hasattr(sys, '_MEIPASS') or '__compiled__' in globals():
            try:
                # Nuitka编译后，数据文件在特定位置
                if hasattr(sys, '_MEIPASS'):
                    version_path = os.path.join(sys._MEIPASS, 'VERSION')
                else:
                    version_path = 'VERSION'
                
                with open(version_path, 'r', encoding='utf-8') as f:
                    return f.read().strip()
            except Exception:
                pass
        
        # 尝试从可能的路径读取
        for version_file in possible_paths:
            if version_file.exists():
                try:
                    with open(version_file, 'r', encoding='utf-8') as f:
                        return f.read().strip()
                except Exception:
                    continue
        
        # 如果都读取失败，返回默认版本号
        return "1.1.1"
    
    def _get_default_config(self) -> Dict[str, Any]:
        """获取默认配置"""
        # 尝试从VERSION文件读取版本号
        default_version = self._read_version_file()
        
        return {
            "paths": {
                "config_file": "config.json",
                "device_config_dir": "./conf",
            },
            "monitoring": {
                "check_interval": 5,
                "enable_hot_reload": True,
            },
            "logging": {
                "log_dir": "./log",
                "stat_log_file": "netpulse_stat.log",
                "cloud_5m_dir": "cloud_5m",
            },
            "snmp": {
                "default_timeout": 2,
                "default_retries": 1,
                "max_workers": 10,
                "collect_timeout": 45,
            },
            "application": {
                "version": default_version,
                "collect_interval": 60,
                "five_min_window": 5,
            },
            "sn": {
                "region_mapping": {
                    "TJ": ["天津", "Tianjin", "TJ"],
                    "FJ": ["福建", "Fujian", "FJ"],
                    "SD": ["山东", "Shandong", "SD"],
                    "HN": ["湖南", "Hunan", "HN"],
                    "HB": ["湖北", "Hubei", "HB"],
                    "BJ": ["北京", "Beijing", "BJ"],
                    "SH": ["上海", "Shanghai", "SH"],
                    "GZ": ["广州", "Guangzhou", "GZ"],
                    "GD": ["广东", "Guangdong", "GD"],
                },
                "type_mapping": {
                    "main": "M",
                    "EDGE-C": "B",
                    "other": "O",
                },
                "default_region": "UN",
            },
            "debug": {
                "enable_debug": False,
                "verbose_logging": False,
            },
            "postgres": {
                "enabled": False,
                "host": "127.0.0.1",
                "port": 5432,
                "database": "netpulse",
                "schema": "netpulse",
                "user": "netpulse_rw",
                "password": "",
                "connect_timeout": 5,
                "statement_timeout": 10,
                "application_name": "netpulse",
            },
        }
    
    def get(self, section: str, key: str, default: Any = None) -> Any:
        """获取配置值"""
        return self._config.get(section, {}).get(key, default)
    
    def get_section(self, section: str) -> Dict[str, Any]:
        """获取整个配置节"""
        return self._config.get(section, {})
    
    def get_config_path(self) -> str:
        """获取主配置文件路径"""
        return self.get("paths", "config_file", "config.json")
    
    def get_device_config_dir(self) -> str:
        """获取设备配置目录路径"""
        dir_path = self.get("paths", "device_config_dir", "./conf")
        
        # 处理相对路径
        if not os.path.isabs(dir_path):
            dir_path = os.path.abspath(dir_path)
        
        return dir_path
    
    def get_check_interval(self) -> int:
        """获取配置检查间隔"""
        return self.get("monitoring", "check_interval", 5)
    
    def is_hot_reload_enabled(self) -> bool:
        """是否启用热更新"""
        return self.get("monitoring", "enable_hot_reload", True)
    
    def get_max_workers(self) -> int:
        """获取最大工作线程数"""
        return self.get("snmp", "max_workers", 10)
    
    def get_collect_timeout(self) -> int:
        """获取采集超时时间"""
        return self.get("snmp", "collect_timeout", 45)
    
    def get_log_dir(self) -> str:
        """获取日志目录"""
        log_dir = self.get("logging", "log_dir", "./log")
        if not os.path.isabs(log_dir):
            log_dir = os.path.abspath(log_dir)
        return log_dir
    
    def get_stat_log_file(self) -> str:
        """获取统计日志文件完整路径"""
        log_dir = self.get_log_dir()
        filename = self.get("logging", "stat_log_file", "netpulse_stat.log")
        return os.path.join(log_dir, filename)
    
    def get_version(self) -> str:
        """获取应用版本"""
        return self.get("application", "version", "1.0.2")
    
    def is_debug_enabled(self) -> bool:
        """是否启用调试模式"""
        return self.get("debug", "enable_debug", False)
    
    def reload(self):
        """重新加载配置"""
        self._load_settings()
    
    def sync_version(self):
        """手动同步VERSION文件中的版本号"""
        self._sync_version_from_file()
    
    def get_region_mapping(self) -> Dict[str, list]:
        """获取地区码映射表"""
        return self.get("sn", "region_mapping", {})
    
    def get_type_mapping(self) -> Dict[str, str]:
        """获取设备类型映射表"""
        return self.get("sn", "type_mapping", {})
    
    def get_default_region(self) -> str:
        """获取默认地区码"""
        return self.get("sn", "default_region", "UN")
    
    def get_all_config(self) -> Dict[str, Any]:
        """获取所有配置"""
        return self._config.copy()
    
    def print_config(self):
        """打印当前配置"""
        print("当前环境配置:")
        print("=" * 50)
        for section, values in self._config.items():
            print(f"[{section}]")
            for key, value in values.items():
                print(f"  {key} = {value}")
            print()

# 创建全局实例
env = EnvLoader()
