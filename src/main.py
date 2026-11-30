import sys

from src.config.env_loader import env
from src.runtime.app import build_app


def print_help():
    env.sync_version()
    current_version = env.get_version()
    print(f"NetPulse v{current_version} - SNMP数据采集器 (配置热更新版本)")
    print("\n使用方法:")
    print("  python -m src.main                    # 正常启动，等待到下一分钟开始")
    print("  python -m src.main --immediate        # 立即开始采集")
    print("  python -m src.main --now              # 立即开始采集（同--immediate）")
    print("  python -m src.main --help             # 显示此帮助信息")
    print("\n配置文件:")
    print("  - 支持JSON格式配置文件 (config.json)")
    print("  - 支持多设备文件模式 (/opt/netpulse/conf/*.json)")
    print("  - 自动热更新，无需重启程序")
    print("\n说明:")
    print("  - 正常模式下，程序会等待到下一个整分钟开始采集")
    print("  - 立即模式下，程序启动后立即开始第一次采集")
    print("  - 所有模式下，后续采集都会按照整分钟对齐")
    print("  - v1.0.1: 多线程并发采集，单设备故障不影响其他设备")
    print("  - v1.0.2: 配置热更新，支持JSON格式和多文件模式")


def main():
    if "--help" in sys.argv or "-h" in sys.argv:
        print_help()
        return

    app = build_app()
    immediate_start = "--immediate" in sys.argv or "--now" in sys.argv
    app.run_forever(immediate_start=immediate_start)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n程序被用户中断，正在清理资源...")
    except Exception as e:
        print(f"程序异常退出: {e}")
        sys.exit(1)
