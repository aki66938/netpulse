# 配置文件 -backup 后缀修复指南

## 问题描述

在数据库中发现设备名称出现重复的 `-backup` 后缀：
```
SH-node-g-01-backup-backup  # 错误：重复后缀
TJ-node-a-backup-backup   # 错误：重复后缀
```

**根本原因：** 配置文件中的 `name` 字段已经手动添加了 `-backup-backup` 后缀，这是不必要的。

## 正确的配置格式

```json
{
  "name": "BJ-node-e-backup",     // ✅ 正确：只有一个 -backup
  "type": "backup",                // ✅ 类型字段已经表明是备节点
  "target_ip": "198.51.100.33",
  "target_port": 161,
  "ifindex": 48,
  "community": "public",
  "version": "2c",
  "mode": "switch"
}
```

## 快速修复方案

### 方案一：一键远程修复（推荐）

```bash
# 执行自动修复脚本
./fix_remote_backup.sh
```

这个脚本会：
1. 🔄 自动同步远程配置文件
2. 📋 备份原始配置  
3. 🔧 修复重复后缀
4. 📊 显示修复对比
5. 🚀 询问是否推送到远程服务器

### 方案二：手动修复

1. **同步配置文件到本地**
```bash
sshpass -p '<your-password>' scp -r root@192.0.2.20:/usr/local/bin/conf/ ./remote_conf/
```

2. **执行修复（预览模式）**
```bash
./fix_duplicate_backup.py remote_conf --dry-run
```

3. **执行实际修复**
```bash
./fix_duplicate_backup.py remote_conf
```

4. **推送回远程服务器**
```bash
sshpass -p '<your-password>' scp remote_conf/* root@192.0.2.20:/usr/local/bin/conf/
```

## 修复效果

### 修复前
```
name: "BJ-node-e-backup-backup"    // ❌ 重复后缀
type: "backup"
```
↓ **数据库中显示**
```
device_name: "BJ-node-e-backup-backup"  // ❌ 重复显示
```

### 修复后  
```
name: "BJ-node-e-backup"           // ✅ 正确格式
type: "backup"
```
↓ **数据库中显示**
```
device_name: "BJ-node-e-backup"       // ✅ 正确显示
```

## 主节点部署时的注意事项

当从备节点复制配置到主节点时：

```bash
# 1. 复制并修复后缀问题
./fix_duplicate_backup.py /usr/local/bin/conf

# 2. 调整节点类型
cd /usr/local/bin/conf
sed -i 's/"type": "backup"/"type": "main"/g' *.json
sed -i 's/-backup"/-main"/g' *.json

# 3. 验证修复结果
grep -h "name\|type" *.json | head -10
```

**期望结果：**
```json
"name": "BJ-node-e-main",     // ✅ 主节点正确格式
"type": "main",                // ✅ 主节点类型
```

## 验证修复效果

### 1. 检查配置文件
```bash
# 检查是否还有重复后缀
grep -r "backup-backup" /usr/local/bin/conf/
# 应该没有输出

# 检查name和type字段一致性
python3 -c "
import json, glob
for file in glob.glob('/usr/local/bin/conf/*.json'):
    with open(file) as f:
        config = json.load(f)
        name = config.get('name', '')
        type_val = config.get('type', '')
        print(f'{file}: name={name}, type={type_val}')
"
```

### 2. 检查数据库输出
重启服务后，检查新的数据库记录：
```bash
systemctl restart netpulse
# 等待5分钟后检查数据库
```

**期望的数据库记录格式：**
```
device_name: "BJ-node-e-backup"      // ✅ 单一后缀
type: "backup"                     // ✅ 正确类型
```

## 工具说明

### fix_duplicate_backup.py
- **功能：** 智能检测并修复重复的 `-backup` 后缀  
- **特性：** 支持预览模式、自动备份、批量处理
- **用法：** `./fix_duplicate_backup.py <配置目录> [--dry-run] [--no-backup]`

### fix_remote_backup.sh  
- **功能：** 一键修复远程服务器配置文件
- **特性：** 自动同步、备份、修复、推送
- **用法：** `./fix_remote_backup.sh`

## 故障排除

### 问题1：修复后数据库中仍有重复后缀
**原因：** 需要重启 netpulse 服务使新配置生效
```bash
systemctl restart netpulse
```

### 问题2：某些配置文件没有被修复
**原因：** 可能存在其他格式的重复，如 `-backup-main`
**解决：** 手动检查并修复特殊情况

### 问题3：修复后服务无法启动
**原因：** 配置格式错误或文件权限问题
**解决：** 
```bash
# 检查配置文件语法
python3 -m json.tool /usr/local/bin/conf/xxx.json

# 检查文件权限
chmod 644 /usr/local/bin/conf/*.json
```

## 总结

这个 `-backup-backup` 重复后缀问题是配置文件手动编辑时产生的。通过自动化修复工具，可以：

1. ✅ 快速识别并修复所有重复后缀
2. ✅ 保持配置文件格式和权限不变  
3. ✅ 自动备份原始配置防止意外
4. ✅ 支持批量处理和远程操作
5. ✅ 确保主备节点配置的一致性

修复后，数据库中的 `device_name` 字段将显示正确的单一后缀格式，解决数据展示异常问题。
