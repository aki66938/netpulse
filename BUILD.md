# NetPulse 编译指南

## 快速开始

```bash
# 克隆仓库
git clone git@github.com:example-org/netpulse.git
cd netpulse

# 自动编译（检测当前系统）
./build.sh

# 清理所有文件后编译
./build.sh --clean-all
```

## 编译脚本特性

### 🔍 自动系统检测
脚本会自动检测当前操作系统并为编译产物添加对应后缀：

| 操作系统 | 检测结果示例 | 二进制文件名 |
|---------|-------------|-------------|
| CentOS 7 | `centos7-x64` | `netpulse-centos7-x64` |
| CentOS 8 | `centos8-x64` | `netpulse-centos8-x64` |
| Rocky Linux 9 | `rocky9-x64` | `netpulse-rocky9-x64` |
| AlmaLinux 9 | `alma9-x64` | `netpulse-alma9-x64` |
| RHEL 8 | `rhel8-x64` | `netpulse-rhel8-x64` |
| Ubuntu 20.04 | `ubuntu20-x64` | `netpulse-ubuntu20-x64` |
| Ubuntu 22.04 | `ubuntu22-x64` | `netpulse-ubuntu22-x64` |
| Debian 11 | `debian11-x64` | `netpulse-debian11-x64` |
| Fedora 38 | `fedora38-x64` | `netpulse-fedora38-x64` |
| macOS 13 | `macos13-x64` | `netpulse-macos13-x64` |
| 未知系统 | `linux-x64` | `netpulse-linux-x64` |

### 🏗️ 架构支持
- `x64` - x86_64 (主流服务器)
- `x86` - i386/i686 (32位系统)
- `arm64` - aarch64 (ARM64服务器)
- `arm` - armv7l (ARM32设备)

## 编译示例

### Rocky Linux 9 编译
```bash
[INFO] 检测到操作系统: rocky9-x64
[INFO] 应用版本: v1.1.3
[STEP] 开始编译 NetPulse v1.1.3 for rocky9-x64...
[INFO] 二进制文件: dist/netpulse-rocky9-x64 (大小: 22M)
```

### CentOS 7 编译
```bash
[INFO] 检测到操作系统: centos7-x64
[INFO] 应用版本: v1.1.3
[STEP] 开始编译 NetPulse v1.1.3 for centos7-x64...
[INFO] 二进制文件: dist/netpulse-centos7-x64 (大小: 22M)
```

## 部署使用

### 多平台部署
```bash
# 将对应平台的二进制文件部署到目标服务器
scp dist/netpulse-centos7-x64 root@build-host-a:/usr/local/bin/netpulse
scp dist/netpulse-rocky9-x64 root@build-host-b:/usr/local/bin/netpulse
scp dist/netpulse-ubuntu20-x64 root@build-host-c:/usr/local/bin/netpulse
```

### 本地测试
编译脚本会自动创建符号链接 `dist/netpulse` 指向当前平台的二进制文件：
```bash
./dist/netpulse --help
./dist/netpulse --immediate
```

## 编译选项

### 标准编译
```bash
./build.sh
```

### 清理编译
```bash
# 清理build目录后编译
./build.sh --clean-all
```

### 跳过测试
```bash
# 编译完成后跳过启动测试
./build.sh --skip-test
```

### 帮助信息
```bash
./build.sh --help
```

## 依赖要求

### 系统要求
- Python 3.8+
- pip3

### 自动安装依赖
脚本会自动检查并安装以下依赖：
- PyInstaller (用于编译)

### 手动安装依赖
```bash
# CentOS/RHEL/Rocky/Alma
yum install -y python3 python3-pip
python3 -m pip install pyinstaller

# Ubuntu/Debian  
apt update && apt install -y python3 python3-pip
python3 -m pip install pyinstaller

# macOS
brew install python3
python3 -m pip install pyinstaller
```

## 编译产物

### 文件结构
```
dist/
├── netpulse -> netpulse-rocky9-x64    # 符号链接（本地测试用）
└── netpulse-rocky9-x64                # 带平台标识的二进制文件
```

### 文件信息
- **大小**: ~22MB (包含Python运行时)
- **类型**: 单一可执行文件，无需额外依赖
- **权限**: 自动设置执行权限 (755)

## 故障排除

### 常见问题

**1. Python版本过低**
```bash
[ERROR] Python3 未安装，请先安装 Python3
```
解决：安装Python 3.8+

**2. PyInstaller未安装**
```bash
[WARN] PyInstaller 未安装，正在安装...
```
解决：脚本会自动安装，如失败请手动安装

**3. 编译失败**
```bash
[ERROR] PyInstaller 编译失败
```
解决：检查源码完整性，确保所有依赖文件存在

**4. 权限问题**
```bash
chmod: 无法访问 'build.sh': 没有那个文件或目录
```
解决：
```bash
chmod +x build.sh
```

### 调试模式
查看详细编译日志：
```bash
python3 -m PyInstaller --onefile --name netpulse-$(uname -s)-$(uname -m) src/main.py --log-level DEBUG
```

## 版本管理

### 版本号
版本号从 `VERSION` 文件读取，格式为 `x.y.z`

### 更新版本
```bash
echo "1.2.0" > VERSION
./build.sh
```

### 多版本管理
不同版本的二进制文件可以同时存在：
```
dist/
├── netpulse-v1.1.3-rocky9-x64
├── netpulse-v1.2.0-rocky9-x64
└── netpulse-v1.2.0-centos7-x64
```

## 性能优化

### 编译优化
- 使用 `--onefile` 模式减少文件数量
- 自动包含必要的配置文件
- 排除不必要的Python模块

### 运行时优化
- 编译后的程序启动速度约2-3秒
- 内存占用约50-100MB
- 无需Python环境，可独立运行

## 更多信息

- 源码仓库: https://github.com/example-org/netpulse
- 问题反馈: GitHub Issues
- 技术文档: `doc/` 目录
