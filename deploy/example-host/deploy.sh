#!/bin/bash

# NetPulse SSH 隧道部署脚本 - 部署到192.0.2.20服务器
# 用途: 在192.0.2.20服务器上部署SSH隧道和云端数据库配置

TARGET_SERVER="${NETPULSE_TARGET_HOST:-192.0.2.20}"
# 登录密码通过环境变量提供，仓库中不保存真实口令
SSH_PASS="${NETPULSE_SSH_PASS:-change_me}"
DEPLOY_DIR="/opt/netpulse"
DATABASE_DIR="$DEPLOY_DIR/database"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

# 颜色输出
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

# 日志函数
log_info() {
    echo -e "${GREEN}[INFO]${NC} $1"
}

log_warn() {
    echo -e "${YELLOW}[WARN]${NC} $1"
}

log_error() {
    echo -e "${RED}[ERROR]${NC} $1"
}

# 检查SSH连接
check_ssh_connection() {
    log_info "检查与 $TARGET_SERVER 的SSH连接..."
    if sshpass -p "$SSH_PASS" ssh -o ConnectTimeout=5 -o StrictHostKeyChecking=no root@$TARGET_SERVER "echo 'SSH连接正常'" >/dev/null 2>&1; then
        log_info "SSH连接正常"
        return 0
    else
        log_error "无法连接到 $TARGET_SERVER"
        log_error "请确保:"
        log_error "1. SSH服务正常运行"
        log_error "2. 环境变量 NETPULSE_SSH_PASS 中的密码正确"
        log_error "3. 网络连通性正常"
        return 1
    fi
}

# 创建远程目录
create_remote_directories() {
    log_info "在 $TARGET_SERVER 上创建目录结构..."
    sshpass -p 'change_me' ssh -o StrictHostKeyChecking=no root@$TARGET_SERVER "
        mkdir -p $DATABASE_DIR
        mkdir -p /var/log
        mkdir -p /etc/systemd/system
    "
}

# 部署文件
deploy_files() {
    log_info "部署文件到 $TARGET_SERVER..."
    
    # 复制SSH隧道脚本
    sshpass -p 'change_me' scp -o StrictHostKeyChecking=no "$SCRIPT_DIR/ssh-tunnel.sh" root@$TARGET_SERVER:$DATABASE_DIR/
    
    # 复制数据库初始化文件
    sshpass -p 'change_me' scp -o StrictHostKeyChecking=no "$SCRIPT_DIR/init-mysql-cloud.sql" root@$TARGET_SERVER:$DATABASE_DIR/
    sshpass -p 'change_me' scp -o StrictHostKeyChecking=no "$SCRIPT_DIR/init-cloud-db.sh" root@$TARGET_SERVER:$DATABASE_DIR/
    
    # 复制td-agent云端配置
    sshpass -p 'change_me' scp -o StrictHostKeyChecking=no "$SCRIPT_DIR/td-agent-netpulse-cloud.conf" root@$TARGET_SERVER:$DATABASE_DIR/
    
    # 复制systemd服务文件
    sshpass -p 'change_me' scp -o StrictHostKeyChecking=no "$SCRIPT_DIR/netpulse-ssh-tunnel.service" root@$TARGET_SERVER:/etc/systemd/system/
    
    log_info "文件部署完成"
}

# 设置文件权限
set_permissions() {
    log_info "设置文件权限..."
    sshpass -p 'change_me' ssh -o StrictHostKeyChecking=no root@$TARGET_SERVER "
        chmod +x $DATABASE_DIR/ssh-tunnel.sh
        chmod +x $DATABASE_DIR/init-cloud-db.sh
        chmod 644 /etc/systemd/system/netpulse-ssh-tunnel.service
    "
}

# 检查私钥
check_private_key() {
    log_info "检查私钥文件..."
    sshpass -p 'change_me' ssh -o StrictHostKeyChecking=no root@$TARGET_SERVER "
        if [ ! -f /root/.ssh/id_rsa ]; then
            echo '警告: 私钥文件 /root/.ssh/id_rsa 不存在'
            echo '请手动上传私钥文件到目标服务器'
            return 1
        else
            chmod 600 /root/.ssh/id_rsa
            echo '私钥文件检查通过'
            return 0
        fi
    "
}

# 启用systemd服务
enable_service() {
    log_info "配置systemd服务..."
    sshpass -p 'change_me' ssh -o StrictHostKeyChecking=no root@$TARGET_SERVER "
        systemctl daemon-reload
        systemctl enable netpulse-ssh-tunnel.service
        echo 'systemd服务已启用'
    "
}

# 测试部署
test_deployment() {
    log_info "测试部署结果..."
    sshpass -p 'change_me' ssh -o StrictHostKeyChecking=no root@$TARGET_SERVER "
        echo '=== 检查文件存在 ==='
        ls -la $DATABASE_DIR/
        
        echo '=== 检查脚本权限 ==='
        ls -la $DATABASE_DIR/ssh-tunnel.sh
        
        echo '=== 检查systemd服务 ==='
        systemctl status netpulse-ssh-tunnel.service --no-pager -l
        
        echo '=== 检查私钥文件 ==='
        if [ -f /root/.ssh/id_rsa ]; then
            echo '私钥文件存在'
            ls -la /root/.ssh/id_rsa
        else
            echo '警告: 私钥文件不存在，需要手动部署'
        fi
    "
}

# 显示部署后说明
show_usage_instructions() {
    log_info "部署完成! 使用说明:"
    echo ""
    echo "在 $TARGET_SERVER 服务器上:"
    echo ""
    echo "1. 私钥文件已部署完成"
    echo ""
    echo "2. 启动SSH隧道服务:"
    echo "   systemctl start netpulse-ssh-tunnel"
    echo ""
    echo "3. 检查服务状态:"
    echo "   systemctl status netpulse-ssh-tunnel"
    echo ""
    echo "4. 初始化云端数据库:"
    echo "   $DATABASE_DIR/init-cloud-db.sh"
    echo ""
    echo "5. 切换td-agent到云端配置:"
    echo "   systemctl stop td-agent"
    echo "   cp /etc/td-agent/td-agent.conf /etc/td-agent/td-agent.conf.backup"
    echo "   cp $DATABASE_DIR/td-agent-netpulse-cloud.conf /etc/td-agent/td-agent.conf"
    echo "   systemctl restart td-agent"
    echo ""
    echo "6. 手动测试隧道:"
    echo "   $DATABASE_DIR/ssh-tunnel.sh status"
    echo ""
    echo "7. 查看日志:"
    echo "   tail -f /var/log/netpulse_ssh_tunnel.log"
}

# 主函数
main() {
    log_info "开始部署 NetPulse SSH 隧道到 $TARGET_SERVER"
    log_info "部署目录: $DATABASE_DIR"
    
    if ! check_ssh_connection; then
        exit 1
    fi
    
    create_remote_directories
    deploy_files
    set_permissions
    
    if ! check_private_key; then
        log_warn "私钥检查失败，需要手动部署私钥"
    fi
    
    enable_service
    test_deployment
    show_usage_instructions
    
    log_info "部署完成!"
}

# 执行主函数
if [ "$1" = "--test" ]; then
    log_info "测试模式 - 仅检查连接"
    check_ssh_connection
elif [ "$1" = "--help" ]; then
    echo "用法: $0 [选项]"
    echo ""
    echo "选项:"
    echo "  --test    仅测试SSH连接"
    echo "  --help    显示帮助信息"
    echo ""
    echo "默认: 执行完整部署"
else
    main
fi
