import json
import os
import time
import threading
import copy
from pathlib import Path
from typing import Any, Dict, List, Optional, Callable
import logging
from datetime import datetime
from .sn_generator import generate_sn
from src.runtime.snapshot import RuntimeSnapshot

class ConfigHotLoader:
    """
    支持配置热更新的加载器
    支持JSON格式配置文件，支持单文件或多文件（按设备序列号分割）模式
    """
    
    def __init__(self, 
                 config_path: str = "config.json",
                 device_config_dir: str = "/opt/netpulse/conf",
                 check_interval: int = 5,
                 on_config_change: Optional[Callable] = None):
        """
        初始化配置热加载器
        
        Args:
            config_path: 单文件配置路径
            device_config_dir: 设备配置目录（按SN分文件）
            check_interval: 检查间隔（秒）
            on_config_change: 配置变更回调函数
        """
        self.config_path = Path(config_path)
        self.device_config_dir = Path(device_config_dir)
        self.check_interval = check_interval
        self.on_config_change = on_config_change
        
        # 内部状态
        self._config = None
        self._last_modified = {}
        self._lock = threading.RLock()
        self._monitor_thread = None
        self._stop_monitoring = False
        
        # v1.1.2: 新增稳定配置快照机制，解决并发竞态条件
        self._stable_config = None  # 稳定配置快照（用于采集）
        self._config_version = 0    # 配置版本号
        self._pending_renames = []  # 待执行的文件重命名队列
        
        # 配置模式：'single' 或 'multi'
        self._config_mode = self._detect_config_mode()
        
        # 日志配置
        self.logger = logging.getLogger(__name__)
        
        # 初始加载
        self._load_config()
        
    def _detect_config_mode(self) -> str:
        """检测配置模式"""
        if self.device_config_dir.exists() and self.device_config_dir.is_dir():
            device_files = list(self.device_config_dir.glob("*.json"))
            if device_files:
                return "multi"
        
        if self.config_path.exists():
            return "single"
            
        # 都不存在时，优先尝试单文件模式
        return "single"
    
    def _load_config(self) -> bool:
        """加载配置文件，返回是否成功"""
        try:
            with self._lock:
                if self._config_mode == "multi":
                    return self._load_multi_config()
                else:
                    return self._load_single_config()
        except Exception as e:
            self.logger.error(f"配置加载失败: {e}")
            return False
    
    def _load_single_config(self) -> bool:
        """加载单个配置文件"""
        if not self.config_path.exists():
            self.logger.warning(f"配置文件不存在: {self.config_path}")
            return False
            
        try:
            with open(self.config_path, "r", encoding="utf-8") as f:
                config = json.load(f)
            
            # 验证配置
            if not self._validate_config(config):
                self.logger.error("配置验证失败")
                return False
            
            self._config = config
            self._last_modified[str(self.config_path)] = self.config_path.stat().st_mtime
            self.logger.info(f"成功加载配置文件: {self.config_path}")
            return True
            
        except json.JSONDecodeError as e:
            self.logger.error(f"JSON格式错误: {e}")
            return False
        except Exception as e:
            self.logger.error(f"配置加载异常: {e}")
            return False
    
    def _load_multi_config(self) -> bool:
        """加载多设备配置文件"""
        if not self.device_config_dir.exists():
            self.logger.warning(f"设备配置目录不存在: {self.device_config_dir}")
            return False
        
        try:
            devices = []
            global_config = {
                "snmp": {
                    "timeout": 2,
                    "retries": 1,
                    "hosts": []
                }
            }
            
            # 扫描所有JSON文件，排除主配置文件
            device_files = list(self.device_config_dir.glob("*.json"))
            # 排除主配置文件（如果在同一目录下）
            main_config_name = Path(self.config_path).name
            device_files = [f for f in device_files if f.name != main_config_name]
            
            if not device_files:
                self.logger.warning(f"设备配置目录中没有找到设备JSON文件: {self.device_config_dir}")
                return False
            
            for device_file in device_files:
                try:
                    with open(device_file, "r", encoding="utf-8") as f:
                        device_config = json.load(f)
                    
                    # 验证单个设备配置
                    if self._validate_device_config(device_config):
                        # v1.1.2: 在锁内处理设备配置，确保原子性
                        with self._lock:
                            processed_config, sn, final_file_path = self._process_device_config(device_config, device_file)
                        
                        # 如果处理后仍然没有sn，使用文件名作为后备
                        if not sn:
                            sn = final_file_path.stem
                            processed_config["sn"] = sn
                            self.logger.info(f"使用文件名作为SN: {sn}")
                        
                        devices.append(processed_config)
                        self._last_modified[str(final_file_path)] = final_file_path.stat().st_mtime
                        
                        # 记录加载结果
                        if final_file_path != device_file:
                            self.logger.info(f"设备配置已重命名并加载: {device_file.name} -> {final_file_path.name} (SN: {sn})")
                        else:
                            self.logger.debug(f"加载设备配置: {final_file_path.name} (SN: {sn})")
                    else:
                        self.logger.warning(f"设备配置验证失败: {device_file}")
                        
                except Exception as e:
                    self.logger.error(f"加载设备配置失败 {device_file}: {e}")
                    continue
            
            if not devices:
                self.logger.error("没有成功加载任何设备配置")
                return False
            
            global_config["snmp"]["hosts"] = devices
            self._config = global_config
            
            # v1.1.2: 立即提交到稳定配置，确保采集程序可以获得稳定的配置
            self.commit_config_changes()
            
            self.logger.info(f"成功加载 {len(devices)} 个设备配置")
            return True
            
        except Exception as e:
            self.logger.error(f"多设备配置加载异常: {e}")
            return False
    
    def _validate_config(self, config: Dict[str, Any]) -> bool:
        """验证完整配置文件"""
        try:
            # 检查基本结构
            if not isinstance(config, dict):
                return False
            
            snmp_config = config.get("snmp", {})
            if not isinstance(snmp_config, dict):
                return False
            
            hosts = snmp_config.get("hosts", [])
            if not isinstance(hosts, list):
                return False
            
            # 验证每个设备配置
            for host in hosts:
                if not self._validate_device_config(host):
                    return False
            
            return True
            
        except Exception:
            return False
    
    def _validate_device_config(self, device: Dict[str, Any]) -> bool:
        """验证单个设备配置"""
        try:
            # 支持新旧字段名
            target_ip = device.get("target_ip") or device.get("ip")
            target_port = device.get("target_port") or device.get("port", 161)
            
            required_fields = [("target_ip", "ip"), ("community",)]
            for field_group in required_fields:
                if isinstance(field_group, tuple):
                    # 支持新旧字段名
                    if not any(device.get(field) for field in field_group):
                        self.logger.warning(f"设备配置缺少必需字段: {field_group}")
                        return False
                else:
                    if field_group not in device:
                        self.logger.warning(f"设备配置缺少必需字段: {field_group}")
                        return False
            
            # 验证IP地址格式（支持IPv4、IPv6和UDP6）
            if target_ip:
                # UDP6格式：udp6:[IPv6]
                if target_ip.startswith("udp6:[") and target_ip.endswith("]"):
                    # 简单验证UDP6格式是否合理
                    start = target_ip.find("[") + 1
                    end = target_ip.rfind("]")
                    if start <= 0 or end <= start:
                        return False
                    ipv6_part = target_ip[start:end]
                    if not ipv6_part or ":" not in ipv6_part:
                        return False
                # 纯IPv6格式
                elif ":" in target_ip and "." not in target_ip:
                    # 简单验证IPv6格式
                    if len(target_ip) < 3 or target_ip.count(":") < 2:
                        return False
                # IPv4格式（原逻辑）
                else:
                    ip_parts = target_ip.split(".")
                    if len(ip_parts) != 4:
                        return False
                    for part in ip_parts:
                        if not part.isdigit() or not 0 <= int(part) <= 255:
                            return False
            
            # 验证端口范围
            if not isinstance(target_port, int) or not 1 <= target_port <= 65535:
                return False
            
            return True
            
        except Exception:
            return False
    
    def _process_device_config(self, device: Dict[str, Any], device_file: Path) -> tuple[Dict[str, Any], str, Path]:
        """
        处理设备配置，包括字段标准化、sn生成和原子性文件重命名
        v1.1.2: 修复并发竞态条件，确保配置处理的原子性
        
        Args:
            device: 原始设备配置
            device_file: 配置文件路径
            
        Returns:
            (处理后的设备配置, SN, 最终文件路径)
        """
        # v1.1.2: 整个配置处理过程在锁内完成，确保原子性
        processed = device.copy()
        
        # 1. 字段名称标准化
        self._normalize_field_names(processed)
        
        # 2. 自动生成sn
        sn = self._auto_generate_sn(processed)
        
        # 3. 清理无用字段（包括可能存在的sn字段）
        self._cleanup_unused_fields(processed)
        
        # 4. v1.1.2: 原子性文件重命名（在设置sn之前完成）
        final_file_path = self._atomic_rename_config_file(device_file, sn)
        
        # 5. 设置动态sn（确保与最终文件路径一致）
        processed["sn"] = sn
        
        return processed, sn, final_file_path
    
    def _normalize_field_names(self, device: Dict[str, Any]) -> None:
        """标准化字段名称"""
        # ip -> target_ip
        if "ip" in device and "target_ip" not in device:
            device["target_ip"] = device.pop("ip")
        
        # port -> target_port  
        if "port" in device and "target_port" not in device:
            device["target_port"] = device.pop("port")
        
        # device_name -> name
        if "device_name" in device and "name" not in device:
            device["name"] = device.pop("device_name")
        
        # type -> type
        if "type" in device and "type" not in device:
            device["type"] = device.pop("type")
    
    def _auto_generate_sn(self, device: Dict[str, Any]) -> str:
        """
        自动生成sn
        
        Returns:
            生成的SN字符串
        """
        target_ip = device.get("target_ip", "")
        name = device.get("name", "")
        device_type = device.get("type", "other")
        
        # v1.1.0: 新增ifindex支持，用于区分同一设备的不同端口
        ifindex = device.get("ifindex")
        ifindex_str = ""
        
        if ifindex is not None:
            if isinstance(ifindex, list):
                # 如果是数组，使用第一个元素（主要端口）
                ifindex_str = str(ifindex[0]) if ifindex else ""
            else:
                # 如果是单个值，直接转换
                ifindex_str = str(ifindex)
        
        if target_ip and name:
            try:
                sn = generate_sn(target_ip, name, device_type, ifindex_str)
                self.logger.info(f"自动生成SN: {sn} (设备: {name}, ifindex: {ifindex_str})")
                return sn
            except Exception as e:
                self.logger.warning(f"SN生成失败: {e}, 设备: {name}")
                # 生成失败时使用IP+ifindex作为后备方案
                backup_sn = f"AUTO_{target_ip.replace('.', '_')}_{ifindex_str}" if ifindex_str else f"AUTO_{target_ip.replace('.', '_')}"
                return backup_sn
        
        return ""
    
    def _cleanup_unused_fields(self, device: Dict[str, Any]) -> None:
        """清理无用字段"""
        unused_fields = ["update_time", "regist_time", "user", "sn"]  # sn不应该在配置文件中
        for field in unused_fields:
            if field in device:
                device.pop(field)
                self.logger.debug(f"清理无用字段: {field}")
    
    def _atomic_rename_config_file(self, device_file: Path, sn: str) -> Path:
        """
        v1.1.2: 原子性重命名配置文件，解决并发竞态条件
        确保文件重命名和监控状态更新的原子性
        
        Args:
            device_file: 当前配置文件路径
            sn: 生成的SN
            
        Returns:
            重命名后的文件路径（如果有重命名）或原路径
        """
        expected_filename = f"{sn}.json"
        current_filename = device_file.name
        
        # 如果文件名已经符合标准，无需重命名
        if current_filename == expected_filename:
            return device_file
        
        # 需要重命名
        new_file_path = device_file.parent / expected_filename
        
        try:
            # 检查目标文件是否已存在
            if new_file_path.exists():
                self.logger.warning(f"⚠️  目标配置文件已存在，跳过重命名: {expected_filename}")
                return device_file
            
            # v1.1.2: 原子性操作 - 先保存旧的监控信息，再执行重命名
            old_mtime = self._last_modified.get(str(device_file))
            
            # 执行文件系统重命名（通常是原子的）
            device_file.rename(new_file_path)
            
            # 原子性更新监控记录
            if old_mtime is not None:
                self._last_modified[str(new_file_path)] = old_mtime
                if str(device_file) in self._last_modified:
                    del self._last_modified[str(device_file)]
            
            self.logger.info(f"✅ 原子性重命名成功: {current_filename} -> {expected_filename}")
            return new_file_path
            
        except Exception as e:
            self.logger.error(f"❌ 原子性重命名失败: {e} (文件: {current_filename})")
            return device_file
    
    def _schedule_delayed_rename(self, device_file: Path, sn: str) -> None:
        """
        v1.1.2: 调度延迟重命名，避免在采集敏感期执行
        
        Args:
            device_file: 需要重命名的文件
            sn: 目标SN
        """
        rename_task = {
            'source_path': device_file,
            'target_sn': sn,
            'scheduled_time': time.time()
        }
        
        self._pending_renames.append(rename_task)
        self.logger.info(f"📅 调度延迟重命名: {device_file.name} -> {sn}.json")
    
    def _execute_pending_renames(self) -> None:
        """
        v1.1.2: 执行待处理的文件重命名任务
        在非采集敏感期执行的安全重命名操作
        """
        if not self._pending_renames:
            return
        
        executed_count = 0
        failed_renames = []
        
        for rename_task in self._pending_renames[:]:
            source_path = rename_task['source_path']
            target_sn = rename_task['target_sn']
            
            try:
                if source_path.exists():
                    final_path = self._atomic_rename_config_file(source_path, target_sn)
                    if final_path != source_path:
                        executed_count += 1
                        self.logger.info(f"✅ 延迟重命名执行成功: {source_path.name} -> {final_path.name}")
                    else:
                        self.logger.warning(f"⚠️  延迟重命名跳过: {source_path.name}")
                else:
                    self.logger.warning(f"⚠️  延迟重命名目标文件不存在: {source_path}")
                    
                # 从队列中移除已处理的任务
                self._pending_renames.remove(rename_task)
                
            except Exception as e:
                self.logger.error(f"❌ 延迟重命名失败: {e} (文件: {source_path})")
                failed_renames.append(rename_task)
        
        # 更新待处理队列（只保留失败的任务）
        self._pending_renames = failed_renames
        
        if executed_count > 0:
            self.logger.info(f"📝 批量延迟重命名完成: {executed_count}个文件，失败: {len(failed_renames)}个")
    
    def start_monitoring(self):
        """启动配置文件监控"""
        if self._monitor_thread and self._monitor_thread.is_alive():
            return
        
        self._stop_monitoring = False
        self._monitor_thread = threading.Thread(target=self._monitor_loop, daemon=True)
        self._monitor_thread.start()
        self.logger.info(f"开始监控配置文件变更 (检查间隔: {self.check_interval}秒)")
    
    def stop_monitoring(self):
        """停止配置文件监控"""
        self._stop_monitoring = True
        if self._monitor_thread:
            self._monitor_thread.join(timeout=5)
        self.logger.info("停止配置文件监控")
    
    def _monitor_loop(self):
        """
        v1.1.2: 智能监控循环，避免在采集敏感期进行配置变更
        解决并发竞态条件问题
        """
        while not self._stop_monitoring:
            try:
                # v1.1.2: 检测是否处于采集敏感期（每分钟前后5秒）
                now = datetime.now()
                seconds = now.second
                is_collection_sensitive = (seconds <= 5) or (seconds >= 55)
                
                if is_collection_sensitive:
                    self.logger.debug(f"⏸️  采集敏感期，延迟配置检查 (秒: {seconds})")
                    time.sleep(2)  # 短暂等待
                    continue
                
                # 执行待处理的文件重命名（在非敏感期）
                if self._pending_renames:
                    self.logger.debug("📋 执行待处理的文件重命名任务")
                    self._execute_pending_renames()
                
                # 检查文件变更
                if self._check_file_changes():
                    self.logger.info("🔄 检测到配置文件变更，开始重新加载...")
                    
                    with self._lock:
                        old_config = self._config.copy() if self._config else None
                        
                        if self._load_config():
                            self.logger.info("✅ 配置热更新成功")
                            
                            # 触发配置变更回调
                            if self.on_config_change:
                                try:
                                    self.on_config_change(old_config, self._config)
                                except Exception as e:
                                    self.logger.error(f"❌ 配置变更回调执行失败: {e}")
                        else:
                            self.logger.error("❌ 配置热更新失败，保持原有配置")
                
                time.sleep(self.check_interval)
                
            except Exception as e:
                self.logger.error(f"❌ 配置监控异常: {e}")
                time.sleep(self.check_interval)
    
    def _check_file_changes(self) -> bool:
        """检查文件是否有变更"""
        try:
            if self._config_mode == "multi":
                return self._check_multi_file_changes()
            else:
                return self._check_single_file_changes()
        except Exception as e:
            self.logger.error(f"文件变更检查异常: {e}")
            return False
    
    def _check_single_file_changes(self) -> bool:
        """检查单文件变更"""
        if not self.config_path.exists():
            return False
        
        current_mtime = self.config_path.stat().st_mtime
        last_mtime = self._last_modified.get(str(self.config_path), 0)
        
        return current_mtime > last_mtime
    
    def _check_multi_file_changes(self) -> bool:
        """检查多文件变更"""
        if not self.device_config_dir.exists():
            return False
        
        # 检查现有文件的修改时间，排除主配置文件
        main_config_name = Path(self.config_path).name
        for device_file in self.device_config_dir.glob("*.json"):
            if device_file.name == main_config_name:
                continue
                
            current_mtime = device_file.stat().st_mtime
            last_mtime = self._last_modified.get(str(device_file), 0)
            
            if current_mtime > last_mtime:
                return True
        
        # 检查是否有新文件或删除的文件
        current_files = set(str(f) for f in self.device_config_dir.glob("*.json") if f.name != main_config_name)
        tracked_files = set(f for f in self._last_modified.keys() if Path(f).name != main_config_name)
        
        return current_files != tracked_files
    
    def load(self) -> Optional[Dict[str, Any]]:
        """获取当前配置（深拷贝，避免外部修改）"""
        with self._lock:
            if self._config is None:
                return None
            # v1.1.2: 返回深拷贝，避免外部修改影响内部状态
            import copy
            return copy.deepcopy(self._config)
    
    def get_stable_hosts(self) -> List[Dict[str, Any]]:
        """
        v1.1.2: 获取稳定的主机配置（专用于采集，避免并发竞态条件）
        
        Returns:
            稳定的设备配置列表，确保采集期间不会变化
        """
        return copy.deepcopy(self.get_runtime_snapshot().hosts)

    def get_runtime_snapshot(self) -> RuntimeSnapshot:
        """
        构建单周期运行时快照，保证hosts和SNMP全局参数来自同一份稳定配置。

        Returns:
            RuntimeSnapshot: 不可变的运行时配置快照
        """
        with self._lock:
            config = self._stable_config if self._stable_config is not None else self._config
            if config is None:
                return RuntimeSnapshot(
                    version=self._config_version,
                    hosts=[],
                    snmp={},
                    recovery={},
                    logging={},
                )

            snmp_section = copy.deepcopy(config.get("snmp", {}))
            recovery_section = copy.deepcopy(config.get("recovery", {}))
            logging_section = copy.deepcopy(config.get("logging", {}))

            return RuntimeSnapshot(
                version=self._config_version,
                hosts=copy.deepcopy(snmp_section.get("hosts", [])),
                snmp={
                    "timeout": snmp_section.get("timeout", 2),
                    "retries": snmp_section.get("retries", 1),
                    "max_workers": snmp_section.get("max_workers", 10),
                    "collect_timeout": snmp_section.get("collect_timeout", 45),
                },
                recovery=recovery_section,
                logging=logging_section,
            )
    
    def commit_config_changes(self) -> bool:
        """
        v1.1.2: 提交配置变更到稳定版本
        只有在配置完全加载和处理完成后才提交到稳定版本
        
        Returns:
            是否成功提交
        """
        with self._lock:
            if self._config is None:
                return False
            
            import copy
            self._stable_config = copy.deepcopy(self._config)
            self._config_version += 1
            
            self.logger.info(f"📋 配置版本提交成功: v{self._config_version} (设备数: {len(self.get_stable_hosts())})")
            return True
    
    def get(self, key: str, default=None):
        """获取配置值"""
        config = self.load()
        if config is None:
            return default
        return config.get(key, default)
    
    def get_hosts(self) -> List[Dict[str, Any]]:
        """获取主机列表"""
        config = self.load()
        if config is None:
            return []
        return config.get("snmp", {}).get("hosts", [])
    
    def get_snmp_global(self, key: str, default=None):
        """获取SNMP全局配置"""
        return self.get_runtime_snapshot().snmp.get(key, default)
    
    def reload(self) -> bool:
        """手动重新加载配置"""
        return self._load_config()
    
    def get_config_info(self) -> Dict[str, Any]:
        """获取配置信息"""
        with self._lock:
            return {
                "mode": self._config_mode,
                "config_path": str(self.config_path),
                "device_config_dir": str(self.device_config_dir),
                "check_interval": self.check_interval,
                "monitoring": self._monitor_thread is not None and self._monitor_thread.is_alive(),
                "last_modified": self._last_modified.copy(),
                "hosts_count": len(self.get_hosts()),
                # v1.1.2: 新增稳定配置相关信息
                "stable_hosts_count": len(self.get_stable_hosts()),
                "config_version": self._config_version,
                "pending_renames": len(self._pending_renames)
            }
