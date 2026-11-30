# TD-Agent 服务端部署文档

> **版本**: v1.1.3  
> **角色**: 数据中转和入库中间件  
> **部署位置**: 192.0.2.10 (CentOS 7)  
> **功能**: 接收客户端数据 → SSH隧道连接云端数据库 → 数据入库

## 📋 部署概览

### 系统架构
```
[客户端(192.0.2.20)] → Forward协议:24224 → [服务端(192.0.2.10)] → SSH隧道:3307 → [云端MySQL]
                                          ↓
                                    [本地故障转移日志]
```

### 核心组件
1. **TD-Agent**: Fluentd数据采集和转发服务
2. **MySQL插件**: 数据库写入支持
3. **SSH隧道**: 安全连接云端数据库

---

## 🛠️ 1. 系统准备

### 1.1 系统要求
```bash
# 操作系统
CentOS 7.x / RHEL 7.x

# 硬件要求
CPU: 2核心以上
内存: 4GB以上
磁盘: 20GB以上剩余空间

# 网络要求
- 能访问客户端网络 (接收24224端口)
- 能SSH连接到云端服务器 mysql.example.com
```

### 1.2 系统初始化
```bash
# 更新系统
yum update -y

# 安装基础工具
yum install -y wget curl vim net-tools psmisc

# 配置时区
timedatectl set-timezone Asia/Shanghai

# 关闭防火墙或开放端口
systemctl stop firewalld
systemctl disable firewalld
# 或者开放特定端口
# firewall-cmd --permanent --add-port=24224/tcp
# firewall-cmd --reload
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
yum install -y td-agent

# 启动并设置开机自启
systemctl enable td-agent
systemctl start td-agent
```

### 2.2 安装MySQL插件
```bash
# 安装MySQL相关插件
/opt/td-agent/bin/fluent-gem install fluent-plugin-mysql
/opt/td-agent/bin/fluent-gem install mysql2
/opt/td-agent/bin/fluent-gem install mysql2-cs-bind

# 验证插件安装
/opt/td-agent/bin/fluent-gem list | grep mysql
```

### 2.3 配置TD-Agent
**配置文件位置**: `/etc/td-agent/td-agent.conf`

```xml
<system>
  log_level info
</system>

# 接收来自客户端的forward数据
<source>
  @type forward
  @id forward_input
  bind 0.0.0.0
  port 24224
</source>

# 健康检查接口
<source>
  @type http
  @id http_health_check
  port 9880
  bind 0.0.0.0
</source>

# MySQL云端输出 (通过SSH隧道)
<match netpulse.new.log>
  @type mysql
  @id mysql_cloud_output
  
  # MySQL连接配置 - 通过SSH隧道连接
  host 127.0.0.1
  port 3307
  database netpulse_cloud
  username netpulse_cloud
  password <your-password>
  
  # 连接池配置
  reconnect true
  reconnect_interval 1
  
  # 数据表和字段映射
  table traffic_data
  key_names sn,device_name,target_ip,sys_name,service_size,cache_size,type,create_time
  sql INSERT INTO traffic_data (sn,device_name,target_ip,sys_name,service_size,cache_size,type,create_time,insert_time) VALUES (?,?,?,?,?,?,?,NULLIF(?,""),NOW())

  # 批量插入配置
  <buffer>
    @type file
    path /var/lib/td-agent/buffer/mysql_cloud
    
    # 批量参数
    flush_mode interval
    flush_interval 30s
    chunk_limit_size 1MB
    chunk_limit_records 100
    
    # 队列配置
    queue_limit_length 32
    total_limit_size 512MB
    
    # 重试配置
    overflow_action block
    retry_type exponential_backoff
    retry_wait 15s
    retry_max_interval 300s
    retry_forever true
    retry_max_times 10
    
    # 故障恢复
    flush_at_shutdown true
    compress text
  </buffer>
  
  # 故障转移 - 记录失败的数据到本地文件
  <secondary>
    @type file
    path /var/log/td-agent/mysql-cloud-failed.log
    <format>
      @type json
    </format>
  </secondary>
</match>
```

### 2.4 重启服务
```bash
# 重启TD-Agent服务
systemctl restart td-agent

# 检查服务状态
systemctl status td-agent

# 查看日志
tail -f /var/log/td-agent/td-agent.log
```

---

## 🔐 3. SSH隧道配置

### 3.1 生成SSH密钥
```bash
# 生成ed25519密钥对（推荐）
ssh-keygen -t ed25519 -f /root/.ssh/id_ed25519 -N ""

# 设置权限
chmod 600 /root/.ssh/id_ed25519
chmod 644 /root/.ssh/id_ed25519.pub

# 显示公钥内容
cat /root/.ssh/id_ed25519.pub
```

### 3.2 部署公钥到云端服务器
```bash
# 将公钥内容添加到云端服务器的 ~/.ssh/authorized_keys
# 在云端服务器 mysql.example.com 上执行：
echo "ssh-ed25519 <your-public-key-fragment>... root@server-01" >> ~/.ssh/authorized_keys
chmod 600 ~/.ssh/authorized_keys
```

### 3.3 创建SSH隧道脚本
**脚本位置**: `/opt/netpulse/ssh-tunnel.sh`

```bash
#!/bin/bash

# SSH隧道连接脚本 - 部署在192.0.2.10服务器
# 用于连接云端数据库: mysql.example.com
# 本地端口: 3307 -> 远程数据库: 127.0.0.1:3307

# 配置参数
REMOTE_HOST="mysql.example.com"
REMOTE_USER="root"
PRIVATE_KEY="/root/.ssh/id_ed25519"
LOCAL_PORT="3307"
REMOTE_HOST_DB="127.0.0.1"
REMOTE_PORT="3307"
  PID_FILE="/tmp/netpulse_ssh_tunnel.pid"
  LOG_FILE="/var/log/netpulse_ssh_tunnel.log"

# 检查私钥文件是否存在
if [ ! -f "$PRIVATE_KEY" ]; then
    echo "错误: 私钥文件不存在: $PRIVATE_KEY"
    exit 1
fi

# 设置私钥权限
chmod 600 "$PRIVATE_KEY"

# 创建日志目录
mkdir -p $(dirname "$LOG_FILE")

# 记录日志函数
log_message() {
    echo "[$(date +"%Y-%m-%d %H:%M:%S")] $1" | tee -a "$LOG_FILE"
}

# 检查隧道是否已经运行
check_tunnel() {
    if [ -f "$PID_FILE" ]; then
        local pid=$(cat "$PID_FILE")
        if ps -p "$pid" > /dev/null 2>&1; then
            if netstat -tuln | grep -q ":$LOCAL_PORT "; then
                return 0  # 隧道正在运行
            else
                rm -f "$PID_FILE"
                return 1
            fi
        else
            rm -f "$PID_FILE"
            return 1
        fi
    fi
    return 1  # 隧道未运行
}

# 启动隧道
start_tunnel() {
    log_message "启动SSH隧道: $LOCAL_PORT -> $REMOTE_HOST -> $REMOTE_HOST_DB:$REMOTE_PORT"
    
    ssh -o StrictHostKeyChecking=no \
        -o UserKnownHostsFile=/dev/null \
        -o ServerAliveInterval=30 \
        -o ServerAliveCountMax=3 \
        -o ConnectTimeout=10 \
        -o ExitOnForwardFailure=yes \
        -o BatchMode=yes \
        -o PubkeyAuthentication=yes \
        -o PasswordAuthentication=no \
        -N -f \
        -i "$PRIVATE_KEY" \
        -L "127.0.0.1:$LOCAL_PORT:$REMOTE_HOST_DB:$REMOTE_PORT" \
        "$REMOTE_USER@$REMOTE_HOST"
    
    sleep 3
    local pid=$(pgrep -f "ssh.*$REMOTE_HOST.*127.0.0.1:$LOCAL_PORT")
    if [ -n "$pid" ]; then
        echo "$pid" > "$PID_FILE"
        log_message "SSH隧道启动成功 (PID: $pid)"
        return 0
    else
        log_message "SSH隧道启动失败"
        return 1
    fi
}

# 测试数据库连接
test_connection() {
    log_message "测试数据库连接..."
    sleep 2
    
    if command -v nc >/dev/null 2>&1; then
        if nc -z 127.0.0.1 "$LOCAL_PORT" 2>/dev/null; then
            log_message "端口连通性测试成功"
            return 0
        fi
    fi
    
    if timeout 3 bash -c "</dev/tcp/127.0.0.1/$LOCAL_PORT" 2>/dev/null; then
        log_message "端口连通性测试成功"
        return 0
    fi
    
    log_message "端口连通性测试失败"
    return 1
}

# 主函数
case "$1" in
    start)
        if check_tunnel; then
            log_message "SSH隧道已在运行中"
            exit 0
        fi
        
        if start_tunnel && test_connection; then
            log_message "SSH隧道启动成功"
            exit 0
        else
            log_message "SSH隧道启动失败"
            exit 1
        fi
        ;;
    
    stop)
        if [ -f "$PID_FILE" ]; then
            local pid=$(cat "$PID_FILE")
            if ps -p "$pid" > /dev/null 2>&1; then
                kill "$pid"
                rm -f "$PID_FILE"
                log_message "SSH隧道已停止"
            fi
        fi
        ;;
    
    monitor)
        log_message "开始监控SSH隧道..."
        while true; do
            if ! check_tunnel; then
                log_message "检测到隧道断开，尝试重新连接..."
                if start_tunnel && test_connection; then
                    log_message "隧道重连成功"
                else
                    log_message "隧道重连失败，30秒后重试"
                    sleep 30
                fi
            fi
            sleep 30
        done
        ;;
    
    *)
        echo "用法: $0 {start|stop|monitor}"
        exit 1
        ;;
esac
```

### 3.4 设置脚本权限并启动
```bash
# 创建目录
mkdir -p /opt/netpulse

# 设置脚本权限
chmod +x /opt/netpulse/ssh-tunnel.sh

# 启动SSH隧道
/opt/netpulse/ssh-tunnel.sh start

# 设置监控进程（保持隧道连接）
nohup /opt/netpulse/ssh-tunnel.sh monitor > /dev/null 2>&1 &
```

---

## 🚀 4. 服务启动与验证

### 4.1 启动所有服务
```bash
# 启动SSH隧道监控
nohup /opt/netpulse/ssh-tunnel.sh monitor > /dev/null 2>&1 &

# 启动TD-Agent
systemctl start td-agent
systemctl enable td-agent
```

### 4.2 验证部署
```bash
# 1. 检查TD-Agent状态
systemctl status td-agent

# 2. 检查端口监听
netstat -tuln | grep -E "24224|3307|9880"

# 3. 检查SSH隧道
/opt/netpulse/ssh-tunnel.sh status

# 4. 检查进程
ps aux | grep -E "td-agent|ssh.*tunnel|fluentd"

# 5. 测试数据库连接（需要安装mysql客户端）
# yum install -y mysql
# mysql -h127.0.0.1 -P3307 -unetpulse_cloud -p<your-password> -e "SELECT 1;" netpulse_cloud
```

### 4.3 日志监控
```bash
# TD-Agent日志
tail -f /var/log/td-agent/td-agent.log

# SSH隧道日志
tail -f /var/log/netpulse_ssh_tunnel.log

# MySQL故障转移日志
tail -f /var/log/td-agent/mysql-cloud-failed.log*
```

---

## 📊 5. 监控与维护

### 5.1 服务监控脚本
**创建监控脚本**: `/opt/netpulse/service-monitor.sh`

```bash
#!/bin/bash

LOG_FILE="/var/log/netpulse_service_monitor.log"

log_message() {
    echo "[$(date +"%Y-%m-%d %H:%M:%S")] $1" | tee -a "$LOG_FILE"
}

# 检查TD-Agent
if ! systemctl is-active --quiet td-agent; then
    log_message "WARNING: TD-Agent服务异常，尝试重启"
    systemctl restart td-agent
fi

# 检查SSH隧道
if ! /opt/netpulse/ssh-tunnel.sh status >/dev/null 2>&1; then
    log_message "WARNING: SSH隧道异常，尝试重连"
    /opt/netpulse/ssh-tunnel.sh start
fi

# 检查端口监听
if ! netstat -tuln | grep -q ":24224 "; then
    log_message "ERROR: 端口24224未监听"
fi

if ! netstat -tuln | grep -q ":3307 "; then
    log_message "ERROR: 端口3307未监听"
fi

log_message "服务检查完成"
```

### 5.2 设置定时监控
```bash
# 设置脚本权限
chmod +x /opt/netpulse/service-monitor.sh

# 添加crontab定时任务
crontab -e
# 添加以下行：
*/5 * * * * /opt/netpulse/service-monitor.sh
```

### 5.3 数据清理脚本
```bash
# 创建日志清理脚本
cat << 'EOF' > /opt/netpulse/cleanup.sh
#!/bin/bash

# 清理TD-Agent缓存（超过7天）
find /var/lib/td-agent/buffer/ -type f -mtime +7 -delete

# 清理日志文件（超过30天）
find /var/log/td-agent/ -name "*.log*" -mtime +30 -delete
find /var/log/ -name "netpulse_ssh_tunnel.log*" -mtime +30 -delete

# 清理故障转移日志（超过7天）
find /var/log/td-agent/ -name "mysql-cloud-failed.log*" -mtime +7 -delete

echo "[$(date)] 清理任务完成"
EOF

chmod +x /opt/netpulse/cleanup.sh

# 添加到crontab（每天凌晨2点执行）
echo "0 2 * * * /opt/netpulse/cleanup.sh" | crontab -
```

---

## 🔧 6. 故障排除

### 6.1 常见问题

#### TD-Agent无法启动
```bash
# 检查配置语法
/opt/td-agent/bin/fluentd --config /etc/td-agent/td-agent.conf --dry-run

# 检查端口占用
netstat -tuln | grep 24224

# 查看详细错误
journalctl -u td-agent.service -f
```

#### MySQL连接失败
```bash
# 检查SSH隧道状态
/opt/netpulse/ssh-tunnel.sh status

# 手动测试数据库连接
mysql -h127.0.0.1 -P3307 -unetpulse_cloud -p<your-password> -e "SELECT 1;" netpulse_cloud

# 检查SQL语句问题
tail -f /var/log/td-agent/td-agent.log | grep ERROR
```

#### SSH隧道断开
```bash
# 手动重启隧道
/opt/netpulse/ssh-tunnel.sh restart

# 检查网络连通性
ping mysql.example.com

# 检查SSH密钥权限
ls -la /root/.ssh/id_ed25519
```

### 6.2 性能优化

#### 调整缓冲区配置
```xml
# 在td-agent.conf的buffer块中调整参数
<buffer>
  flush_interval 15s          # 减少刷新间隔
  chunk_limit_records 200     # 增加批量大小
  queue_limit_length 64       # 增加队列长度
</buffer>
```

#### MySQL连接池优化
```xml
# 在mysql输出插件中添加
reconnect_interval 3         # 减少重连间隔
```

---

## 📝 7. 备份与恢复

### 7.1 配置备份
```bash
# 创建备份目录
mkdir -p /opt/backup/td-agent

# 备份配置文件
cp /etc/td-agent/td-agent.conf /opt/backup/td-agent/td-agent.conf.$(date +%Y%m%d)
cp /opt/netpulse/ssh-tunnel.sh /opt/backup/td-agent/ssh-tunnel.sh.$(date +%Y%m%d)
cp /root/.ssh/id_ed25519* /opt/backup/td-agent/

# 创建备份脚本
cat << 'EOF' > /opt/netpulse/backup.sh
#!/bin/bash
BACKUP_DIR="/opt/backup/td-agent/$(date +%Y%m%d)"
mkdir -p "$BACKUP_DIR"

cp /etc/td-agent/td-agent.conf "$BACKUP_DIR/"
cp /opt/netpulse/ssh-tunnel.sh "$BACKUP_DIR/"
cp /root/.ssh/id_ed25519* "$BACKUP_DIR/"

echo "备份完成: $BACKUP_DIR"
EOF

chmod +x /opt/netpulse/backup.sh
```

### 7.2 服务恢复
```bash
# 从备份恢复配置
cp /opt/backup/td-agent/td-agent.conf.20250731 /etc/td-agent/td-agent.conf
cp /opt/backup/td-agent/ssh-tunnel.sh.20250731 /opt/netpulse/ssh-tunnel.sh

# 恢复SSH密钥
cp /opt/backup/td-agent/id_ed25519* /root/.ssh/
chmod 600 /root/.ssh/id_ed25519
chmod 644 /root/.ssh/id_ed25519.pub

# 重启服务
systemctl restart td-agent
/opt/netpulse/ssh-tunnel.sh restart
```

---

## 📞 联系信息

- **维护人员**: NetPulse 项目组
- **部署服务器**: 192.0.2.10 (server-01)
- **访问账户**: root/<your-password>
- **部署日期**: 2025-07-30
- **文档版本**: v1.1.3

---

> **注意**: 此文档记录了完整的服务端部署过程，请妥善保管云端数据库密码和SSH私钥等敏感信息。
