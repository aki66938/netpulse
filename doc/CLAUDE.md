# CLAUDE.md

本文件为 Claude Code (claude.ai/code) 在此代码仓库中工作时提供指导。

## 项目概述

NetPulse 是一个基于 Python 3.8+ 的 SNMP 网络设备数据采集系统。它通过 SNMP 协议从网络设备采集流量数据，处理数据并进行溢出处理，输出 5 分钟聚合结果。这是从旧版采集器重构而来的版本，适配 Python 3 环境并改进了算法和异常处理机制。

**v1.0.2 重要更新**: 引入配置热更新功能，采用JSON格式配置文件，支持多文件模式。

## 关键命令

### 运行应用程序
- `python3 -m src.main` - 正常启动（等待到下一分钟边界开始）
- `python3 -m src.main --immediate` 或 `python3 -m src.main --now` - 立即开始采集
- `python3 -m src.main --help` - 显示帮助信息

### 依赖安装
- 无需外部依赖（v1.0.2移除PyYAML依赖）

### 日志监控
- `tail -f log/netpulse_stat.log` - 监控实时采集日志
- `tail -f log/cloud_5m/$(date +%Y%m%d).log` - 监控 5 分钟聚合数据输出

## 系统架构

### 核心组件

**主应用程序 (`src/main.py:33`)**
- 程序入口，实现 60 秒采集周期和 5 分钟聚合窗口
- 处理时间对齐到分钟边界
- 管理采集状态和跨采集周期的差值累积
- 命令行参数解析，支持不同启动模式
- **v1.0.1**: 多线程并发采集，单设备故障不影响其他设备

**配置管理 (`src/config/hot_loader.py` + `src/config/env_loader.py`)**
- 基于 JSON 的配置文件加载，支持热更新
- TOML 格式的环境配置文件（settings.toml）
- 支持多文件模式（./conf/*.json）和单文件模式
- 支持多个 SNMP 主机的独立设置
- 全局 SNMP 超时/重试参数

**SNMP 客户端 (`src/collector/snmp/snmp_client.py:13`)**
- 系统 `snmpget` 命令的封装器
- 支持 64 位（ifHCInOctets/ifHCOutOctets）和 32 位回退 OID
- 模式感知采集（交换机 vs 服务器），使用不同的 OID 映射
- 每台设备支持多接口采集
- **v1.0.1**: 线程安全设计，支持并发调用

**数据处理 (`src/collector/snmp/algorithm.py`)**
- `SnmpSample` 类用于带时间戳的 SNMP 数据
- `calc_diff()` 函数处理 32 位计数器的溢出/回绕
- 严格的 60 秒间隔验证 - 仅对精确 60 秒间隔累积差值
- 100GB 阈值保护，防止异常值

**日志系统 (`src/collector/snmp/log.py`)**
- 结构化日志输出到控制台和文件
- `write_last_info()` - 每台设备的当前采集状态
- `write_5min_info()` - JSON 格式的 5 分钟聚合数据输出

### 数据流程

1. **采集周期**: 每 60 秒一次，对齐到分钟边界
2. **SNMP 轮询**: 采集 ifHCInOctets/ifHCOutOctets（首选 64 位，32 位回退）
3. **差值计算**: 计算字节差值并处理溢出
4. **累积**: 仅对精确 60 秒间隔累积差值（严格时间验证）
5. **5 分钟窗口**: 在 :00 和 :05 分钟标记时输出聚合数据并重置计数器
6. **输出格式**: JSON 格式，包含 service_size（入向）和 cache_size（出向）总计

### 配置结构

**环境配置 (`settings.toml`)**:
```toml
[paths]
device_config_dir = "./conf"                   # 多设备配置目录

[monitoring]
check_interval = 5                             # 配置检查间隔（秒）
enable_hot_reload = true                       # 是否启用热更新

[snmp]
max_workers = 10                               # 最大并发线程数
collect_timeout = 45                           # 单次采集总超时时间（秒）
```

**设备配置 (`./conf/DEVICE_SN.json`)**:
```json
{
  "name": "device-name",
  "ip": "x.x.x.x",
  "port": 161,
  "ifindex": [接口索引列表],
  "community": "snmp-community",
  "mode": "switch" | "server",
  "sn": "device-serial",
  "type": "main"
}
```

### 时间处理

- 采集发生在分钟边界（XX:XX:00）
- 5 分钟窗口在 :00 和 :05 分钟触发
- 窗口时间戳使用 5 分钟周期的开始时间（例如，16:10-16:15 窗口使用 16:10）
- 严格的 60 秒间隔验证防止时间偏移数据的累积

### 错误处理

- SNMP 超时会被记录但不会停止采集
- 计数器溢出通过回绕计算处理
- 超过 100GB 阈值的值会被拒绝为异常值
- 缺失的接口数据按端口优雅处理

## 依赖要求

- Python 3.8+
- 无外部Python依赖（v1.0.2移除PyYAML）
- 系统 `snmpget` 命令（net-snmp 包）
- 访问目标 SNMP 设备的网络权限

## 日志输出位置

- `log/netpulse_stat.log` - 应用程序运行日志
- `log/cloud_5m/YYYYMMDD.log` - 每日 5 分钟聚合数据
- `log/last_info_<sn>` - 每台设备的当前状态
