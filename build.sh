#!/bin/bash

# NetPulse 自动编译脚本
# 支持跨平台编译，自动识别操作系统并添加后缀
# 作者: NetPulse Team
# 版本: 1.0.0

set -e  # 遇到错误立即退出

# 颜色输出
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

# 日志函数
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

# 获取操作系统信息
detect_os() {
    local os_name=""
    local os_version=""
    local arch=""
    
    # 获取架构
    arch=$(uname -m)
    case $arch in
        x86_64) arch="x64" ;;
        i386|i686) arch="x86" ;;
        aarch64) arch="arm64" ;;
        armv7l) arch="arm" ;;
        *) arch="unknown" ;;
    esac
    
    # 检测操作系统
    if [[ -f /etc/os-release ]]; then
        . /etc/os-release
        os_name=$ID
        os_version=$VERSION_ID
    elif [[ -f /etc/redhat-release ]]; then
        if grep -q "CentOS" /etc/redhat-release; then
            os_name="centos"
            os_version=$(grep -oE '[0-9]+\.[0-9]+' /etc/redhat-release | head -1)
        elif grep -q "Red Hat" /etc/redhat-release; then
            os_name="rhel"
            os_version=$(grep -oE '[0-9]+\.[0-9]+' /etc/redhat-release | head -1)
        fi
    elif [[ "$OSTYPE" == "darwin"* ]]; then
        os_name="macos"
        os_version=$(sw_vers -productVersion)
    else
        os_name="unknown"
        os_version="unknown"
    fi
    
    # 生成平台标识
    local platform_id=""
    case $os_name in
        "centos")
            platform_id="centos${os_version%.*}-${arch}"
            ;;
        "rhel")
            platform_id="rhel${os_version%.*}-${arch}"
            ;;
        "rocky")
            platform_id="rocky${os_version%.*}-${arch}"
            ;;
        "almalinux")
            platform_id="alma${os_version%.*}-${arch}"
            ;;
        "ubuntu")
            platform_id="ubuntu${os_version%.*}-${arch}"
            ;;
        "debian")
            platform_id="debian${os_version%.*}-${arch}"
            ;;
        "fedora")
            platform_id="fedora${os_version}-${arch}"
            ;;
        "macos")
            platform_id="macos${os_version%.*}-${arch}"
            ;;
        *)
            platform_id="linux-${arch}"
            ;;
    esac
    
    echo "$platform_id"
}

# 检查依赖
check_dependencies() {
    log_step "检查编译依赖..."
    
    # 检查Python
    if ! command -v python3 &> /dev/null; then
        log_error "Python3 未安装，请先安装 Python3"
        exit 1
    fi
    
    local python_version=$(python3 --version | cut -d' ' -f2)
    log_info "检测到 Python 版本: $python_version"
    
    # 检查pip
    if ! command -v pip3 &> /dev/null && ! python3 -m pip --version &> /dev/null; then
        log_error "pip 未安装，请先安装 pip"
        exit 1
    fi
    
    # 检查pyinstaller
    if ! python3 -c "import PyInstaller" 2>/dev/null; then
        log_warn "PyInstaller 未安装，正在安装..."
        python3 -m pip install pyinstaller
    fi
    
    local pyinstaller_version=$(python3 -m PyInstaller --version 2>/dev/null || echo "unknown")
    log_info "PyInstaller 版本: $pyinstaller_version"
}

# 清理旧的编译文件
clean_build() {
    log_step "清理旧的编译文件..."
    
    if [[ -d "build" ]]; then
        rm -rf build
        log_info "已清理 build 目录"
    fi
    
    if [[ -d "dist" && "$1" == "--clean-all" ]]; then
        rm -rf dist
        log_info "已清理 dist 目录"
    fi
    
    # 清理spec文件
    rm -f *.spec
}

# 编译程序
build_binary() {
    local platform_id="$1"
    local app_version="$2"
    
    log_step "开始编译 NetPulse v${app_version} for ${platform_id}..."
    
    # 创建dist目录
    mkdir -p dist
    
    # 编译参数
    local binary_name="netpulse-${platform_id}"
    local build_args=(
        "--onefile"
        "--name" "$binary_name"
        "--add-data" "settings.toml:."
        "--distpath" "dist"
        "--workpath" "build"
        "--specpath" "."
        "src/main.py"
    )
    
    # 添加版本信息（仅Linux和Windows支持）
    if [[ "$platform_id" == *"linux"* || "$platform_id" == *"centos"* || "$platform_id" == *"rhel"* || "$platform_id" == *"rocky"* || "$platform_id" == *"ubuntu"* || "$platform_id" == *"debian"* || "$platform_id" == *"fedora"* || "$platform_id" == *"alma"* ]]; then
        build_args+=("--add-data" "VERSION:.")
    fi
    
    log_info "编译命令: python3 -m PyInstaller ${build_args[*]}"
    
    # 执行编译
    if python3 -m PyInstaller "${build_args[@]}"; then
        log_info "编译成功！"
        
        # 检查编译结果
        local binary_path="dist/$binary_name"
        if [[ -f "$binary_path" ]]; then
            local file_size=$(ls -lh "$binary_path" | awk '{print $5}')
            log_info "二进制文件: $binary_path (大小: $file_size)"
            
            # 设置执行权限
            chmod +x "$binary_path"
            
            # 创建不带后缀的符号链接（方便本地测试）
            ln -sf "$(basename $binary_path)" "dist/netpulse"
            log_info "创建符号链接: dist/netpulse -> $(basename $binary_path)"
            
            return 0
        else
            log_error "编译失败：找不到输出文件 $binary_path"
            return 1
        fi
    else
        log_error "PyInstaller 编译失败"
        return 1
    fi
}

# 测试编译结果
test_binary() {
    local platform_id="$1"
    local binary_path="dist/netpulse-${platform_id}"
    
    log_step "测试编译结果..."
    
    if [[ -f "$binary_path" ]]; then
        log_info "测试程序启动..."
        if timeout 5s "$binary_path" --help >/dev/null 2>&1; then
            log_info "✅ 程序启动测试通过"
        else
            log_warn "⚠️  程序启动测试失败或超时，但这可能是正常的"
        fi
        
        # 检查依赖
        if command -v ldd &> /dev/null && [[ "$platform_id" == *"linux"* ]]; then
            log_info "依赖检查:"
            ldd "$binary_path" | head -5 || true
        fi
    else
        log_error "找不到编译文件: $binary_path"
        return 1
    fi
}

# 显示编译信息
show_build_info() {
    local platform_id="$1"
    local app_version="$2"
    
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

# 主函数
main() {
    echo "======================================"
    echo "    NetPulse 自动编译脚本"
    echo "======================================"
    
    # 解析参数
    local clean_all=false
    local skip_test=false
    
    while [[ $# -gt 0 ]]; do
        case $1 in
            --clean-all)
                clean_all=true
                shift
                ;;
            --skip-test)
                skip_test=true
                shift
                ;;
            --help|-h)
                echo "用法: $0 [选项]"
                echo ""
                echo "选项:"
                echo "  --clean-all    清理所有编译文件包括dist目录"
                echo "  --skip-test    跳过编译后测试"
                echo "  --help, -h     显示此帮助信息"
                echo ""
                echo "示例:"
                echo "  $0                    # 标准编译"
                echo "  $0 --clean-all       # 清理所有文件后编译"
                echo "  $0 --skip-test       # 编译但跳过测试"
                exit 0
                ;;
            *)
                log_error "未知参数: $1"
                echo "使用 $0 --help 查看帮助"
                exit 1
                ;;
        esac
    done
    
    # 检测平台
    local platform_id=$(detect_os)
    log_info "检测到操作系统: $platform_id"
    
    # 获取版本号
    local app_version="unknown"
    if [[ -f "VERSION" ]]; then
        app_version=$(cat VERSION | tr -d '[:space:]')
    fi
    log_info "应用版本: v$app_version"
    
    # 执行编译流程
    check_dependencies
    
    if [[ "$clean_all" == true ]]; then
        clean_build --clean-all
    else
        clean_build
    fi
    
    if build_binary "$platform_id" "$app_version"; then
        if [[ "$skip_test" != true ]]; then
            test_binary "$platform_id"
        fi
        show_build_info "$platform_id" "$app_version"
    else
        log_error "编译失败"
        exit 1
    fi
}

# 执行主函数
main "$@"
