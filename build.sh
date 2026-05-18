#!/bin/bash
# -*- coding: utf-8 -*-
# 构建脚本: 生成 UOS20 / Python 2.7.6 一键安装包
# ================================================================
# 在开发机上运行此脚本，生成 dist/file-sorter-UOS20-py27.run

set -e

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
DIST_DIR="${SCRIPT_DIR}/dist"
PAYLOAD_DIR="${DIST_DIR}/payload"
PACKAGING_DIR="${SCRIPT_DIR}/packaging"
OUTPUT="${DIST_DIR}/file-sorter-UOS20-py27.run"

# Python 文件清单
PY_FILES="main.py gui.py wizard.py uncategorized.py pipeline.py \
          scanner.py classifier.py rule_engine.py archiver.py \
          config.py reporter.py models.py utils.py i18n.py plugins.py"

echo "============================================"
echo "  文件分类归档工具 — 安装包构建"
echo "  目标: UOS20 桌面版 / Python 2.7.6"
echo "============================================"
echo ""

# 清理
rm -rf "${DIST_DIR}"
mkdir -p "${PAYLOAD_DIR}/opt/file-sorter"

# ── 1. 复制 Python 文件 ───────────────────────────────────
echo "[1/5] 复制应用文件..."
for f in $PY_FILES; do
    if [ -f "${SCRIPT_DIR}/${f}" ]; then
        cp "${SCRIPT_DIR}/${f}" "${PAYLOAD_DIR}/opt/file-sorter/"
    else
        echo "  警告: 未找到 ${f}"
    fi
done
cp "${SCRIPT_DIR}/config.default.json" "${PAYLOAD_DIR}/opt/file-sorter/" 2>/dev/null || true
cp "${PACKAGING_DIR}/README.txt" "${PAYLOAD_DIR}/opt/file-sorter/" 2>/dev/null || true
echo "  已复制 $(ls ${PAYLOAD_DIR}/opt/file-sorter/*.py 2>/dev/null | wc -l) 个 Python 文件"

# ── 2. 生成图标 (纯 Python, 无外部依赖) ────────────────────
echo "[2/5] 生成应用图标..."
ICON_PATH="${PAYLOAD_DIR}/file-sorter.png"
for py in python3 python; do
    if command -v "$py" >/dev/null 2>&1; then
        "$py" "${PACKAGING_DIR}/generate_icon.py" "${ICON_PATH}" 2>/dev/null && break
    fi
done
if [ -f "${ICON_PATH}" ]; then
    echo "  图标: ${ICON_PATH}"
else
    echo "  警告: 图标生成失败，安装包将无图标"
fi

# ── 3. 复制桌面文件 ──────────────────────────────────────
echo "[3/5] 复制桌面入口..."
cp "${PACKAGING_DIR}/file-sorter.desktop" "${PAYLOAD_DIR}/opt/file-sorter/"
echo "  桌面文件已复制"

# ── 4. 打包 payload ──────────────────────────────────────
echo "[4/5] 打包 payload.tar.gz..."
cd "${PAYLOAD_DIR}"
tar czf "${DIST_DIR}/payload.tar.gz" .
echo "  payload 大小: $(du -h ${DIST_DIR}/payload.tar.gz | cut -f1)"

# ── 5. 拼接最终安装包 ────────────────────────────────────
echo "[5/5] 生成安装包..."
cat "${PACKAGING_DIR}/installer.sh" "${DIST_DIR}/payload.tar.gz" > "${OUTPUT}"
chmod +x "${OUTPUT}"

# 清理临时文件
rm -rf "${PAYLOAD_DIR}" "${DIST_DIR}/payload.tar.gz"

echo ""
echo "============================================"
echo "  构建完成！"
echo ""
echo "  输出: ${OUTPUT}"
echo "  大小: $(du -h ${OUTPUT} | cut -f1)"
echo ""
echo "  使用方法（在 UOS20 上）:"
echo "    双击 file-sorter-UOS20-py27.run"
echo "    或: sudo bash file-sorter-UOS20-py27.run"
echo "    验证: bash file-sorter-UOS20-py27.run --check"
echo "============================================"
