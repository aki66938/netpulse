#!/bin/bash

# 远程修复备节点配置文件中重复的-backup后缀
# 使用密码认证连接到备节点

REMOTE_HOST="192.0.2.20"
REMOTE_USER="root"
REMOTE_PASS="${NETPULSE_SSH_PASS:-change_me}"
REMOTE_CONF_DIR="/usr/local/bin/conf"

echo "============================================================"
echo "远程修复采集器配置文件 -backup 后缀工具"
echo "============================================================"
echo "目标服务器: $REMOTE_USER@$REMOTE_HOST"
echo "配置目录: $REMOTE_CONF_DIR"
echo ""

# 1. 同步远程配置文件到本地
echo "🔄 步骤1: 同步远程配置文件..."
mkdir -p remote_backup_conf
if sshpass -p "$REMOTE_PASS" scp -o StrictHostKeyChecking=no -r $REMOTE_USER@$REMOTE_HOST:$REMOTE_CONF_DIR/* ./remote_backup_conf/; then
    echo "   ✅ 同步成功"
else
    echo "   ❌ 同步失败"
    exit 1
fi

# 2. 备份原始配置
echo ""
echo "📋 步骤2: 备份原始配置..."
cp -r remote_backup_conf remote_backup_conf.original
echo "   ✅ 本地备份完成: remote_backup_conf.original"

# 3. 执行修复
echo ""
echo "🔧 步骤3: 执行配置修复..."
if python3 fix_duplicate_backup.py remote_backup_conf --no-backup; then
    echo "   ✅ 配置修复完成"
else
    echo "   ❌ 配置修复失败"
    exit 1
fi

# 4. 显示修复结果对比
echo ""
echo "📊 步骤4: 修复结果对比..."
echo "修复前后对比（仅显示有变化的文件）:"
for file in remote_backup_conf/*.json; do
    filename=$(basename "$file")
    original_file="remote_backup_conf.original/$filename"
    
    if [ -f "$original_file" ]; then
        # 检查name字段是否有变化
        original_name=$(python3 -c "import json; print(json.load(open('$original_file')).get('name', ''))" 2>/dev/null)
        fixed_name=$(python3 -c "import json; print(json.load(open('$file')).get('name', ''))" 2>/dev/null)
        
        if [ "$original_name" != "$fixed_name" ]; then
            echo "  🔧 $filename:"
            echo "     修复前: $original_name"
            echo "     修复后: $fixed_name"
        fi
    fi
done

# 5. 询问是否推送到远程
echo ""
read -p "是否将修复后的配置推送到远程服务器 $REMOTE_HOST? (y/N): " confirm

if [[ $confirm =~ ^[Yy]$ ]]; then
    echo ""
    echo "🚀 步骤5: 推送修复后的配置..."
    
    # 先备份远程原始配置
    echo "   📋 备份远程原始配置..."
    sshpass -p "$REMOTE_PASS" ssh -o StrictHostKeyChecking=no $REMOTE_USER@$REMOTE_HOST "cp -r $REMOTE_CONF_DIR ${REMOTE_CONF_DIR}.backup-$(date +%Y%m%d_%H%M%S)"
    
    # 推送修复后的配置
    echo "   📤 推送修复后的配置..."
    if sshpass -p "$REMOTE_PASS" scp -o StrictHostKeyChecking=no remote_backup_conf/* $REMOTE_USER@$REMOTE_HOST:$REMOTE_CONF_DIR/; then
        echo "   ✅ 推送成功"
        
        # 验证远程配置
        echo "   🔍 验证远程配置..."
        remote_check=$(sshpass -p "$REMOTE_PASS" ssh -o StrictHostKeyChecking=no $REMOTE_USER@$REMOTE_HOST "ls -la $REMOTE_CONF_DIR/*.json | wc -l")
        local_count=$(ls -1 remote_backup_conf/*.json | wc -l)
        echo "   📊 远程文件数: $remote_check, 本地文件数: $local_count"
        
        if [ "$remote_check" -eq "$local_count" ]; then
            echo "   ✅ 文件数量匹配"
        else
            echo "   ⚠️  文件数量不匹配，请检查"
        fi
        
        echo ""
        echo "🎉 修复完成！建议重启 netpulse 服务:"
        echo "   ssh $REMOTE_USER@$REMOTE_HOST 'systemctl restart netpulse'"
        
    else
        echo "   ❌ 推送失败"
        exit 1
    fi
else
    echo ""
    echo "📁 修复后的配置已保存在本地: remote_backup_conf/"
    echo "📁 原始配置备份: remote_backup_conf.original/"
    echo ""
    echo "如需手动推送，可执行:"
    echo "  sshpass -p '$REMOTE_PASS' scp remote_backup_conf/* $REMOTE_USER@$REMOTE_HOST:$REMOTE_CONF_DIR/"
fi

echo ""
echo "============================================================"
echo "修复操作完成"
echo "============================================================"
