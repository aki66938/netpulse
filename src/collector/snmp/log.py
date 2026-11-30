import logging
from logging.handlers import RotatingFileHandler
from typing import Optional
import os
from pathlib import Path

# 配置：是否启用备份轮换机制（默认关闭，减少文件数量）
ENABLE_BACKUP_ROTATION = False
BACKUP_COUNT = 3  # 保留的备份文件数量

# v1.0.7: 主程序日志轮转配置
LOG_MAX_BYTES = 10 * 1024 * 1024  # 10MB
LOG_BACKUP_COUNT = 10              # 保留最近10个备份文件

def get_logger(name: str, log_file: Optional[str] = None, level: int = logging.DEBUG) -> logging.Logger:
    """
    v1.0.7: 升级日志系统，支持主程序日志轮转
    - 主程序日志(netpulse_stat.log): 使用RotatingFileHandler，10MB转切，保留10个备份
    - 其他日志: 保持原有行为
    """
    logger = logging.getLogger(name)
    logger.setLevel(level)
    formatter = logging.Formatter('[%(asctime)s] %(process)d  %(levelname)-8s %(filename)s[line:%(lineno)d] %(message)s')
    
    if not logger.handlers:
        # 控制台输出
        ch = logging.StreamHandler()
        ch.setFormatter(formatter)
        logger.addHandler(ch)
        
        # 文件输出
        if log_file:
            Path(os.path.dirname(log_file)).mkdir(parents=True, exist_ok=True)
            
            # v1.0.7: 主程序日志使用轮转机制
            if 'netpulse_stat.log' in log_file:
                # 使用RotatingFileHandler实现日志轮转
                fh = RotatingFileHandler(
                    filename=log_file,
                    maxBytes=LOG_MAX_BYTES,      # 10MB
                    backupCount=LOG_BACKUP_COUNT, # 保留10个备份
                    encoding='utf-8'
                )
                logger.info(f"主程序日志轮转已启用: {log_file} (最大{LOG_MAX_BYTES//1024//1024}MB, 保留{LOG_BACKUP_COUNT}个备份)")
            else:
                # 其他日志使用普通FileHandler
                fh = logging.FileHandler(log_file, encoding='utf-8')
            
            fh.setFormatter(formatter)
            logger.addHandler(fh)
    
    return logger
