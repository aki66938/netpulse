#!/usr/bin/env python3
"""
NetPulse 线程性能测试脚本
测试不同线程数配置下的采集性能

使用方法:
python thread_performance_test.py
"""

import time
import sys
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
import subprocess
import psutil
import os

def simulate_snmp_collection(device_id, timeout=2):
    """模拟SNMP采集操作"""
    start_time = time.time()
    
    # 模拟网络延迟 (实际SNMP请求的主要耗时)
    time.sleep(timeout * 0.1)  # 模拟200ms网络延迟
    
    # 模拟少量CPU计算
    result = sum(i * i for i in range(1000))
    
    elapsed = time.time() - start_time
    return {
        'device_id': device_id,
        'result': result,
        'elapsed': elapsed,
        'thread_id': threading.get_ident()
    }

def test_thread_performance(device_count=14, max_workers_list=[1, 2, 4, 6, 8, 10, 12, 16, 20]):
    """测试不同线程数的性能"""
    print("=" * 80)
    print("NetPulse 线程性能测试")
    print("=" * 80)
    print(f"测试设备数: {device_count}")
    print(f"CPU核心数: {psutil.cpu_count()}")
    print(f"系统内存: {psutil.virtual_memory().total / (1024**3):.1f}GB")
    print("-" * 80)
    
    results = []
    
    for max_workers in max_workers_list:
        print(f"\n🧵 测试线程数: {max_workers}")
        
        # 记录系统资源
        cpu_before = psutil.cpu_percent(interval=1)
        memory_before = psutil.virtual_memory().percent
        
        start_time = time.time()
        thread_ids = set()
        
        with ThreadPoolExecutor(max_workers=max_workers) as executor:
            # 提交所有任务
            futures = {
                executor.submit(simulate_snmp_collection, f"device_{i}", 2): i 
                for i in range(device_count)
            }
            
            # 收集结果
            completed_tasks = []
            for future in as_completed(futures, timeout=30):
                result = future.result()
                completed_tasks.append(result)
                thread_ids.add(result['thread_id'])
        
        total_time = time.time() - start_time
        
        # 记录系统资源变化
        cpu_after = psutil.cpu_percent(interval=1)
        memory_after = psutil.virtual_memory().percent
        
        # 计算统计信息
        avg_task_time = sum(task['elapsed'] for task in completed_tasks) / len(completed_tasks)
        max_task_time = max(task['elapsed'] for task in completed_tasks)
        min_task_time = min(task['elapsed'] for task in completed_tasks)
        
        # 记录结果
        result = {
            'max_workers': max_workers,
            'total_time': total_time,
            'avg_task_time': avg_task_time,
            'max_task_time': max_task_time,
            'min_task_time': min_task_time,
            'actual_threads': len(thread_ids),
            'cpu_usage': (cpu_before + cpu_after) / 2,
            'memory_usage': (memory_before + memory_after) / 2,
            'throughput': device_count / total_time
        }
        results.append(result)
        
        # 打印结果
        print(f"  总耗时: {total_time:.2f}s")
        print(f"  平均任务耗时: {avg_task_time:.3f}s")
        print(f"  实际使用线程: {len(thread_ids)}")
        print(f"  吞吐量: {device_count / total_time:.2f} 设备/秒")
        print(f"  CPU使用率: {(cpu_before + cpu_after) / 2:.1f}%")
        
        time.sleep(1)  # 让系统恢复
    
    # 输出最佳配置建议
    print("\n" + "=" * 80)
    print("性能测试结果汇总")
    print("=" * 80)
    print(f"{'线程数':<8} {'总耗时(s)':<10} {'吞吐量':<12} {'CPU使用率':<10} {'推荐'}")
    print("-" * 80)
    
    best_performance = min(results, key=lambda x: x['total_time'])
    
    for result in results:
        is_best = result == best_performance
        recommendation = "⭐ 最佳" if is_best else ""
        print(f"{result['max_workers']:<8} {result['total_time']:<10.2f} "
              f"{result['throughput']:<12.2f} {result['cpu_usage']:<10.1f}% {recommendation}")
    
    return results, best_performance

def test_system_limits():
    """测试系统线程限制"""
    print("\n" + "=" * 80)
    print("系统线程限制测试")
    print("=" * 80)
    
    try:
        # 获取系统限制
        with open('/proc/sys/kernel/threads-max', 'r') as f:
            kernel_threads_max = int(f.read().strip())
        
        # 获取用户限制
        import resource
        user_process_limit = resource.getrlimit(resource.RLIMIT_NPROC)[0]
        
        print(f"内核最大线程数: {kernel_threads_max:,}")
        print(f"用户进程限制: {user_process_limit:,}")
        print(f"当前进程数: {len(psutil.pids())}")
        
        # 推荐配置
        cpu_count = psutil.cpu_count()
        print(f"\n💡 推荐配置 (基于{cpu_count}核心):")
        print(f"  保守配置: {cpu_count * 2} 线程")
        print(f"  标准配置: {cpu_count * 4} 线程") 
        print(f"  激进配置: {cpu_count * 6} 线程")
        
    except Exception as e:
        print(f"获取系统限制失败: {e}")

def monitor_actual_netpulse():
    """监控实际运行的 netpulse 进程"""
    print("\n" + "=" * 80)
    print("实际 NetPulse 进程监控")
    print("=" * 80)
    
    # 查找 netpulse 进程
    netpulse_processes = []
    for proc in psutil.process_iter(['pid', 'name', 'cmdline', 'num_threads']):
        try:
            if 'netpulse' in proc.info['name']:
                netpulse_processes.append(proc)
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue
    
    if not netpulse_processes:
        print("❌ 未找到运行中的 netpulse 进程")
        return
    
    for proc in netpulse_processes:
        print(f"PID: {proc.info['pid']}")
        print(f"进程名: {proc.info['name']}")
        print(f"线程数: {proc.info['num_threads']}")
        
        try:
            # 获取详细信息
            process = psutil.Process(proc.info['pid'])
            cpu_percent = process.cpu_percent(interval=1)
            memory_info = process.memory_info()
            
            print(f"CPU使用率: {cpu_percent:.1f}%")
            print(f"内存使用: {memory_info.rss / (1024**2):.1f}MB")
            print(f"虚拟内存: {memory_info.vms / (1024**2):.1f}MB")
            
            # 获取线程详情
            threads = process.threads()
            print(f"活跃线程数: {len(threads)}")
            
        except Exception as e:
            print(f"获取进程详情失败: {e}")
        
        print("-" * 40)

if __name__ == "__main__":
    print(f"开始测试... 时间: {datetime.now()}")
    
    # 1. 系统限制测试
    test_system_limits()
    
    # 2. 监控实际进程
    monitor_actual_netpulse()
    
    # 3. 性能基准测试
    print("\n⏳ 正在进行性能基准测试...")
    results, best = test_thread_performance()
    
    # 4. 输出建议
    print(f"\n🎯 推荐配置:")
    print(f"  最佳线程数: {best['max_workers']}")
    print(f"  预期性能: {best['throughput']:.2f} 设备/秒")
    print(f"  总采集时间: {best['total_time']:.2f} 秒")
    
    print(f"\n📝 配置文件修改建议:")
    print(f"  在 settings.toml 中设置:")
    print(f"  [snmp]")
    print(f"  max_workers = {best['max_workers']}")
    
    print(f"\n✅ 测试完成: {datetime.now()}")
