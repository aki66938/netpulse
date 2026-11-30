import os
import signal
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta
from pathlib import Path
from typing import Dict, Optional, Tuple

from src.adapters.cli_snmp_transport import CliSnmpTransport
from src.adapters.file_aggregate_sink import FileAggregateSink
from src.adapters.file_state_store import FileStateStore
from src.adapters.multi_aggregate_sink import MultiAggregateSink
from src.adapters.postgres_aggregate_sink import PostgresAggregateSink
from src.collector.snmp.algorithm import MAX_64, SnmpSample, detect_counter_overflow, handle_counter_overflow
from src.collector.snmp.log import get_logger
from src.config.env_loader import env
from src.config.hot_loader import ConfigHotLoader
from src.domain.data_quality import DataQualityTracker
from src.domain.window_traffic import WindowTrafficTracker
from src.runtime.scheduler import MinuteBoundaryScheduler
from src.services.collection_service import CollectionService


class CollectorApp:
    def __init__(
        self,
        config: ConfigHotLoader,
        scheduler: MinuteBoundaryScheduler,
        state_store: FileStateStore,
        aggregate_sink: FileAggregateSink,
        data_quality_tracker: DataQualityTracker,
        window_traffic_tracker: WindowTrafficTracker,
    ):
        self.config = config
        self.scheduler = scheduler
        self.state_store = state_store
        self.aggregate_sink = aggregate_sink
        self.data_quality_tracker = data_quality_tracker
        self.window_traffic_tracker = window_traffic_tracker
        self.log = get_logger("main", log_file=env.get_stat_log_file())
        self.state = {}
        self.system_info_cache = {}

    def _signal_handler(self, signum, frame):
        print(f"\n收到信号 {signum}，正在优雅退出...")
        if self.config:
            self.config.stop_monitoring()
            print("配置监控已停止")
        sys.exit(0)

    def on_config_change(self, old_config, new_config):
        log = get_logger("config", log_file=env.get_stat_log_file())

        if old_config is None:
            log.info("初始配置加载完成")
            return

        old_hosts = old_config.get("snmp", {}).get("hosts", [])
        new_hosts = new_config.get("snmp", {}).get("hosts", [])

        log.info(f"配置变更检测: 设备数量 {len(old_hosts)} -> {len(new_hosts)}")

        old_sns = {host.get("sn") for host in old_hosts}
        new_sns = {host.get("sn") for host in new_hosts}

        added_devices = new_sns - old_sns
        removed_devices = old_sns - new_sns

        if added_devices:
            log.info(f"新增设备: {list(added_devices)}")

        if removed_devices:
            log.info(f"移除设备: {list(removed_devices)}")

        old_timeout = old_config.get("snmp", {}).get("timeout", 2)
        new_timeout = new_config.get("snmp", {}).get("timeout", 2)
        if old_timeout != new_timeout:
            log.info(f"SNMP超时变更: {old_timeout} -> {new_timeout}秒")

        old_retries = old_config.get("snmp", {}).get("retries", 1)
        new_retries = new_config.get("snmp", {}).get("retries", 1)
        if old_retries != new_retries:
            log.info(f"SNMP重试次数变更: {old_retries} -> {new_retries}")

    def _init_diff_size(self, device):
        ifindexes = device.get("ifindex")
        if isinstance(ifindexes, (int, str)):
            ifindexes = [str(ifindexes)]
        elif isinstance(ifindexes, list):
            ifindexes = [str(idx) for idx in ifindexes]
        else:
            ifindexes = []

        diff_service, diff_cache = ({}, {})
        for idx in ifindexes:
            diff_service[idx] = 0
            diff_cache[idx] = 0

        return diff_service, diff_cache

    def _collect_device_data(
        self,
        device: Dict,
        timeout: int,
        retries: int,
        collect_time: datetime,
    ) -> Tuple[str, Optional[SnmpSample], Dict]:
        sn = str(device.get("sn") or device.get("name"))
        transport = CliSnmpTransport(timeout=timeout, retries=retries)
        service = CollectionService(transport, log_file=env.get_stat_log_file())
        curr_sample, metadata = service.collect_device(device, collect_time, self.system_info_cache)
        return sn, curr_sample, metadata

    def _process_collection_results(self, collect_results: Dict, collect_time: datetime):
        for sn, result in collect_results.items():
            curr_sample = result["sample"]
            device = result["device"]
            logger = result["logger"]

            diff_service, diff_cache = self._init_diff_size(device)
            last_info = self.state_store.read(sn)

            if last_info:
                last_dt = datetime.strptime(last_info["last_dt"], "%Y-%m-%d %H:%M:%S")
                time_diff_seconds = int((collect_time - last_dt).total_seconds())

                logger.info(f"时间检查: last_dt={last_dt}, collect_time={collect_time}, diff={time_diff_seconds}秒")

                max_normal_interval = env.get("recovery", "max_normal_interval", 180)
                max_recovery_interval = env.get("recovery", "max_recovery_interval", 600)
                max_reset_interval = env.get("recovery", "max_reset_interval", 600)
                enable_last_info_reset = env.get("recovery", "enable_last_info_reset", True)

                if enable_last_info_reset and time_diff_seconds > max_reset_interval:
                    logger.warning(
                        f"检测到故障超时({time_diff_seconds}秒 > {max_reset_interval}秒)，重置设备{sn}的last_info，重新开始采集"
                    )
                    last_info_file = os.path.join(env.get("logging", "log_dir", "./log"), f"last_info_{sn}")
                    if os.path.exists(last_info_file):
                        os.remove(last_info_file)
                    last_info = None

                should_process = False
                if last_info:
                    if 30 <= time_diff_seconds <= max_normal_interval:
                        should_process = True
                    elif max_normal_interval < time_diff_seconds <= max_recovery_interval:
                        current_service, current_cache = self.window_traffic_tracker.get_window_total(sn)
                        is_recovery_situation = current_service == 0 and current_cache == 0
                        if is_recovery_situation:
                            logger.info(f"检测到跨窗口恢复采集: 时间间隔{time_diff_seconds}秒，允许恢复处理")
                            should_process = True

                if should_process:
                    for idx in curr_sample.in_octets.keys():
                        idx_str = str(idx)
                        if last_info.get("last_service", {}).get(idx_str) is not None:
                            current_in = curr_sample.in_octets.get(idx, 0)
                            current_out = curr_sample.out_octets.get(idx, 0)
                            last_in = last_info["last_service"].get(idx_str, 0)
                            last_out = last_info["last_cache"].get(idx_str, 0)

                            raw_diff_in = handle_counter_overflow(current_in, last_in, MAX_64)
                            raw_diff_out = handle_counter_overflow(current_out, last_out, MAX_64)

                            if detect_counter_overflow(current_in, last_in, MAX_64):
                                logger.info(
                                    f"端口{idx} 检测到IN计数器溢出: current_in={current_in}, last_in={last_in}, 修复后差值={raw_diff_in}"
                                )

                            if detect_counter_overflow(current_out, last_out, MAX_64):
                                logger.info(
                                    f"端口{idx} 检测到OUT计数器溢出: current_out={current_out}, last_out={last_out}, 修复后差值={raw_diff_out}"
                                )

                            time_weight = time_diff_seconds / 60.0
                            minute_diff_in = int(raw_diff_in / time_weight) if time_weight > 0 else raw_diff_in
                            minute_diff_out = int(raw_diff_out / time_weight) if time_weight > 0 else raw_diff_out

                            self.window_traffic_tracker.add_minute_traffic(sn, idx_str, minute_diff_in)
                            self.window_traffic_tracker.add_minute_traffic(sn, f"{idx_str}_cache", minute_diff_out)

                            diff_service[idx_str] = minute_diff_in
                            diff_cache[idx_str] = minute_diff_out

                            logger.info(
                                f"端口{idx} 流量计算: raw_diff_in={raw_diff_in}, raw_diff_out={raw_diff_out}, "
                                f"minute_diff_in={minute_diff_in}, minute_diff_out={minute_diff_out}"
                            )

                    logger.info(f"有效的时间间隔({time_diff_seconds}秒)，完成流量差值计算")
                elif last_info:
                    logger.warning(f"时间间隔异常({time_diff_seconds}秒)，跳过本次计算")

            if not last_info:
                is_reset = "max_reset_interval" in locals() and "time_diff_seconds" in locals() and time_diff_seconds > max_reset_interval
                logger.info(f"首次采集设备{sn}（{'重置后重新开始' if is_reset else '新设备'}），diff保持为0")

            last_dt_str = collect_time.strftime("%Y-%m-%d %H:%M:%S")
            last_info_new = {
                "sn": sn,
                "last_service": curr_sample.in_octets,
                "last_cache": curr_sample.out_octets,
                "last_dt": last_dt_str,
            }
            self.state_store.write(sn, last_info_new)
            logger.info("写入last_info，保持计数器连续性")
            self.state[sn] = curr_sample

    def _process_five_min_window(self, collect_time: datetime):
        minute_str = str(collect_time.minute)
        if not (minute_str.endswith("0") or minute_str.endswith("5")):
            return

        self.log.info(f"到达5分钟窗口边界: {collect_time}")
        dt_5m = collect_time - timedelta(minutes=5)
        self.log.info(f"5分钟窗口时间: 采集触发时间={collect_time}, 窗口开始时间={dt_5m}")

        five_min_data = []
        stable_hosts = self.config.get_stable_hosts()
        for device in stable_hosts:
            sn = device.get("sn") or device.get("name")
            device_name = device.get("name")
            en_type = device.get("type")

            service_size, cache_size = self.window_traffic_tracker.get_window_total(sn)
            self.log.info(f"[{sn}] 5分钟窗口流量: service_size={service_size}, cache_size={cache_size}")

            sys_name = None
            target_ip = device.get("target_ip") or device.get("ip")
            if sn in self.system_info_cache:
                sys_info = self.system_info_cache[sn]
                sys_name = sys_info.get("sys_name")

            missing_point = self.data_quality_tracker.generate_missing_point_field(sn, dt_5m)
            repair_result = self.data_quality_tracker.calculate_data_repair(sn, dt_5m, service_size, cache_size)

            final_service_size = repair_result["repaired_service_size"]
            final_cache_size = repair_result["repaired_cache_size"]

            if missing_point:
                self.log.info(f"[{sn}] 检测到数据丢失: missing_point='{missing_point}' (丢失第{missing_point}分钟点)")
                failure_analysis = repair_result["failure_analysis"]
                self.log.info(f"[{sn}] 失败模式分析: {failure_analysis['description']}, 置信度: {failure_analysis['confidence']}")

                if failure_analysis["is_likely_device_fault"]:
                    self.log.warning(f"[{sn}] 识别为疑似设备故障 (连续失败{failure_analysis['max_consecutive']}个点)")
                else:
                    self.log.info(f"[{sn}] 识别为网络丢包 (分散失败模式)")

                if repair_result["should_repair"]:
                    self.log.info(f"[{sn}] 执行数据修复: {repair_result['repair_method']}")
                    self.log.info(
                        f"[{sn}] 修复前: service={repair_result['original_service_size']}, cache={repair_result['original_cache_size']}"
                    )
                    self.log.info(f"[{sn}] 修复后: service={final_service_size}, cache={final_cache_size}")
                    self.log.info(
                        f"[{sn}] 修复增益: service=+{final_service_size - repair_result['original_service_size']}, "
                        f"cache=+{final_cache_size - repair_result['original_cache_size']}"
                    )
                else:
                    self.log.warning(f"[{sn}] 跳过修复: {repair_result['repair_method']}")
                    self.log.info(f"[{sn}] 保持原始数据: service={final_service_size}, cache={final_cache_size}")

            five_min_info = {
                "service_size": final_service_size,
                "cache_size": final_cache_size,
                "type": en_type,
                "sn": sn,
                "device_name": device_name,
                "create_time": dt_5m.strftime("%Y-%m-%d %H:%M:%S"),
                "sys_name": sys_name,
                "target_ip": target_ip,
                "missing_point": missing_point,
            }
            five_min_data.append(five_min_info)
            self.log.info(f"5min_info: {five_min_info}")

        self.aggregate_sink.write(five_min_data)
        self.log.info(f"已写入{len(five_min_data)}条5分钟聚合数据")

        for device in stable_hosts:
            sn = device.get("sn") or device.get("name")
            self.window_traffic_tracker.reset_window_traffic(sn)
            if sn in self.state:
                self.log.info(f"[{sn}] 5分钟窗口完成，保持计数器连续性，重置窗口累积值")

    def run_forever(self, immediate_start: bool = False):
        signal.signal(signal.SIGINT, self._signal_handler)
        signal.signal(signal.SIGTERM, self._signal_handler)

        env.sync_version()
        current_version = env.get_version()
        self.config.start_monitoring()

        start_time = datetime.now()
        config_info = self.config.get_config_info()
        self.log.info(f"NetPulse v{current_version} 启动 (热更新版本 - v1.1.2 并发修复版)")
        self.log.info(f"并发采集模式: 最大{env.get_max_workers()}个线程, 采集超时{env.get_collect_timeout()}秒")
        self.log.info(f"配置模式: {config_info['mode']}")
        self.log.info(f"配置路径: {config_info['config_path']}")
        if config_info["mode"] == "multi":
            self.log.info(f"设备配置目录: {config_info['device_config_dir']}")
        self.log.info(f"配置监控: {'已启用' if config_info['monitoring'] else '已禁用'}")
        self.log.info(f"启动时间: {start_time.strftime('%Y-%m-%d %H:%M:%S')}")
        self.log.info(
            f"配置的设备数量: {config_info['hosts_count']} (稳定: {config_info['stable_hosts_count']}, v{config_info['config_version']})"
        )

        if config_info.get("pending_renames", 0) > 0:
            self.log.info(f"📋 待处理文件重命名: {config_info['pending_renames']}个")

        if immediate_start:
            self.log.info("检测到立即启动参数，跳过时间对齐")

        first_cycle = immediate_start
        while True:
            self.scheduler.wait_for_next_cycle(self.log, immediate_start=first_cycle)
            first_cycle = False

            now_after_wait = datetime.now()
            collect_time = self.scheduler.normalize_collect_time(now_after_wait)
            self.log.info(f"开始数据采集: {collect_time}")

            snapshot = self.config.get_runtime_snapshot()
            hosts = snapshot.hosts
            timeout = snapshot.snmp.get("timeout", 2)
            retries = snapshot.snmp.get("retries", 1)

            config_info = self.config.get_config_info()
            if config_info["hosts_count"] != config_info["stable_hosts_count"]:
                self.log.info(
                    f"📋 使用稳定配置: {config_info['stable_hosts_count']}个设备 (最新配置: {config_info['hosts_count']}个, v{config_info['config_version']})"
                )

            if not hosts:
                self.log.warning("当前没有可采集设备，跳过本周期")
                continue

            self.log.info(f"开始并发采集 {len(hosts)} 个设备")
            collect_results = {}
            failed_devices = []

            with ThreadPoolExecutor(max_workers=min(env.get_max_workers(), len(hosts))) as executor:
                future_to_device = {
                    executor.submit(self._collect_device_data, device, timeout, retries, collect_time): device
                    for device in hosts
                }

                try:
                    for future in as_completed(future_to_device, timeout=env.get_collect_timeout()):
                        sn, curr_sample, metadata = future.result()
                        if metadata["success"]:
                            collect_results[sn] = {
                                "sample": curr_sample,
                                "device": metadata["device"],
                                "logger": metadata["logger"],
                            }

                            if metadata.get("system_info"):
                                self.system_info_cache[sn] = metadata["system_info"]

                            self.log.info(f"✅ [{sn}] 采集成功")
                        else:
                            failed_devices.append(sn)
                            self.log.error(f"❌ [{sn}] 采集失败: {metadata.get('error', 'Unknown')}")
                except Exception as e:
                    self.log.error(f"并发采集异常: {e}")
                    for future in future_to_device:
                        future.cancel()

            self.log.info(f"并发采集完成: 成功{len(collect_results)}个, 失败{len(failed_devices)}个")

            for device in hosts:
                sn = device.get("sn") or device.get("name")
                success = sn in collect_results
                self.data_quality_tracker.track_collection_result(sn, collect_time, success)

            self._process_collection_results(collect_results, collect_time)
            self._process_five_min_window(collect_time)


def build_app() -> CollectorApp:
    config = ConfigHotLoader(
        config_path=env.get_config_path(),
        device_config_dir=env.get_device_config_dir(),
        check_interval=env.get_check_interval(),
        on_config_change=None,
    )
    file_sink = FileAggregateSink(Path(env.get_log_dir()) / env.get("logging", "cloud_5m_dir", "cloud_5m"))
    aggregate_sink = file_sink

    if env.get("postgres", "enabled", False):
        aggregate_sink = MultiAggregateSink(
            [
                file_sink,
                PostgresAggregateSink(config=env.get_section("postgres")),
            ]
        )

    app = CollectorApp(
        config=config,
        scheduler=MinuteBoundaryScheduler(),
        state_store=FileStateStore(Path(env.get_log_dir())),
        aggregate_sink=aggregate_sink,
        data_quality_tracker=DataQualityTracker(repair_config=env.get_section("data_repair")),
        window_traffic_tracker=WindowTrafficTracker(),
    )
    config.on_config_change = app.on_config_change
    return app
