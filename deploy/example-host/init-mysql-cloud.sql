-- NetPulse 云端数据库初始化脚本
-- 创建时间: 2025-07-24
-- 用途: 初始化云端MySQL数据库和表结构
-- 连接方式: SSH隧道 -> 127.0.0.1:3307
-- 数据库: netpulse_cloud
-- 用户: netpulse_cloud / change_me

-- 使用云端数据库
USE netpulse_cloud;

-- 删除已存在的表 (重置时使用)
-- DROP TABLE IF EXISTS traffic_data;

-- 创建采集数据表
CREATE TABLE IF NOT EXISTS traffic_data (
    id BIGINT AUTO_INCREMENT PRIMARY KEY COMMENT '自增主键',
    sn VARCHAR(50) NOT NULL COMMENT '设备序列号',
    device_name VARCHAR(100) NOT NULL COMMENT '设备名称',
    target_ip VARCHAR(45) NOT NULL COMMENT '目标IP地址', 
    sys_name VARCHAR(100) NOT NULL COMMENT '系统名称',
    service_size BIGINT NOT NULL COMMENT '服务大小(字节)',
    cache_size BIGINT NOT NULL COMMENT '缓存大小(字节)',
    type VARCHAR(20) NOT NULL COMMENT '数据类型',
    create_time DATETIME NOT NULL COMMENT '数据创建时间',
    insert_time TIMESTAMP DEFAULT CURRENT_TIMESTAMP COMMENT '数据插入时间',
    
    -- 索引优化
    INDEX idx_sn (sn) COMMENT '设备序列号索引',
    INDEX idx_target_ip (target_ip) COMMENT '目标IP索引', 
    INDEX idx_create_time (create_time) COMMENT '创建时间索引',
    INDEX idx_insert_time (insert_time) COMMENT '插入时间索引',
    INDEX idx_type (type) COMMENT '数据类型索引'
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='采集数据表';

-- 验证表创建
SHOW TABLES;
DESCRIBE traffic_data;

-- 显示表索引
SHOW INDEX FROM traffic_data;
