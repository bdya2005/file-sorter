#!/bin/bash
# -*- coding: utf-8 -*-
# 文件分类归档工具 — 一键安装器 (UOS20 / Python 2.7.6)
# ================================================================
# 支持两种安装模式:
#   sudo bash ...           系统安装 → /opt, /usr/local/bin, /usr/share
#   bash ... --user         用户安装 → ~/.local/ (无需 root 权限)

set -e

APP_NAME="文件分类归档工具"
APP_ID="file-sorter"
PAYLOAD_START=$(awk '/^__PAYLOAD_START__$/ {print NR+1; exit}' "$0")

# ── 颜色 ────────────────────────────────────────────────
RED='\033[0;31m'
GREEN='\033[0;32m'
BLUE='\033[0;34m'
BOLD='\033[1m'
NC='\033[0m'

info()  { echo -e "${BLUE}[*]${NC} $1"; }
ok()    { echo -e "${GREEN}[✓]${NC} $1"; }
err()   { echo -e "${RED}[✗]${NC} $1"; }

# ── 确定安装模式 ────────────────────────────────────────
detect_mode() {
    if [ "$1" = "--user" ] || [ "$1" = "-u" ]; then
        USER_MODE=1
    elif [ "$(id -u)" -eq 0 ]; then
        USER_MODE=0
    else
        USER_MODE=1
    fi

    if [ "$USER_MODE" -eq 1 ]; then
        HOME_DIR="${HOME}"
        INSTALL_DIR="${HOME_DIR}/.local/share/${APP_ID}"
        BIN_DIR="${HOME_DIR}/.local/bin"
        BIN_PATH="${BIN_DIR}/${APP_ID}"
        DESKTOP_PATH="${HOME_DIR}/.local/share/applications/${APP_ID}.desktop"
        ICON_PATH="${HOME_DIR}/.local/share/icons/hicolor/48x48/apps/${APP_ID}.png"
        MODE_LABEL="用户安装 (无需 root)"
    else
        INSTALL_DIR="/opt/${APP_ID}"
        BIN_PATH="/usr/local/bin/${APP_ID}"
        DESKTOP_PATH="/usr/share/applications/${APP_ID}.desktop"
        ICON_PATH="/usr/share/icons/hicolor/48x48/apps/${APP_ID}.png"
        MODE_LABEL="系统安装"
    fi
}

# ── 环境检测 ────────────────────────────────────────────
check_python() {
    PYTHON_BIN=""
    PYTHON_VER=""
    for py in python2.7 python2 python; do
        if command -v "$py" >/dev/null 2>&1; then
            VER=$("$py" -c "import sys; sys.stdout.write('%d.%d' % sys.version_info[:2])" 2>/dev/null || echo "0")
            case "$VER" in
                2.7|2.6) PYTHON_BIN="$py"; PYTHON_VER="$VER"; break ;;
            esac
        fi
    done

    if [ -z "$PYTHON_BIN" ]; then
        echo ""
        err "未找到 Python 2.7 运行环境"
        echo ""
        echo "UOS20 系统通常自带 Python 2.7.6。"
        echo "如果没有，请联系管理员安装 python2.7 和 python-tk 包。"
        echo ""
        exit 1
    fi
    ok "Python 2.7 环境: $PYTHON_BIN ($PYTHON_VER)"

    # 检查 Tkinter
    if ! "$PYTHON_BIN" -c "import Tkinter" 2>/dev/null; then
        echo ""
        err "Python Tkinter 模块未安装（GUI 界面需要）"
        echo ""
        echo "命令行模式不受影响。如需 GUI 界面，请联系管理员安装 python-tk。"
        echo ""
    else
        ok "Tkinter 模块已就绪"
    fi
}

# ── 释放文件 ────────────────────────────────────────────
extract_files() {
    info "正在释放应用文件到 ${INSTALL_DIR} ..."

    if [ -d "$INSTALL_DIR" ]; then
        BACKUP_DIR="${INSTALL_DIR}.bak.$(date +%Y%m%d%H%M%S)"
        mv "$INSTALL_DIR" "$BACKUP_DIR"
        info "已备份旧版本到 ${BACKUP_DIR}"
    fi

    mkdir -p "$INSTALL_DIR"
    tail -n +"$PAYLOAD_START" "$0" | tar xz -C "$INSTALL_DIR"

    # 确保可执行权限
    chmod -R 755 "$INSTALL_DIR"
    find "$INSTALL_DIR" -name "*.py" -exec chmod 644 {} \;
    find "$INSTALL_DIR" -name "*.json" -exec chmod 644 {} \;
    [ -f "${INSTALL_DIR}/file-sorter.png" ] && chmod 644 "${INSTALL_DIR}/file-sorter.png"

    ok "文件释放完成"
}

# ── 创建启动脚本 ─────────────────────────────────────────
create_launcher() {
    info "创建启动脚本 ${BIN_PATH} ..."

    mkdir -p "$BIN_DIR"

    cat > "$BIN_PATH" << LAUNCHER_EOF
#!/bin/bash
# 文件分类归档工具 — 启动脚本
# 用法: file-sorter [源目录...] [选项]    命令行模式
#       file-sorter --gui                  图形界面模式

exec ${PYTHON_BIN} ${INSTALL_DIR}/main.py "\$@"
LAUNCHER_EOF

    chmod 755 "$BIN_PATH"
    ok "启动脚本已创建: $BIN_PATH"
}

# ── 创建桌面入口 ─────────────────────────────────────────
create_desktop() {
    [ ! -f "${INSTALL_DIR}/file-sorter.desktop" ] && return

    info "创建桌面启动器 ..."
    mkdir -p "$(dirname "$DESKTOP_PATH")"

    sed "s|@@INSTALL_DIR@@|${INSTALL_DIR}|g; s|@@BIN_PATH@@|${BIN_PATH}|g" \
        "${INSTALL_DIR}/file-sorter.desktop" > "$DESKTOP_PATH"

    chmod 644 "$DESKTOP_PATH"

    # 安装图标
    if [ -f "${INSTALL_DIR}/file-sorter.png" ]; then
        mkdir -p "$(dirname "$ICON_PATH")"
        cp "${INSTALL_DIR}/file-sorter.png" "$ICON_PATH"
    fi

    # 更新桌面数据库
    if [ "$USER_MODE" -eq 0 ] && command -v update-desktop-database >/dev/null 2>&1; then
        update-desktop-database /usr/share/applications 2>/dev/null || true
    elif [ "$USER_MODE" -eq 1 ] && command -v update-desktop-database >/dev/null 2>&1; then
        update-desktop-database "${HOME_DIR}/.local/share/applications" 2>/dev/null || true
    fi

    ok "桌面启动器已创建"
}

# ── 初始化用户配置 ───────────────────────────────────────
init_user_config() {
    CONFIG_DIR="${HOME_DIR}/.config/file-sorter"

    if [ ! -d "$CONFIG_DIR" ]; then
        mkdir -p "$CONFIG_DIR"
    fi

    # 复制默认配置（如不存在）
    if [ ! -f "${CONFIG_DIR}/config.json" ]; then
        cp "${INSTALL_DIR}/config.default.json" "${CONFIG_DIR}/config.json"
        ok "用户配置已初始化: ${CONFIG_DIR}/config.json"
    else
        ok "用户配置目录已存在: ${CONFIG_DIR}"
    fi
}

# ── PATH 检查 ────────────────────────────────────────────
check_path() {
    if [ "$USER_MODE" -eq 1 ]; then
        if ! echo "$PATH" | tr ':' '\n' | grep -qxF "$BIN_DIR"; then
            echo ""
            echo -e "${BOLD}注意:${NC} ${BIN_DIR} 不在 PATH 环境变量中。"
            echo ""
            echo "请将以下行添加到 ~/.bashrc 或 ~/.profile 中:"
            echo ""
            echo -e "  ${GREEN}export PATH=\"\$HOME/.local/bin:\$PATH\"${NC}"
            echo ""
            echo "添加后执行 source ~/.bashrc 使其生效。"
            echo ""
            echo "在此之前，你可以使用完整路径启动:"
            echo "  ${BIN_PATH} --gui"
            echo ""
        fi
    fi
}

# ── 主流程 ───────────────────────────────────────────────
main() {
    echo ""
    echo -e "${BOLD}==============================================================${NC}"
    echo -e "${BOLD}  ${APP_NAME} — 安装器${NC}"
    echo -e "${BOLD}  适用: 统信 UOS20 桌面版 / Python 2.7.6${NC}"
    echo -e "${BOLD}  模式: ${MODE_LABEL}${NC}"
    echo -e "${BOLD}==============================================================${NC}"
    echo ""

    check_python
    extract_files
    create_launcher
    create_desktop
    init_user_config
    check_path

    echo ""
    echo -e "${BOLD}==============================================================${NC}"
    echo -e "${GREEN}${BOLD}  安装完成！${NC}"
    echo ""
    echo "  启动方式:"
    echo "    命令行:  ${BIN_PATH} [源目录] -t [目标目录]"
    echo "    GUI 界面: ${BIN_PATH} --gui"
    if [ "$USER_MODE" -eq 1 ]; then
        echo "             或在桌面启动器中找到「${APP_NAME}」"
    fi
    echo ""
    echo "  安装位置:  ${INSTALL_DIR}"
    echo "  配置文件:  ~/.config/file-sorter/config.json"
    echo -e "${BOLD}==============================================================${NC}"
    echo ""

    exit 0
}

# ── 参数处理 ────────────────────────────────────────────
if [ "$1" = "--check" ]; then
    echo "安装包: $0"
    echo "应用名: ${APP_NAME}"
    echo "数据起始行: ${PAYLOAD_START}"
    FILE_COUNT=$(tail -n +"$PAYLOAD_START" "$0" | tar tz 2>/dev/null | wc -l)
    echo "包含文件数: ${FILE_COUNT}"
    echo ""
    echo "支持参数:"
    echo "  (无参数)   自动检测模式（root→系统安装, 普通用户→用户安装）"
    echo "  --user     强制用户安装（安装到 ~/.local/）"
    echo "  --check    验证安装包完整性"
    exit 0
fi

detect_mode "$1"
main

# ══════════════════════════════════════════════════════════
# 数据段起始标记（以下为 tar.gz 数据）
__PAYLOAD_START__
