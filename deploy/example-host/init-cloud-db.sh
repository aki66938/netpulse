#!/bin/bash

# 云端数据库初始化脚本 - 192.0.2.20服务器版本
# 用途: 通过SSH隧道连接云端数据库并初始化表结构

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SSH_TUNNEL_SCRIPT="$SCRIPT_DIR/ssh-tunnel.sh"
INIT_SQL_FILE="$SCRIPT_DIR/init-mysql-cloud.sql"

# 数据库连接参数
DB_HOST="127.0.0.1"
DB_PORT="3307"
DB_USER="${NETPULSE_DB_USER:-netpulse_cloud}"
# 数据库口令通过环境变量提供，仓库中不保存真实口令
DB_PASS="${NETPULSE_DB_PASS:-change_me}"
DB_NAME="${NETPULSE_DB_NAME:-netpulse_cloud}"

# 日志函数
log_message() {
    echo "[$(date '+%Y-%m-%d %H:%M:%S')] $1"
}

# 检查必要文件
if [ ! -f "$SSH_TUNNEL_SCRIPT" ]; then
    log_message "错误: SSH隧道脚本不存在: $SSH_TUNNEL_SCRIPT"
    exit 1
fi

if [ ! -f "$INIT_SQL_FILE" ]; then
    log_message "错误: SQL初始化文件不存在: $INIT_SQL_FILE"
    exit 1
fi

# 检查MySQL客户端
if ! command -v mysql >/dev/null 2>&1; then
    log_message "错误: MySQL客户端未安装"
    log_message "请安装: yum install mysql -y"
    exit 1
fi

log_message "开始云端数据库初始化..."
log_message "服务器: 192.0.2.20"
log_message "目标: 云端数据库 mysql.example.com"

# 启动SSH隧道
log_message "启动SSH隧道..."
if ! "$SSH_TUNNEL_SCRIPT" start; then
    log_message "错误: SSH隧道启动失败"
    exit 1
fi

# 等待隧道建立
sleep 5

# 测试数据库连接
log_message "测试数据库连接..."
if ! mysql -h"$DB_HOST" -P"$DB_PORT" -u"$DB_USER" -p"$DB_PASS" -e "SELECT 1;" "$DB_NAME" >/dev/null 2>&1; then
    log_message "错误: 数据库连接失败"
    log_message "请检查SSH隧道状态和数据库凭据"
    "$SSH_TUNNEL_SCRIPT" status
    exit 1
fi

log_message "数据库连接成功"

# 执行初始化SQL
log_message "执行数据库初始化SQL..."
if mysql -h"$DB_HOST" -P"$DB_PORT" -u"$DB_USER" -p"$DB_PASS" "$DB_NAME" < "$INIT_SQL_FILE"; then
    log_message "数据库初始化成功"
    
    # 验证表创建
    log_message "验证表结构..."
    mysql -h"$DB_HOST" -P"$DB_PORT" -u"$DB_USER" -p"$DB_PASS" "$DB_NAME" -e "
        SELECT COUNT(*) as table_count FROM information_schema.tables 
        WHERE table_schema='$DB_NAME' AND table_name='traffic_data';
    "
    
    log_message "云端数据库初始化完成"
    log_message "可以开始使用td-agent进行数据传输"
    exit 0
else
    log_message "错误: 数据库初始化失败"
    exit 1
fi