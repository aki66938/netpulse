#!/bin/bash

# NetPulse CentOS 7 修复版编译脚本
# 解决 PyInstaller 在 CentOS 7 上的 Python 共享库问题

set -e

# 颜色输出
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m'

log_info() {
    echo -e "${GREEN}[INFO]${NC} $1"
}

log_warn() {
    echo -e "${YELLOW}[WARN]${NC} $1"
}

log_error() {
    echo -e "${RED}[ERROR]${NC} $1"
}

log_step() {
    echo -e "${BLUE}[STEP]${NC} $1"
}

# 检测操作系统
detect_os() {
    local os_name=""
    local os_version=""
    local arch=""
    
    arch=$(uname -m)
    case $arch in
        x86_64) arch="x64" ;;
        i386|i686) arch="x86" ;;
        aarch64) arch="arm64" ;;
        armv7l) arch="arm" ;;
        *) arch="unknown" ;;
    esac
    
    if [[ -f /etc/redhat-release ]]; then
        if grep -q "CentOS Linux release 7" /etc/redhat-release; then
            os_name="centos"
            os_version="7"
        elif grep -q "CentOS" /etc/redhat-release; then
            os_name="centos"
            os_version=$(grep -oE '[0-9]+' /etc/redhat-release | head -1)
        fi
    fi
    
    echo "${os_name}${os_version}-${arch}"
}

# 修复 CentOS 7 Python 共享库问题
fix_centos7_python() {
    log_step "修复 CentOS 7 Python 共享库问题..."
    
    # 方案1: 尝试安装 python3-devel
    if command -v yum &> /dev/null; then
        log_info "尝试安装 python3-devel..."
        if yum install -y python3-devel 2>/dev/null; then
            log_info "python3-devel 安装成功"
            return 0
        else
            log_warn "python3-devel 安装失败，尝试其他方案..."
        fi
    fi
    
    # 方案2: 使用系统 Python3
    if command -v python3 &> /dev/null && [[ $(which python3) != *"python39"* ]]; then
        log_info "检测到系统 Python3，尝试使用系统版本..."
        PYTHON_CMD="python3"
        return 0
    fi
    
    # 方案3: 使用 Nuitka 作为备选方案
    log_warn "PyInstaller 不兼容，尝试使用 Nuitka..."
    if ! python3 -c "import nuitka" 2>/dev/null; then
        log_info "安装 Nuitka..."
        python3 -m pip install nuitka
    fi
    
    USE_NUITKA=true
    return 0
}

# 使用 Nuitka 编译
compile_with_nuitka() {
    local platform_id="$1"
    local app_version="$2"
    
    log_step "使用 Nuitka 编译 NetPulse v${app_version} for ${platform_id}..."
    
    local binary_name="netpulse-${platform_id}"
    
    # Nuitka 编译命令
    python3 -m nuitka \
        --standalone \
        --onefile \
        --output-filename="$binary_name" \
        --output-dir=dist \
        --include-data-file=settings.toml=settings.toml \
        --include-data-file=VERSION=VERSION \
        src/main.py
    
    if [[ -f "dist/$binary_name" ]]; then
        log_info "Nuitka 编译成功！"
        chmod +x "dist/$binary_name"
        
        # 创建符号链接
        cd dist
        ln -sf "$binary_name" netpulse
        cd ..
        
        return 0
    else
        log_error "Nuitka 编译失败"
        return 1
    fi
}

# 使用 PyInstaller 编译
compile_with_pyinstaller() {
    local platform_id="$1"
    local app_version="$2"
    
    log_step "使用 PyInstaller 编译 NetPulse v${app_version} for ${platform_id}..."
    
    local binary_name="netpulse-${platform_id}"
    
    # PyInstaller 编译命令
    python3 -m PyInstaller \
        --onefile \
        --name "$binary_name" \
        --add-data "settings.toml:." \
        --add-data "VERSION:." \
        --distpath "dist" \
        --workpath "build" \
        --specpath "." \
        src/main.py
    
    if [[ -f "dist/$binary_name" ]]; then
        log_info "PyInstaller 编译成功！"
        chmod +x "dist/$binary_name"
        
        # 创建符号链接
        cd dist
        ln -sf "$binary_name" netpulse
        cd ..
        
        return 0
    else
        log_error "PyInstaller 编译失败"
        return 1
    fi
}

# 主函数
main() {
    echo "======================================"
    echo "NetPulse CentOS 7 修复版编译脚本"
    echo "======================================"
    
    # 检测平台
    local platform_id=$(detect_os)
    log_info "检测到操作系统: $platform_id"
    
    # 获取版本号
    local app_version="unknown"
    if [[ -f "VERSION" ]]; then
        app_version=$(cat VERSION | tr -d '[:space:]')
    fi
    log_info "应用版本: v$app_version"
    
    # 设置默认 Python 命令
    PYTHON_CMD="python3"
    USE_NUITKA=false
    
    # 检查 Python
    if ! command -v python3 &> /dev/null; then
        log_error "Python3 未安装"
        exit 1
    fi
    
    local python_version=$(python3 --version | cut -d' ' -f2)
    log_info "检测到 Python 版本: $python_version"
    
    # 清理旧文件
    log_step "清理旧的编译文件..."
    rm -rf build dist *.spec
    mkdir -p dist
    
    # 检查并修复 CentOS 7 问题
    if [[ "$platform_id" == "centos7-x64" ]]; then
        # 先尝试 PyInstaller
        log_step "检查 PyInstaller 兼容性..."
        if ! python3 -c "import PyInstaller" 2>/dev/null; then
            log_info "安装 PyInstaller..."
            python3 -m pip install pyinstaller
        fi
        
        # 测试 PyInstaller 是否能正常工作
        if python3 -c "
import PyInstaller.building.build_main
try:
    # 简单测试是否能找到 Python 共享库
    from PyInstaller.building.utils import get_python_library
    get_python_library()
    print('PyInstaller 兼容')
except:
    print('PyInstaller 不兼容')
    exit(1)
" 2>/dev/null; then
            log_info "PyInstaller 兼容，使用 PyInstaller 编译"
        else
            log_warn "PyInstaller 不兼容，切换到 Nuitka"
            fix_centos7_python
        fi
    else
        # 非 CentOS 7，正常使用 PyInstaller
        if ! python3 -c "import PyInstaller" 2>/dev/null; then
            log_info "安装 PyInstaller..."
            python3 -m pip install pyinstaller
        fi
    fi
    
    # 执行编译
    if [[ "$USE_NUITKA" == "true" ]]; then
        if compile_with_nuitka "$platform_id" "$app_version"; then
            log_info "编译成功（使用 Nuitka）"
        else
            log_error "编译失败"
            exit 1
        fi
    else
        if compile_with_pyinstaller "$platform_id" "$app_version"; then
            log_info "编译成功（使用 PyInstaller）"
        else
            log_warn "PyInstaller 失败，尝试 Nuitka..."
            USE_NUITKA=true
            fix_centos7_python
            if compile_with_nuitka "$platform_id" "$app_version"; then
                log_info "编译成功（使用 Nuitka）"
            else
                log_error "所有编译方案都失败"
                exit 1
            fi
        fi
    fi
    
    # 显示结果
    echo ""
    echo "======================================"
    echo "    NetPulse 编译完成"
    echo "======================================"
    echo "版本: v${app_version}"
    echo "平台: ${platform_id}"
    echo "时间: $(date '+%Y-%m-%d %H:%M:%S')"
    echo ""
    echo "编译产物:"
    if [[ -d "dist" ]]; then
        ls -la dist/ | grep netpulse
    fi
    echo ""
    echo "使用方法:"
    echo "  ./dist/netpulse-${platform_id} --help"
    echo "  ./dist/netpulse --help  # 本地测试链接"
    echo ""
    echo "部署方法:"
    echo "  scp dist/netpulse-${platform_id} root@目标服务器:/usr/local/bin/netpulse"
    echo "======================================"
}

# 执行
main "$@"
