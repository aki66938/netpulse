# NetPulse SSH隧道云端数据库部署包

## 概述
此部署包用于在 `192.0.2.20` 服务器上配置SSH隧道，使 netpulse 能够通过隧道连接到云端数据库 `mysql.example.com`。

## 文件说明

### 核心文件
- `ssh-tunnel.sh` - SSH隧道管理脚本
- `netpulse-ssh-tunnel.service` - Systemd服务配置
- `init-mysql-cloud.sql` - 云端数据库表结构
- `init-cloud-db.sh` - 数据库初始化脚本
- `td-agent-netpulse-cloud.conf` - td-agent云端配置
- `deploy.sh` - 自动部署脚本

## 部署步骤

### 1. 准备工作
确保当前服务器可以SSH连接到 `192.0.2.20`:
```bash
ssh root@192.0.2.20 "echo 'SSH连接正常'"
```

### 2. 执行部署
```bash
# 测试连接
./deploy.sh --test

# 执行部署
./deploy.sh
```

### 3. 手动部署私钥（如果需要）
```bash
scp ~/.ssh/id_rsa root@192.0.2.20:/root/.ssh/
```

### 4. 在192.0.2.20服务器上操作

#### 启动SSH隧道服务
```bash
# 启动服务
systemctl start netpulse-ssh-tunnel

# 检查状态
systemctl status netpulse-ssh-tunnel

# 查看日志
tail -f /var/log/netpulse_ssh_tunnel.log
```

#### 初始化云端数据库
```bash
# 执行初始化
/opt/netpulse/database/init-cloud-db.sh
```

#### 使用云端td-agent配置
```bash
# 停止现有td-agent
systemctl stop td-agent

# 备份原配置
cp /etc/td-agent/td-agent.conf /etc/td-agent/td-agent.conf.backup

# 使用云端配置
cp /opt/netpulse/database/td-agent-netpulse-cloud.conf /etc/td-agent/td-agent.conf

# 重启td-agent
systemctl restart td-agent
systemctl status td-agent
```

## 连接信息

### SSH隧道配置
- **源服务器**: 192.0.2.20
- **目标服务器**: mysql.example.com
- **本地端口**: 3307
- **远程端口**: 127.0.0.1:3307
- **认证方式**: /root/.ssh/id_rsa

### 数据库连接
- **主机**: 127.0.0.1 (通过隧道)
- **端口**: 3307
- **数据库**: netpulse_cloud
- **用户名**: netpulse_cloud
- **密码**: 由环境变量提供，不写入仓库

### 凭据配置（环境变量）
所有口令均不落盘，部署前按需导出：

```bash
export NETPULSE_TARGET_HOST="192.0.2.20"      # 目标部署机
export NETPULSE_SSH_PASS="<your-password>"    # SSH 登录口令（deploy.sh / fix_remote_backup.sh 使用）
export NETPULSE_DB_USER="netpulse_cloud"      # 云端 MySQL 用户
export NETPULSE_DB_PASS="<your-password>"     # 云端 MySQL 口令（ssh-tunnel.sh / init-cloud-db.sh / td-agent 使用）
export NETPULSE_DB_NAME="netpulse_cloud"
```

td-agent 配置中的 `password` 读取 `NETPULSE_DB_PASS`，未设置时回退到占位值 `change_me`。

## 监控命令

### SSH隧道状态
```bash
/opt/netpulse/database/ssh-tunnel.sh status
```

### 数据库连接测试
```bash
mysql -h127.0.0.1 -P3307 -unetpulse_cloud -p'<your-password>' -e "SELECT COUNT(*) FROM traffic_data;" netpulse_cloud
```

### td-agent状态
```bash
systemctl status td-agent
tail -f /var/log/td-agent/td-agent.log
```

## 故障排除

### 1. SSH隧道问题
```bash
# 查看隧道日志
tail -f /var/log/netpulse_ssh_tunnel.log

# 手动重启隧道
/opt/netpulse/database/ssh-tunnel.sh restart

# 检查端口占用
netstat -tuln | grep 3307
```

### 2. 数据库连接问题
```bash
# 测试隧道连通性
nc -z 127.0.0.1 3307

# 测试MySQL连接
mysql -h127.0.0.1 -P3307 -unetpulse_cloud -p'<your-password>' -e "SELECT 1;" netpulse_cloud
```

### 3. td-agent问题
```bash
# 查看td-agent日志
tail -f /var/log/td-agent/td-agent.log

# 查看失败记录
tail -f /var/log/td-agent/mysql-cloud-failed.log

# 检查配置语法
td-agent --dry-run -c /etc/td-agent/td-agent.conf
```

## 自动化运行

部署完成后，系统将自动：
1. SSH隧道在系统启动时自动建立
2. 隧道断开时自动重连（30秒检查间隔）
3. td-agent持续采集数据并传输到云端数据库
4. 失败的数据自动保存到本地文件

## 性能优化

- **数据缓冲**: 60秒或100条记录批量提交
- **重试机制**: 指数退避，最大900秒间隔
- **压缩传输**: 启用gzip压缩减少网络流量
- **故障转移**: 连接失败时数据保存到本地文件
