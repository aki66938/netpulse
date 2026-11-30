#!/usr/bin/env python3
"""
修复配置文件中重复的-backup后缀问题
解决 name 字段中出现 -backup-backup 的问题
"""

import json
import os
import sys
from pathlib import Path
import argparse

def fix_duplicate_backup_in_name(name: str) -> str:
    """
    修复name字段中重复的-backup后缀
    
    Args:
        name: 原始名称，可能包含重复后缀
        
    Returns:
        修复后的名称
    """
    if not name:
        return name
    
    # 移除重复的-backup后缀
    # 处理各种可能的情况：
    # - "xxx-backup-backup" -> "xxx-backup"
    # - "xxx-backup-backup-backup" -> "xxx-backup"
    # - "xxx-main-backup" -> "xxx-main" (如果type是main的话)
    
    # 移除末尾多余的-backup
    while name.endswith('-backup-backup'):
        name = name[:-7]  # 移除"-backup"
    
    return name

def analyze_config_file(file_path: Path) -> dict:
    """
    分析单个配置文件
    
    Returns:
        {
            'original': {...},
            'fixed': {...},
            'changed': bool,
            'issues': [...]
        }
    """
    try:
        with open(file_path, 'r', encoding='utf-8') as f:
            original_config = json.load(f)
        
        fixed_config = original_config.copy()
        issues = []
        changed = False
        
        # 检查name字段
        if 'name' in original_config:
            original_name = original_config['name']
            fixed_name = fix_duplicate_backup_in_name(original_name)
            
            if original_name != fixed_name:
                fixed_config['name'] = fixed_name
                issues.append(f"name: '{original_name}' -> '{fixed_name}'")
                changed = True
        
        # 检查type字段一致性
        device_type = original_config.get('type', 'unknown')
        name = fixed_config.get('name', '')
        
        # 如果type是backup，但name不以-backup结尾，添加提醒
        if device_type == 'backup' and name and not name.endswith('-backup'):
            issues.append(f"注意: type是'{device_type}'但name '{name}' 不以-backup结尾")
        
        # 如果type是main，但name包含-backup，添加提醒
        if device_type == 'main' and '-backup' in name:
            issues.append(f"注意: type是'{device_type}'但name '{name}' 包含-backup")
        
        return {
            'original': original_config,
            'fixed': fixed_config,
            'changed': changed,
            'issues': issues
        }
        
    except Exception as e:
        return {
            'error': str(e),
            'changed': False,
            'issues': [f"文件读取错误: {e}"]
        }

def fix_config_directory(config_dir: Path, dry_run: bool = False, backup: bool = True) -> dict:
    """
    修复整个配置目录
    
    Args:
        config_dir: 配置目录路径
        dry_run: 是否只检查不修改
        backup: 是否备份原文件
        
    Returns:
        修复结果统计
    """
    if not config_dir.exists() or not config_dir.is_dir():
        return {'error': f'配置目录不存在: {config_dir}'}
    
    results = {
        'total_files': 0,
        'changed_files': 0,
        'error_files': 0,
        'file_details': {},
        'summary': []
    }
    
    # 查找所有JSON配置文件
    json_files = list(config_dir.glob('*.json'))
    
    if not json_files:
        results['summary'].append('未找到任何JSON配置文件')
        return results
    
    results['total_files'] = len(json_files)
    
    for json_file in json_files:
        file_result = analyze_config_file(json_file)
        filename = json_file.name
        
        results['file_details'][filename] = file_result
        
        if 'error' in file_result:
            results['error_files'] += 1
            print(f"❌ {filename}: {file_result['error']}")
            continue
        
        if file_result['changed']:
            results['changed_files'] += 1
            
            print(f"🔧 {filename}:")
            for issue in file_result['issues']:
                print(f"   - {issue}")
            
            if not dry_run:
                # 备份原文件
                if backup:
                    backup_path = json_file.with_suffix('.json.backup')
                    json_file.replace(backup_path)
                    print(f"   📋 备份: {backup_path}")
                
                # 写入修复后的配置
                with open(json_file, 'w', encoding='utf-8') as f:
                    json.dump(file_result['fixed'], f, indent=2, ensure_ascii=False)
                print(f"   ✅ 已修复")
            else:
                print(f"   🔍 [预览模式] 需要修复")
        else:
            if file_result['issues']:
                print(f"⚠️  {filename}:")
                for issue in file_result['issues']:
                    print(f"   - {issue}")
            else:
                print(f"✅ {filename}: 无需修复")
    
    # 生成总结
    results['summary'].append(f"总文件数: {results['total_files']}")
    results['summary'].append(f"需要修复: {results['changed_files']}")
    results['summary'].append(f"错误文件: {results['error_files']}")
    results['summary'].append(f"正常文件: {results['total_files'] - results['changed_files'] - results['error_files']}")
    
    return results

def main():
    parser = argparse.ArgumentParser(description='修复采集器配置文件中重复的-backup后缀')
    parser.add_argument('config_dir', help='配置文件目录路径')
    parser.add_argument('--dry-run', action='store_true', help='只检查不修改（预览模式）')
    parser.add_argument('--no-backup', action='store_true', help='不备份原文件')
    parser.add_argument('--remote', help='远程服务器地址 (如: root@192.0.2.20)')
    
    args = parser.parse_args()
    
    config_dir = Path(args.config_dir)
    
    print("=" * 60)
    print("采集器配置文件 -backup 后缀修复工具")
    print("=" * 60)
    print(f"配置目录: {config_dir}")
    print(f"预览模式: {args.dry_run}")
    print(f"备份文件: {not args.no_backup}")
    print()
    
    # 如果指定了远程服务器，先同步文件
    if args.remote:
        print(f"🔄 从远程服务器同步配置文件: {args.remote}")
        import subprocess
        sync_cmd = f"scp -r {args.remote}:/usr/local/bin/conf/ ./remote_conf/"
        try:
            subprocess.run(sync_cmd, shell=True, check=True)
            config_dir = Path('./remote_conf')
            print(f"   ✅ 同步完成: {config_dir}")
        except subprocess.CalledProcessError as e:
            print(f"   ❌ 同步失败: {e}")
            return 1
        print()
    
    # 执行修复
    results = fix_config_directory(
        config_dir, 
        dry_run=args.dry_run, 
        backup=not args.no_backup
    )
    
    if 'error' in results:
        print(f"❌ 错误: {results['error']}")
        return 1
    
    print()
    print("=" * 60)
    print("修复结果统计:")
    for summary in results['summary']:
        print(f"  {summary}")
    
    if args.dry_run and results['changed_files'] > 0:
        print()
        print("💡 预览模式已完成，要执行实际修复请移除 --dry-run 参数")
    elif results['changed_files'] > 0:
        print()
        print("🎉 修复完成！")
        
        # 如果是远程同步的，询问是否推送回去
        if args.remote:
            push_back = input(f"\n是否将修复后的配置推送回 {args.remote}? (y/N): ")
            if push_back.lower() in ['y', 'yes']:
                push_cmd = f"scp -r {config_dir}/* {args.remote}:/usr/local/bin/conf/"
                try:
                    subprocess.run(push_cmd, shell=True, check=True)
                    print("   ✅ 推送完成")
                except subprocess.CalledProcessError as e:
                    print(f"   ❌ 推送失败: {e}")
                    return 1
    
    return 0

if __name__ == '__main__':
    sys.exit(main())