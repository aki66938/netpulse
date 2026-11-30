#!/bin/bash

# SSH隧道连接脚本 - 部署在192.0.2.20服务器
# 用于连接云端数据库: mysql.example.com
# 本地端口: 3307 -> 远程数据库: 127.0.0.1:3307

# 配置参数
REMOTE_HOST="${NETPULSE_DB_HOST:-mysql.example.com}"
REMOTE_USER="root"
PRIVATE_KEY="/root/.ssh/id_ed25519"
LOCAL_PORT="3307"
REMOTE_HOST_DB="127.0.0.1"
REMOTE_PORT="3307"
PID_FILE="/tmp/netpulse_ssh_tunnel.pid"
LOG_FILE="/var/log/netpulse_ssh_tunnel.log"
# 数据库探测凭据通过环境变量提供，仓库中不保存真实口令
DB_USER="${NETPULSE_DB_USER:-netpulse_cloud}"
DB_PASS="${NETPULSE_DB_PASS:-change_me}"
DB_NAME="${NETPULSE_DB_NAME:-netpulse_cloud}"

# 检查私钥文件是否存在
if [ ! -f "$PRIVATE_KEY" ]; then
    echo "错误: 私钥文件不存在: $PRIVATE_KEY" | tee -a "$LOG_FILE"
    echo "请确保ed25519私钥已部署到 $PRIVATE_KEY"
    exit 1
fi

# 设置私钥权限
chmod 600 "$PRIVATE_KEY"

# 创建日志目录
mkdir -p $(dirname "$LOG_FILE")

# 记录日志函数
log_message() {
    echo "[$(date '+%Y-%m-%d %H:%M:%S')] $1" | tee -a "$LOG_FILE"
}

# 检查隧道是否已经运行
check_tunnel() {
    if [ -f "$PID_FILE" ]; then
        local pid=$(cat "$PID_FILE")
        if ps -p "$pid" > /dev/null 2>&1; then
            # 检查端口是否真的在监听
            if netstat -tuln | grep -q ":$LOCAL_PORT "; then
                return 0  # 隧道正在运行
            else
                log_message "PID存在但端口未监听，清理PID文件"
                rm -f "$PID_FILE"
                return 1
            fi
        else
            log_message "PID文件存在但进程已停止，清理PID文件"
            rm -f "$PID_FILE"
            return 1
        fi
    fi
    return 1  # 隧道未运行
}

# 停止现有隧道
stop_tunnel() {
    if [ -f "$PID_FILE" ]; then
        local pid=$(cat "$PID_FILE")
        if ps -p "$pid" > /dev/null 2>&1; then
            log_message "停止现有SSH隧道 (PID: $pid)"
            kill "$pid"
            sleep 2
            if ps -p "$pid" > /dev/null 2>&1; then
                kill -9 "$pid"
                sleep 1
            fi
        fi
        rm -f "$PID_FILE"
    fi
    
    # 清理可能残留的ssh进程
    pkill -f "ssh.*$REMOTE_HOST.*$LOCAL_PORT:$REMOTE_HOST_DB:$REMOTE_PORT"
}

# 启动隧道
start_tunnel() {
    log_message "启动SSH隧道: $LOCAL_PORT -> $REMOTE_HOST -> $REMOTE_HOST_DB:$REMOTE_PORT"
    
    # SSH隧道命令，使用后台运行并保持连接
    ssh -o StrictHostKeyChecking=no \
        -o UserKnownHostsFile=/dev/null \
        -o ServerAliveInterval=30 \
        -o ServerAliveCountMax=3 \
        -o ConnectTimeout=10 \
        -o ExitOnForwardFailure=yes \
        -o BatchMode=yes \
        -o PubkeyAuthentication=yes \
        -o PasswordAuthentication=no \
        -o PreferredAuthentications=publickey \
        -o PubkeyAcceptedKeyTypes=+ssh-rsa \
        -o HostKeyAlgorithms=+ssh-rsa \
        -o AddressFamily=inet \
        -N -f \
        -i "$PRIVATE_KEY" \
        -L "127.0.0.1:$LOCAL_PORT:$REMOTE_HOST_DB:$REMOTE_PORT" \
        "$REMOTE_USER@$REMOTE_HOST"
    
    local ssh_exit_code=$?
    
    if [ $ssh_exit_code -eq 0 ]; then
        # 等待隧道建立并获取PID
        sleep 3
        local pid=$(pgrep -f "ssh.*$REMOTE_HOST.*127.0.0.1:$LOCAL_PORT:$REMOTE_HOST_DB:$REMOTE_PORT")
        if [ -n "$pid" ]; then
            echo "$pid" > "$PID_FILE"
            log_message "SSH隧道启动成功 (PID: $pid)"
            return 0
        else
            # 尝试通过端口检查是否隧道已建立
            if netstat -tuln | grep -q ":$LOCAL_PORT "; then
                # 端口已监听，尝试再次获取PID
                sleep 2
                local pid=$(pgrep -f "ssh.*$REMOTE_HOST")
                if [ -n "$pid" ]; then
                    echo "$pid" > "$PID_FILE"
                    log_message "SSH隧道启动成功 (PID: $pid, 通过端口检测确认)"
                    return 0
                fi
            fi
            log_message "SSH隧道启动失败：无法获取进程PID"
            return 1
        fi
    else
        log_message "SSH隧道启动失败 (退出码: $ssh_exit_code)"
        return 1
    fi
}

# 测试数据库连接
test_connection() {
    log_message "测试数据库连接..."
    
    # 等待隧道建立
    sleep 3
    
    # 测试端口连通性
    if ! nc -z 127.0.0.1 "$LOCAL_PORT" 2>/dev/null; then
        log_message "端口连通性测试失败"
        return 1
    fi
    
    # 测试MySQL连接（需要安装mysql客户端）
    if command -v mysql >/dev/null 2>&1; then
        mysql -h127.0.0.1 -P"$LOCAL_PORT" -u"$DB_USER" -p"$DB_PASS" -e "SELECT 1;" "$DB_NAME" >/dev/null 2>&1
        if [ $? -eq 0 ]; then
            log_message "数据库连接测试成功"
            return 0
        else
            log_message "数据库连接测试失败"
            return 1
        fi
    else
        log_message "MySQL客户端未安装，跳过数据库连接测试"
        log_message "建议安装: yum install mysql -y"
        return 0
    fi
}

# 主函数
case "$1" in
    start)
        if check_tunnel; then
            log_message "SSH隧道已在运行中"
            exit 0
        fi
        
        stop_tunnel
        
        if start_tunnel; then
            if test_connection; then
                log_message "SSH隧道启动并测试成功"
                exit 0
            else
                log_message "SSH隧道启动成功但数据库连接测试失败"
                exit 1
            fi
        else
            log_message "SSH隧道启动失败"
            exit 1
        fi
        ;;
    
    stop)
        stop_tunnel
        log_message "SSH隧道已停止"
        ;;
    
    restart)
        stop_tunnel
        sleep 2
        if start_tunnel && test_connection; then
            log_message "SSH隧道重启成功"
            exit 0
        else
            log_message "SSH隧道重启失败"
            exit 1
        fi
        ;;
    
    status)
        if check_tunnel; then
            echo "SSH隧道正在运行"
            if test_connection; then
                echo "数据库连接正常"
            else
                echo "数据库连接异常"
            fi
            exit 0
        else
            echo "SSH隧道未运行"
            exit 1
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
        echo "用法: $0 {start|stop|restart|status|monitor}"
        echo ""
        echo "命令说明:"
        echo "  start   - 启动SSH隧道"
        echo "  stop    - 停止SSH隧道"
        echo "  restart - 重启SSH隧道"
        echo "  status  - 检查隧道状态"
        echo "  monitor - 持续监控并自动重连"
        echo ""
        echo "部署在192.0.2.20服务器上，连接云端数据库mysql.example.com"
        exit 1
        ;;
esac
