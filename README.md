# NetPulse

[![Version](https://img.shields.io/badge/version-v1.1.9-blue.svg)](CHANGELOG.md)
[![Python](https://img.shields.io/badge/python-3.8+-green.svg)](https://python.org)
[![License](https://img.shields.io/badge/license-MIT-red.svg)](LICENSE)

NetPulse 是一个智能化、高性能的 SNMP 网络设备数据采集系统，专为企业级生产环境设计，提供开箱即用的配置体验和工业级稳定性。

> **示例数据说明**：本仓库中的 IP 地址、设备名称、设备序列号、域名、账号口令均为占位示例（IP 使用 RFC 5737 / RFC 3849 文档专用地址段），不代表任何真实环境；部署时请替换为你自己的配置，并通过环境变量（`NETPULSE_SSH_PASS`、`NETPULSE_DB_PASS` 等）提供口令，不要提交真实凭据。

## ✨ 核心特性

### 🎯 智能配置管理
- **零学习成本**: 配置文件可任意命名，程序自动处理和标准化
- **SN自动生成**: 智能识别设备信息，自动生成唯一序列号（文档中的 SN 均为虚构占位值，只体现格式）
- **热更新支持**: 运行时无重启配置变更，5秒自动检测
- **多文件模式**: 按设备独立管理，配置清晰易维护

### ⚡ 高性能采集
- **多线程并发**: 支持多设备并行采集，线性性能扩展
- **故障隔离**: 单设备异常不影响整体采集任务
- **精准时间对齐**: 严格60秒采集周期，分钟边界同步
- **智能协议**: 专注64位计数器，对齐旧架构

### 🔧 企业级特性
- **零外部依赖**: 基于Python内置库，部署简单
- **TB级流量支持**: 简化计数器算法，数据准确可靠
- **结构化日志**: JSON格式输出，便于数据分析和监控
- **容错机制**: 网络异常自动恢复，系统稳定可靠
- **🆕 智能数据修复**: 自动识别网络丢包并修复，区分设备故障场景
- **🆕 数据质量追踪**: missing_point字段记录数据完整性状态

## 🚀 快速开始

### 方案一：下载预编译二进制文件（推荐）

根据你的操作系统下载对应的二进制文件：

```bash
# 下载项目
git clone git@github.com:example-org/netpulse.git
cd netpulse

# 运行跨平台编译脚本
./build.sh

# 使用编译后的二进制文件
./dist/netpulse-centos7-x64 --help   # CentOS 7
./dist/netpulse-rocky9-x64 --help    # Rocky Linux 9
./dist/netpulse-ubuntu20-x64 --help  # Ubuntu 20.04
```

### 方案二：从源码运行

```bash
# 克隆项目
git clone git@github.com:example-org/netpulse.git
cd netpulse

# 直接运行源码
python3 src/main.py --help
```

## 🛠️ 编译指南

### 跨平台自动编译

```bash
# 标准编译（自动检测系统并添加平台后缀）
./build.sh

# 清理所有文件后编译  
./build.sh --clean-all

# 编译但跳过测试
./build.sh --skip-test
```

### CentOS 7 特殊处理

如果在 CentOS 7 上遇到 PyInstaller 共享库问题：

```bash
# 方案1：安装开发包
yum install -y python3-devel
./build.sh

# 方案2：使用修复版脚本
./build_centos7_fix.sh
```

### 编译产物示例

| 操作系统 | 编译产物 |
|---------|---------|
| CentOS 7 | `netpulse-centos7-x64` |
| Rocky Linux 9 | `netpulse-rocky9-x64` |
| Ubuntu 20.04 | `netpulse-ubuntu20-x64` |
| RHEL 8 | `netpulse-rhel8-x64` |

## ⚙️ 配置管理

### 创建设备配置

在 `./conf/` 目录下创建设备配置文件：

```json
{
  "name": "core",
  "target_ip": "192.0.2.10",
  "target_port": 161,
  "ifindex": 48,
  "community": "public",
  "version": "2c",
  "type": "backup",
  "mode": "switch"
}
```

### PostgreSQL 双写

`netpulse` 现已支持在保留原有文件落盘的同时，将 5 分钟聚合结果写入 PostgreSQL。

特点：

- 文件输出仍然保留，兼容现有日志扫描和回滚路径
- PostgreSQL 为可选配置，默认关闭
- PostgreSQL 写入失败不会阻断文件落盘

`settings.toml` 示例：

```toml
[postgres]
enabled = true
host = "127.0.0.1"
port = 5432
database = "netpulse"
schema = "netpulse"
user = "netpulse_rw"
password = "<your-password>"
connect_timeout = 5
statement_timeout = 10
application_name = "netpulse"
```

初始化 PostgreSQL 的最小部署文件位于：

- `deploy/postgres/docker-compose.yml`
- `deploy/postgres/init/001-netpulse.sql`

### 配置文件修复工具

#### 修复重复后缀问题

```bash
# 检查配置文件问题（预览模式）
./fix_duplicate_backup.py ./conf --dry-run

# 修复配置文件
./fix_duplicate_backup.py ./conf

# 一键远程修复
./fix_remote_backup.sh
```

#### 主备节点配置转换

```bash
# 备节点 → 主节点
sed -i 's/"type": "backup"/"type": "main"/g' ./conf/*.json
sed -i 's/-backup"/-main"/g' ./conf/*.json
```

## 📊 数据输出与质量保障

### 5分钟聚合数据格式

```json
{
  "service_size": 1234567890,
  "cache_size": 987654321,
  "type": "main",
  "sn": "TJM0000000001",
  "device_name": "core",
  "create_time": "2025-08-05 17:25:00",
  "missing_point": "4",    // 新增：数据质量标识字段
  "sys_name": "core-1",
  "target_ip": "192.0.2.11"
}
```

### 🆕 智能数据修复机制

#### 自动修复场景
- **网络丢包**: 分散失败模式（如missing_point="24"）→ 高置信度修复
- **修复算法**: 基于有效采集点的平均值×5进行窗口修复
- **修复记录**: 详细修复过程记录在统计日志中

#### 智能故障识别
- **设备故障**: 连续失败模式（如missing_point="345"）→ 跳过修复
- **故障分析**: 最大连续失败长度、失败模式分析
- **决策逻辑**: 避免在设备故障时产生虚假修复数据

#### 数据质量标识
- **missing_point字段**: 记录5分钟窗口内的数据丢失情况
- **""**: 完整数据，无丢失
- **"4"**: 第4分钟采集失败
- **"24"**: 第2、4分钟采集失败（网络丢包，已修复）
- **"345"**: 第3、4、5分钟连续失败（设备故障，跳过修复）

### 修复效果示例

```bash
# 修复前数据异常
missing_point="4": 0 bytes (应该有流量但为0)
missing_point="5": 20,371,908,831 bytes (未修复，应为25.5B)

# v1.1.3修复后
missing_point="4": 28,375,000,000 bytes ✅ 修复成功
missing_point="5": 25,464,886,038 bytes ✅ 正确修复
missing_point="345": 跳过修复 ✅ 智能识别设备故障
```

## 🔍 日志分离与监控

### 统计日志 (netpulse_stat.log)
记录详细的采集过程、修复决策、故障分析：

```log
[2025-08-11 10:45:00] INFO [BJ-DEVICE-001] 检测到数据丢失: missing_point='4'
[2025-08-11 10:45:00] INFO [BJ-DEVICE-001] 失败模式分析: scattered_network_loss, 置信度: high
[2025-08-11 10:45:00] INFO [BJ-DEVICE-001] 执行数据修复: average_x5 (base_on_4_points)
[2025-08-11 10:45:00] INFO [BJ-DEVICE-001] 修复后: service=28,375,000,000, cache=6,200,000,000
```

### 5分钟聚合日志 (cloud_5m/YYYYMMDD.log)
只包含最终的业务数据，与数据库表结构一致，确保兼容性。

### 输出文件位置

- `log/netpulse_stat.log` - 应用程序运行日志（包含修复过程）
- `log/cloud_5m/YYYYMMDD.log` - 每日5分钟聚合数据（包含missing_point字段）
- `log/last_info_<sn>` - 每台设备的当前状态

## 🏗️ 部署架构

### 主备环境部署

```bash
# 1. 备节点已运行 - 复制所有组件到主节点
scp -r /usr/local/bin/netpulse root@主节点:/usr/local/bin/
scp -r /usr/local/bin/conf/ root@主节点:/usr/local/bin/
scp /etc/td-agent/td-agent.conf root@主节点:/etc/td-agent/

# 2. 调整主节点配置
./fix_duplicate_backup.py /usr/local/bin/conf  # 修复后缀
sed -i 's/"type": "backup"/"type": "main"/g' /usr/local/bin/conf/*.json

# 3. 启动服务
systemctl restart netpulse td-agent
```

### TD-Agent 数据流转

```
netpulse → 本地日志文件 → td-agent客户端 → 192.0.2.10:24224 → 云端数据库
```

## 🆕 最新更新 v1.1.9

### 🚨 故障恢复策略优化 (行业通用标准对齐)
- **简化策略**: 改为单一10分钟重置阈值，符合行业故障处理标准
- **业务需求**: 网络3分钟告警，10分钟无恢复应视为严重故障需重新开始
- **快速恢复**: 网络恢复后最多延迟1个采集周期就开始正常工作
- **配置灵活**: 所有时间阈值可在settings.toml中自定义

### ✅ 核心优化亮点
- **跨窗口恢复**: 解决网络中断跨越5分钟边界时的数据丢失问题
- **智能数据修复**: 完整的网络丢包识别和自动修复机制
- **故障容错**: 区分网络波动vs设备故障，避免虚假修复数据
- **last_info连续性**: 确保SNMP计数器状态在各种故障场景下正确更新

### 🎯 技术架构
- **WindowTrafficTracker**: 线程安全的5分钟窗口流量累积系统
- **故障恢复机制**: 180秒正常/300秒跨窗口恢复/600秒重置策略
- **数据修复算法**: 基于平均值×5的智能修复算法
- **配置热更新**: 运行时无重启配置变更支持

## 📚 文档资源

- **[BUILD.md](BUILD.md)** - 完整编译指南
- **[CONFIG_FIX.md](CONFIG_FIX.md)** - 配置修复指南
- **[CLAUDE.md](doc/CLAUDE.md)** - 开发者文档
- **[CHANGELOG.md](CHANGELOG.md)** - 版本变更记录

## 🔧 故障排除

### 编译问题
- **CentOS 7 PyInstaller 失败**: 使用 `./build_centos7_fix.sh`
- **Python 共享库缺失**: 安装 `python3-devel`
- **权限问题**: 确保脚本有执行权限 `chmod +x build.sh`

### 配置问题
- **重复后缀**: 使用 `./fix_duplicate_backup.py`
- **设备名称异常**: 检查 `name` 和 `type` 字段一致性
- **连接失败**: 验证 SNMP community 和网络连通性

### 数据异常
- **5分钟窗口数据为0**: 已在 v1.1.9 中彻底修复，现在能正确处理各种网络故障场景
- **跨窗口边界数据丢失**: 已解决，网络恢复后能立即开始正常采集
- **missing_point修复无效**: 现在能智能识别网络丢包并自动修复
- **故障恢复缓慢**: 简化为10分钟重置策略，符合行业通用标准
- **采集中断**: 查看 `log/netpulse_stat.log` 日志，包含完整的故障恢复过程

## 🤝 贡献指南

1. Fork 项目
2. 创建功能分支
3. 提交更改
4. 创建 Pull Request

## 📄 许可证

本项目采用 MIT 许可证 - 查看 [LICENSE](LICENSE) 文件了解详情

---

> **版本**: v1.1.9 | **更新**: 2025-08-12 | **作者**: NetPulse Team
