# 配置热更新功能说明

NetPulse v1.0.2 引入了完整的配置热更新解决方案，支持JSON格式配置文件和多文件模式，实现无需重启的动态配置变更。

## 🚀 主要特性

### 1. 配置格式升级
- **从 YAML 迁移到 JSON**: 简化配置语法，提升解析性能
- **完全向下兼容**: 提供转换工具，支持平滑迁移
- **去除外部依赖**: 使用Python内置JSON库，无需PyYAML

### 2. 双模式支持
- **单文件模式**: 传统的单一配置文件（`config.json`）
- **多文件模式**: 按设备序列号分离的配置文件（类似旧版采集器）

### 3. 实时热更新
- **自动监控**: 定期检查配置文件变更（默认5秒间隔）
- **即时生效**: 配置变更立即应用到下一个采集周期
- **零停机**: 无需重启程序，保持采集连续性

### 4. 增强的错误处理
- **配置验证**: 自动验证IP地址、端口范围等参数
- **错误隔离**: 配置错误不影响正常设备的采集
- **回退机制**: 配置加载失败时保持原有配置

## ⚙️ 环境配置文件

系统使用 `settings.toml` 文件管理环境配置，包括配置文件路径、监控参数等。**版本号会自动从根目录的 `VERSION` 文件读取**，无需在TOML中指定：

```toml
[paths]
# 配置文件路径设置
config_file = "config.json"                    # 单文件模式配置路径
device_config_dir = "./conf"               # 多设备配置目录

[monitoring]
# 配置监控设置
check_interval = 5                             # 配置文件检查间隔（秒）
enable_hot_reload = true                       # 是否启用热更新

[snmp]
# SNMP采集配置
max_workers = 10                               # 最大并发线程数
collect_timeout = 45                           # 单次采集总超时时间（秒）

[application]
# version = "auto"                             # 应用版本号（自动从VERSION文件读取）
collect_interval = 60                          # 采集周期（秒）
```

### 🔄 版本号自动同步

系统会自动从根目录的 `VERSION` 文件读取版本号，无需在TOML配置中指定：

- **VERSION文件**: 包含纯文本格式的版本号（如 `1.0.2`）
- **自动同步**: 每次程序启动时自动读取最新版本号
- **TOML配置**: 可以省略 `version` 参数或将其注释掉
- **优先级**: VERSION文件的版本号会覆盖TOML中的设置

**示例**:
```bash
# 更新版本号
echo "1.0.3" > VERSION

# 查看生效的版本
python3 -m src.main --help
# 输出: NetPulse v1.0.3 - ...
```

## 📁 配置文件结构

### 单文件模式 (`config.json`)

```json
{
  \"snmp\": {
    \"timeout\": 2,
    \"retries\": 1,
    \"hosts\": [
      {
        \"name\": \"设备名称\",
        \"ip\": \"192.0.2.100\",
        \"port\": 161,
        \"ifindex\": [1, 2, 3],
        \"community\": \"public\",
        \"version\": \"2c\",
        \"type\": \"main\",
        \"mode\": \"switch\",
        \"sn\": \"EAB0000000001\",
        \"update_time\": \"2024-06-30 12:00:00\",
        \"regist_time\": \"2024-06-30 12:00:00\",
        \"user\": \"\"
      }
    ]
  }
}
```

### 多文件模式 (`./conf/`)

目录结构：
```
./conf/
├── EAB0000000001.json  # 设备1配置
├── EAA0000000105.json  # 设备2配置
└── EAC0000000002.json  # 设备3配置
```

单个设备文件格式（`EAB0000000001.json`）：
```json
{
  \"name\": \"TJ-node-a-backup\",
  \"ip\": \"198.51.100.10\",
  \"port\": 161,
  \"ifindex\": 74,
  \"community\": \"public\",
  \"version\": \"2c\",
  \"type\": \"main\",
  \"mode\": \"switch\",
  \"update_time\": \"2023-09-28 12:30:13\",
  \"regist_time\": \"2023-09-28 12:30:13\",
  \"user\": \"\"
}
```

## 📋 配置创建指南

### 创建配置步骤

1. **创建配置目录**:
   ```bash
   mkdir -p ./conf
   ```

2. **创建设备配置文件**:
   ```bash
   # 为每个设备创建以序列号命名的JSON文件
   # 例如：./conf/EAB0000000001.json
   ```

3. **验证配置**:
   ```bash
   python3 -m src.main --help
   ```

## ⚙️ 配置模式选择

系统会自动检测配置模式：

1. **多文件模式优先**: 如果 `settings.toml` 中指定的 `device_config_dir` 目录存在且包含 `.json` 文件
2. **单文件模式回退**: 如果多文件目录不存在，则使用 `settings.toml` 中指定的 `config_file`

### 自定义配置路径

通过修改 `settings.toml` 文件可以自定义配置路径：

```toml
[paths]
device_config_dir = "/data/netpulse_devices"        # 自定义多设备目录
# config_file = "backup_config.json"           # 备用单文件配置（可选）
```

### 强制指定模式

可以通过配置路径强制指定模式：

```python
# 强制单文件模式
config = ConfigHotLoader(config_path=\"config.json\")

# 强制多文件模式  
config = ConfigHotLoader(
    config_path=\"non_existent.json\",  # 不存在的文件
    device_config_dir=\"/opt/netpulse/conf\"
)
```

## 🔍 热更新监控

### 监控机制

- **文件修改时间检测**: 定期检查配置文件的 `mtime`
- **新增/删除文件检测**: 监控目录中文件的增减
- **配置变更回调**: 自动触发配置变更处理

### 监控日志

配置变更会记录到 `log/netpulse_stat.log`：

```
2024-06-30 16:15:30 [config] 配置变更检测: 设备数量 3 -> 4
2024-06-30 16:15:30 [config] 新增设备: ['EAD0000000106']
2024-06-30 16:15:30 [config] SNMP超时变更: 2 -> 3秒
```

### 手动重新加载

如果需要手动触发配置重载：

```python
config.reload()  # 手动重新加载配置
```

## 🛡️ 错误处理和验证

### 配置验证规则

1. **必需字段检查**: `ip`, `port`, `community`
2. **IP地址格式**: 简单的四段式验证
3. **端口范围**: 1-65535
4. **JSON语法**: 严格的JSON格式检查

### 错误场景处理

| 错误类型 | 处理方式 | 影响范围 |
|---------|----------|----------|
| JSON语法错误 | 保持原配置，记录错误日志 | 无影响 |
| 单设备配置错误 | 跳过该设备，继续处理其他设备 | 仅影响单设备 |
| 网络配置错误 | 采集时处理，不影响配置加载 | 仅影响单设备 |
| 文件权限错误 | 记录错误，尝试使用备用配置 | 可能影响全部 |

### 日志级别

- **INFO**: 正常的配置变更和加载
- **WARNING**: 单设备配置问题，不影响整体运行
- **ERROR**: 严重的配置问题，可能影响采集

## 🚀 使用最佳实践

### 1. 配置文件管理

```bash
# 推荐的目录结构
/opt/netpulse/conf/
├── backup/          # 配置备份目录
├── templates/       # 配置模板
└── *.json          # 活动配置文件
```

### 2. 版本控制

- 使用Git管理配置文件变更
- 配置更新前创建备份
- 使用配置模板简化新设备添加

### 3. 监控和告警

- 监控配置变更日志
- 设置配置错误告警
- 定期验证配置文件完整性

### 4. 性能优化

- 多文件模式适合设备数量较多的场景
- 单文件模式适合小规模部署
- 调整监控间隔平衡实时性和性能

## 🔧 高级配置

### 自定义监控间隔

```python
config = ConfigHotLoader(
    config_path=\"config.json\",
    check_interval=10,  # 10秒检查一次
)
```

### 配置变更回调

```python
def custom_config_change_handler(old_config, new_config):
    # 自定义配置变更处理逻辑
    print(\"配置已更新！\")

config = ConfigHotLoader(
    on_config_change=custom_config_change_handler
)
```

### 程序化配置管理

```python
# 获取配置信息
info = config.get_config_info()
print(f\"当前模式: {info['mode']}\")
print(f\"监控状态: {info['monitoring']}\")

# 动态控制监控
config.start_monitoring()  # 启动监控
config.stop_monitoring()   # 停止监控
```

## 📊 性能对比

| 特性 | v1.0.1 (YAML) | v1.0.2 (JSON + 热更新) |
|------|---------------|----------------------|
| 配置格式 | YAML | JSON |
| 外部依赖 | PyYAML | 无 |
| 配置变更 | 需要重启 | 热更新 |
| 多文件支持 | 否 | 是 |
| 配置验证 | 基础 | 增强 |
| 错误恢复 | 无 | 自动 |

## ✅ 配置检查清单

- [ ] 创建 `./conf/` 目录
- [ ] 为每个设备创建独立的JSON配置文件
- [ ] 配置 `settings.toml` 环境参数
- [ ] 测试热更新功能
- [ ] 验证配置监控日志

## 📝 故障排除

### 常见问题

1. **配置文件未生效**
   - 检查文件权限
   - 确认JSON语法正确
   - 查看日志错误信息

2. **多文件模式不工作**
   - 确认目录路径正确
   - 检查文件命名格式
   - 验证文件内容格式

3. **热更新延迟**
   - 检查监控间隔设置
   - 确认文件系统支持mtime
   - 查看系统负载情况

### 调试工具

```bash
# 测试配置加载
python3 test_hot_reload.py

# 检查配置文件语法
python3 -m json.tool config.json

# 监控日志
tail -f log/netpulse_stat.log | grep config
```

---

**版本**: v1.0.2  
**更新时间**: 2024-06-30  
**文档维护**: NetPulse Team
