# NetPulse 快速部署指南

**版本**: v1.1.3 → v1.1.4  
**日期**: 2025年8月8日  

## 🚀 快速部署步骤

### 1. 数据库准备
```sql
-- 在生产数据库执行
USE your_database_name;

-- 添加missing_point字段
ALTER TABLE traffic_data ADD COLUMN missing_point VARCHAR(10) DEFAULT '' 
COMMENT '丢失数据点标记，如"23"表示第2、3分钟点丢失';

-- 添加查询索引
ALTER TABLE traffic_data ADD INDEX idx_missing_point (missing_point);

-- 验证字段添加成功
DESCRIBE traffic_data;
```

### 2. 应用部署
```bash
# 备份当前版本
cp -r /path/to/current/netpulse /path/to/backup/netpulse_v1.1.3_backup

# 部署新版本
cd /path/to/netpulse
git pull origin main  # 或上传新版本文件

# 检查配置文件
cat settings.toml | grep -A 5 "\[data_repair\]"

# 重启服务
systemctl restart netpulse  # 或对应的服务管理命令
```

### 3. 功能验证
```bash
# 检查数据修复配置
python -c "
import sys; sys.path.append('.')
from src.config.env_loader import env
print('数据修复启用:', env.get('data_repair', 'enable_repair', True))
print('最小修复点数:', env.get('data_repair', 'min_points_for_repair', 2))
print('最大丢失点数:', env.get('data_repair', 'max_missing_points', 3))
"

# 运行单元测试
python -m unittest discover -s tests -t .

# 检查日志输出
tail -f log/netpulse_stat.log
```

## 📊 监控验证

### 1. 数据质量监控
```sql
-- 查看最新数据的missing_point分布
SELECT 
    missing_point, 
    COUNT(*) as count,
    ROUND(COUNT(*) * 100.0 / (SELECT COUNT(*) FROM traffic_data WHERE create_time >= DATE_SUB(NOW(), INTERVAL 1 HOUR)), 2) as percentage
FROM traffic_data 
WHERE create_time >= DATE_SUB(NOW(), INTERVAL 1 HOUR)
GROUP BY missing_point
ORDER BY count DESC;
```

### 2. 设备健康度监控  
```sql
-- 各设备数据完整率
SELECT 
    sn,
    COUNT(*) as total_records,
    SUM(CASE WHEN missing_point = '' THEN 1 ELSE 0 END) as complete_records,
    ROUND(SUM(CASE WHEN missing_point = '' THEN 1 ELSE 0 END) * 100.0 / COUNT(*), 2) as completeness_rate
FROM traffic_data
WHERE create_time >= DATE_SUB(NOW(), INTERVAL 24 HOUR)
  AND sn LIKE 'BJ-%'  -- 重点关注BJ设备
GROUP BY sn
ORDER BY completeness_rate ASC
LIMIT 10;
```

### 3. 故障模式分析
```sql
-- 查看疑似设备故障记录
SELECT sn, create_time, missing_point, service_size, cache_size
FROM traffic_data 
WHERE missing_point REGEXP '(234|345|2345|1234|12345)'  -- 连续失败模式
  AND create_time >= DATE_SUB(NOW(), INTERVAL 4 HOUR)
ORDER BY create_time DESC
LIMIT 20;
```

## 🔍 问题排查

### 1. 数据修复未生效
**检查项**:
- settings.toml中enable_repair是否为true
- 日志中是否有"检测到数据丢失"记录
- missing_point字段是否正确记录

**排查命令**:
```bash
# 检查配置
grep -A 5 "data_repair" settings.toml

# 检查修复日志
grep "数据修复\|数据丢失" log/netpulse_stat.log | tail -10
```

### 2. 设备故障误判
**现象**: 网络丢包被误判为设备故障
**排查**:
```bash
# 查看故障判断日志
grep "疑似设备故障\|consecutive_failure" log/netpulse_stat.log | tail -10

# 检查失败模式
grep "失败模式分析" log/netpulse_stat.log | tail -10
```

**调整**: 可在settings.toml中调整参数
```toml
[data_repair]
skip_device_fault_repair = false  # 临时禁用故障跳过
max_missing_points = 4            # 增加允许丢失点数
```

### 3. 日志量过大
**检查**:
```bash
# 统计日志量
wc -l log/netpulse_stat.log
grep "检测到数据丢失" log/netpulse_stat.log | wc -l
```

**说明**: 正常情况下只有在检测到数据丢失时才输出分析日志

## ⚡ 性能影响评估

### 预期影响
- **CPU**: 增加约5-10%（故障模式分析）
- **内存**: 增加约10MB（数据质量追踪）
- **日志**: 异常情况下增加，正常情况下减少
- **数据库**: 新增1个字段，影响微小

### 监控指标
```bash
# CPU和内存使用率
top -p $(pgrep -f "python.*main.py")

# 磁盘使用
du -sh log/
df -h
```

## 🎯 成功标准

### 1. 功能正确性
- ✅ 完整数据时missing_point为空字符串
- ✅ 分散丢包时正确修复数据
- ✅ 连续故障时跳过修复
- ✅ 日志只在异常时输出

### 2. 性能稳定性
- ✅ 5分钟聚合正常输出
- ✅ 系统负载无明显增加
- ✅ 数据库查询性能正常

### 3. 业务效果
- ✅ BJ-设备异常数据明显减少
- ✅ 数据质量可追踪和监控
- ✅ 设备故障能及时识别

## 📞 应急处理

### 如果出现问题需要回滚
```bash
# 1. 停止服务
systemctl stop netpulse

# 2. 恢复备份
rm -rf /path/to/current/netpulse
cp -r /path/to/backup/netpulse_v1.1.3_backup /path/to/current/netpulse

# 3. 重启服务
systemctl start netpulse

# 4. 数据库回滚（如果需要）
ALTER TABLE traffic_data DROP INDEX idx_missing_point;
ALTER TABLE traffic_data DROP COLUMN missing_point;
```

### 联系支持
- 测试脚本: `test_*.py`
- 演示脚本: `demo_*.py`

---

**部署负责人**: _______________  
**验收负责人**: _______________  
**部署时间**: _______________
