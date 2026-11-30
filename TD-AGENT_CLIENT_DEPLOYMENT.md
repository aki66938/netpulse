# TD-Agent 客户端部署文档

> **版本**: v1.1.3  
> **角色**: 数据采集和转发客户端  
> **示例部署**: 192.0.2.20 (Rocky Linux 9)  
> **功能**: NetPulse 数据采集 → 本地处理 → 转发到服务端

## 📋 部署概览

### 系统架构
```
[被采集设备] → SNMP → [netpulse] → 本地JSON日志 → [td-agent] → Forward:24224 → [服务端]
    ↓                     ↓                          ↓
  配置文件              日志轮转                  数据预处理
```

### 核心组件
1. **NetPulse**: SNMP数据采集程序（v1.1.3）
2. **TD-Agent**: 日志采集和转发中间件
3. **配置文件**: 设备采集配置

---

## 🛠️ 1. 系统准备

### 1.1 系统要求
```bash
# 操作系统
Rocky Linux 9.x / CentOS 9.x / RHEL 9.x
# 也支持 CentOS 7.x / Ubuntu 18.04+

# 硬件要求
CPU: 2核心以上
内存: 2GB以上
磁盘: 10GB以上剩余空间

# 网络要求
- 能访问目标SNMP设备
- 能连接到服务端 192.0.2.10:24224
```

### 1.2 系统初始化
```bash
# 更新系统
dnf update -y
# CentOS 7使用: yum update -y

# 安装基础工具
dnf install -y wget curl vim net-tools psmisc
# CentOS 7使用: yum install -y wget curl vim net-tools psmisc

# 配置时区
timedatectl set-timezone Asia/Shanghai

# 安装SNMP工具（用于测试）
dnf install -y net-snmp-utils
# CentOS 7使用: yum install -y net-snmp-utils
```

---

## 🔧 2. TD-Agent 安装与配置

### 2.1 安装TD-Agent
```bash
# 添加官方仓库
cat << 'EOF' > /etc/yum.repos.d/td-agent.repo
[td-agent]
name=Treasure Data Repository
baseurl=https://packages.treasuredata.com/4/redhat/$releasever/$basearch
gpgcheck=1
gpgkey=https://packages.treasuredata.com/GPG-KEY-td-agent
enabled=1
EOF

# 安装TD-Agent
dnf install -y td-agent
# CentOS 7使用: yum install -y td-agent

# 启动并设置开机自启
systemctl enable td-agent
systemctl start td-agent
```

### 2.2 配置TD-Agent
**配置文件位置**: `/etc/td-agent/td-agent.conf`

```xml
<system>
  log_level info
</system>

# NetPulse 日志采集
<source>
  @type tail
  format json
  read_from_head true
  path /usr/local/bin/log/cloud_5m/*.log
  pos_file /var/run/td-agent/netpulse_new_pos.log
  tag netpulse.new.log
</source>

# 数据预处理
<filter netpulse.new.log>
  @type record_transformer
  enable_ruby true
  auto_typecast true
  <record>
    processed_time ${Time.now.strftime("%Y-%m-%d %H:%M:%S")}
    processed_server "客户端IP地址"
    service_size ${record["service_size"]&.to_i || 0}
    cache_size ${record["cache_size"]&.to_i || 0}
  </record>
</filter>

# 发送到服务端（使用标准forward协议）
<match netpulse.new.log>
  @type forward
  send_timeout 60s
  recover_wait 10s
  hard_timeout 60s

  <server>
    host 192.0.2.10
    port 24224
    weight 60
  </server>

  <buffer>
    flush_interval 10s
    chunk_limit_size 1m
    buffer_type file
    buffer_path /var/run/td-agent/netpulse_new_forward/
    retry_limit 3
    retry_wait 5s
  </buffer>
</match>
```

### 2.3 重启TD-Agent
```bash
# 重启TD-Agent服务
systemctl restart td-agent

# 检查服务状态
systemctl status td-agent

# 查看日志
tail -f /var/log/td-agent/td-agent.log
```

---

## 📦 3. NetPulse 部署

### 3.1 部署二进制文件
```bash
# 创建部署目录
mkdir -p /usr/local/bin/{conf,log/cloud_5m}

# 上传或复制二进制文件到目标位置
# 方法1: 从编译机器复制
scp netpulse root@目标IP:/usr/local/bin/

# 方法2: 直接下载（如果有发布版本）
wget -O /usr/local/bin/netpulse https://github.com/example-org/netpulse/releases/download/v1.1.3/netpulse

# 设置权限
chmod +x /usr/local/bin/netpulse
```

### 3.2 创建配置文件
**配置目录**: `/usr/local/bin/conf/`

#### 配置文件格式
每个设备一个JSON配置文件，文件名任意（程序会自动重命名）：

```json
{
  "name": "设备名称",
  "target_ip": "设备IP地址",
  "target_port": 161,
  "ifindex": 端口号,
  "community": "SNMP团体名",
  "version": "2c",
  "type": "main",
  "mode": "switch"
}
```

#### 配置示例

**示例1: IPv4设备**
```json
{
  "name": "FJ-node-b-main",
  "target_ip": "198.51.100.254",
  "target_port": 10161,
  "ifindex": 40,
  "community": "public",
  "version": "2c",
  "type": "main",
  "mode": "switch"
}
```

**示例2: IPv6设备**
```json
{
  "name": "GD-node-b-01-main",
  "target_ip": "udp6:[2001:db8::1]",
  "target_port": 161,
  "ifindex": 19,
  "community": "public",
  "version": "2c",
  "type": "main",
  "mode": "switch"
}
```

**示例3: 多端口设备**
```json
{
  "name": "SH-node-g-01-main",
  "target_ip": "198.51.100.20",
  "target_port": 161,
  "ifindex": [24, 25, 26],
  "community": "public",
  "version": "2c",
  "type": "main",
  "mode": "switch"
}
```

#### 配置参数说明
| 参数 | 必需 | 说明 | 示例值 |
|------|------|------|--------|
| name | 是 | 设备名称 | "FJ-node-b-main" |
| target_ip | 是 | 设备IP地址 | "192.0.2.100" |
| target_port | 否 | SNMP端口，默认161 | 161 |
| ifindex | 是 | 接口索引号 | 24 或 [24,25] |
| community | 是 | SNMP团体名 | "public" |
| version | 否 | SNMP版本，默认"2c" | "2c" |
| type | 是 | 设备类型 | "main" |
| mode | 是 | 采集模式 | "switch" 或 "server" |

### 3.3 创建配置文件
```bash
# 进入配置目录
cd /usr/local/bin/conf/

# 创建设备配置文件（示例）
cat << 'EOF' > device01.json
{
  "name": "Test-Device-01",
  "target_ip": "192.0.2.100",
  "target_port": 161,
  "ifindex": 24,
  "community": "public",
  "version": "2c",
  "type": "main",
  "mode": "switch"
}
EOF

# 设置权限
chmod 644 /usr/local/bin/conf/*.json
```

### 3.4 测试配置
```bash
# 测试SNMP连通性
snmpget -c public -v 2c 192.0.2.100 1.3.6.1.2.1.1.5.0

# 测试 NetPulse（立即模式）
cd /usr/local/bin
./netpulse --immediate

# 查看生成的日志
tail -f /usr/local/bin/log/cloud_5m/$(date +%Y%m%d).log
```

---

## 🚀 4. 服务启动与管理

### 4.1 创建系统服务
**服务文件**: `/etc/systemd/system/netpulse.service`

```ini
[Unit]
Description=NetPulse Service
After=network.target
Wants=network.target

[Service]
Type=forking
ExecStart=/usr/local/bin/netpulse
WorkingDirectory=/usr/local/bin
User=root
Group=root
Restart=always
RestartSec=10
StandardOutput=journal
StandardError=journal

[Install]
WantedBy=multi-user.target
```

### 4.2 启动服务
```bash
# 重新加载systemd配置
systemctl daemon-reload

# 启动并设置开机自启
systemctl enable netpulse
systemctl start netpulse

# 检查服务状态
systemctl status netpulse
systemctl status td-agent
```

### 4.3 服务管理命令
```bash
# 启动服务
systemctl start netpulse
systemctl start td-agent

# 停止服务
systemctl stop netpulse
systemctl stop td-agent

# 重启服务
systemctl restart netpulse
systemctl restart td-agent

# 查看日志
journalctl -u netpulse -f
tail -f /var/log/td-agent/td-agent.log
```

---

## 📊 5. 监控与维护

### 5.1 日志监控
```bash
# NetPulse 运行日志
tail -f /usr/local/bin/log/netpulse_stat.log

# NetPulse 数据日志
tail -f /usr/local/bin/log/cloud_5m/$(date +%Y%m%d).log

# TD-Agent日志
tail -f /var/log/td-agent/td-agent.log

# 系统服务日志
journalctl -u netpulse -f
journalctl -u td-agent -f
```

### 5.2 性能监控脚本
**创建监控脚本**: `/opt/netpulse_monitor.sh`

```bash
#!/bin/bash

LOG_FILE="/var/log/netpulse_client_monitor.log"

log_message() {
    echo "[$(date +"%Y-%m-%d %H:%M:%S")] $1" | tee -a "$LOG_FILE"
}

# 检查 NetPulse 进程
if ! pgrep -f "netpulse" > /dev/null; then
    log_message "WARNING: NetPulse 进程未运行，尝试重启"
    systemctl restart netpulse
fi

# 检查TD-Agent服务
if ! systemctl is-active --quiet td-agent; then
    log_message "WARNING: TD-Agent服务异常，尝试重启"
    systemctl restart td-agent
fi

# 检查数据文件生成
CURRENT_LOG="/usr/local/bin/log/cloud_5m/$(date +%Y%m%d).log"
if [ -f "$CURRENT_LOG" ]; then
    LAST_MODIFIED=$(stat -c %Y "$CURRENT_LOG")
    CURRENT_TIME=$(date +%s)
    TIME_DIFF=$((CURRENT_TIME - LAST_MODIFIED))
    
    if [ $TIME_DIFF -gt 600 ]; then  # 10分钟内没有更新
        log_message "WARNING: 数据文件超过10分钟未更新"
    fi
else
    log_message "WARNING: 当日数据文件不存在"
fi

# 检查网络连通性到服务端
if ! nc -z 192.0.2.10 24224 2>/dev/null; then
    log_message "ERROR: 无法连接到服务端 192.0.2.10:24224"
fi

log_message "客户端服务检查完成"
```

### 5.3 设置定时监控
```bash
# 设置脚本权限
chmod +x /opt/netpulse_monitor.sh

# 添加crontab定时任务
crontab -e
# 添加以下行：
*/5 * * * * /opt/netpulse_monitor.sh
```

### 5.4 日志轮转配置
**创建logrotate配置**: `/etc/logrotate.d/netpulse`

```bash
/usr/local/bin/log/netpulse_stat.log {
    daily
    missingok
    rotate 10
    compress
    delaycompress
    notifempty
    create 644 root root
    postrotate
        systemctl reload netpulse 2>/dev/null || true
    endscript
}

/usr/local/bin/log/cloud_5m/*.log {
    daily
    missingok
    rotate 7
    compress
    delaycompress
    notifempty
    create 644 root root
}
```

---

## 🔧 6. 故障排除

### 6.1 常见问题

#### NetPulse 无法启动
```bash
# 检查配置文件语法
/usr/local/bin/netpulse --help

# 检查配置文件权限
ls -la /usr/local/bin/conf/

# 检查日志目录权限
ls -la /usr/local/bin/log/

# 手动运行测试
cd /usr/local/bin && ./netpulse --immediate
```

#### SNMP采集失败
```bash
# 测试SNMP连通性
snmpget -c 团体名 -v 2c 设备IP 1.3.6.1.2.1.1.5.0

# 测试特定接口
snmpget -c 团体名 -v 2c 设备IP 1.3.6.1.2.1.31.1.1.1.6.接口号

# 检查网络连通性
ping 设备IP
telnet 设备IP 161
```

#### TD-Agent转发失败
```bash
# 检查TD-Agent配置
/opt/td-agent/bin/fluentd --config /etc/td-agent/td-agent.conf --dry-run

# 测试服务端连通性
nc -z 192.0.2.10 24224

# 检查缓冲区状态
ls -la /var/run/td-agent/netpulse_new_forward/

# 查看TD-Agent错误日志
tail -f /var/log/td-agent/td-agent.log | grep ERROR
```

#### 数据不生成
```bash
# 检查配置文件格式
cat /usr/local/bin/conf/*.json | python -m json.tool

# 检查程序运行状态
ps aux | grep netpulse

# 检查日志输出
tail -f /usr/local/bin/log/netpulse_stat.log

# 手动立即采集测试
./netpulse --immediate
```

### 6.2 性能优化

#### 调整采集频率
```bash
# 如果设备较多，可以调整采集间隔
# 在程序中默认是5分钟间隔，可以根据需要调整
```

#### TD-Agent缓冲区优化
```xml
# 在td-agent.conf的buffer块中调整
<buffer>
    flush_interval 5s           # 减少刷新间隔
    chunk_limit_size 2m         # 增加块大小
    retry_wait 3s               # 减少重试等待
</buffer>
```

---

## 📝 7. 配置模板

### 7.1 批量配置脚本
**创建批量配置脚本**: `/opt/create_configs.sh`

```bash
#!/bin/bash

CONF_DIR="/usr/local/bin/conf"
mkdir -p "$CONF_DIR"

# 配置模板函数
create_config() {
    local name="$1"
    local ip="$2"
    local port="${3:-161}"
    local ifindex="$4"
    local community="${5:-public}"
    local mode="${6:-switch}"
    
    cat << EOF > "$CONF_DIR/${name}.json"
{
  "name": "${name}",
  "target_ip": "${ip}",
  "target_port": ${port},
  "ifindex": ${ifindex},
  "community": "${community}",
  "version": "2c",
  "type": "main",
  "mode": "${mode}"
}
EOF
    
    echo "配置文件已创建: $CONF_DIR/${name}.json"
}

# 使用示例
# create_config "设备名称" "IP地址" "端口" "接口号" "团体名" "模式"
create_config "Test-Switch-01" "192.0.2.100" "161" "24" "public" "switch"
create_config "Test-Server-01" "192.0.2.101" "161" "eth0" "private" "server"

echo "批量配置创建完成"
```

### 7.2 配置验证脚本
```bash
#!/bin/bash

CONF_DIR="/usr/local/bin/conf"

echo "开始验证配置文件..."

for config_file in "$CONF_DIR"/*.json; do
    if [ -f "$config_file" ]; then
        echo "验证: $config_file"
        
        # JSON格式验证
        if python -m json.tool "$config_file" > /dev/null 2>&1; then
            echo "  ✅ JSON格式正确"
        else
            echo "  ❌ JSON格式错误"
            continue
        fi
        
        # 提取配置信息
        target_ip=$(grep -o '"target_ip"[[:space:]]*:[[:space:]]*"[^"]*"' "$config_file" | cut -d'"' -f4)
        community=$(grep -o '"community"[[:space:]]*:[[:space:]]*"[^"]*"' "$config_file" | cut -d'"' -f4)
        
        # SNMP连通性测试
        if snmpget -c "$community" -v 2c "$target_ip" 1.3.6.1.2.1.1.5.0 >/dev/null 2>&1; then
            echo "  ✅ SNMP连通性正常"
        else
            echo "  ⚠️  SNMP连通性测试失败"
        fi
    fi
    echo ""
done

echo "配置验证完成"
```

---

## 📞 联系信息

- **维护人员**: NetPulse 项目组
- **示例部署**: 192.0.2.20 (example-host)
- **访问账户**: root/<your-password>
- **服务端地址**: 192.0.2.10:24224
- **部署日期**: 2025-07-30
- **文档版本**: v1.1.3

---

## 🚀 快速部署检查清单

### 安装阶段
- [ ] 系统更新和基础工具安装
- [ ] TD-Agent安装和配置
- [ ] NetPulse 二进制部署
- [ ] 配置文件创建和验证
- [ ] 服务文件创建

### 配置阶段
- [ ] TD-Agent配置文件更新processed_server字段
- [ ] 设备配置文件创建
- [ ] SNMP连通性测试
- [ ] 目录权限设置

### 启动阶段
- [ ] NetPulse 服务启动
- [ ] TD-Agent服务启动
- [ ] 服务状态检查
- [ ] 数据生成验证

### 监控阶段
- [ ] 日志监控脚本部署
- [ ] crontab定时任务设置
- [ ] 日志轮转配置
- [ ] 性能监控验证

---

> **注意**: 此文档适用于多个客户端节点的部署，请根据实际环境调整IP地址、设备配置等参数。
