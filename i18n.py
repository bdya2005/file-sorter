# -*- coding: utf-8 -*-
"""Chinese localization strings."""

APP_NAME = '文件分类归档工具'
APP_VERSION = '1.0.0'

CLI_DESCRIPTION = '文件检索自动分类归档工具 — 扫描目录，按规则分类，归档到目标目录'
CLI_EPILOG = '示例: file-sorter ~/下载 -t ~/归档 --dry-run'

# Scanner
SCAN_START = '[扫描] 开始扫描源目录...'
SCAN_DONE = '[扫描] 完成，共发现 %d 个文件'
SCAN_SKIP_SYMLINK = '[扫描] 跳过符号链接: %s'
SCAN_SKIP_SIZE = '[扫描] 跳过（大小不符）: %s'
SCAN_SKIP_DEPTH = '[扫描] 跳过（深度超限）: %s'
SCAN_SKIP_EXCLUDE = '[扫描] 跳过（排除模式）: %s'
SCAN_ACCESS_DENIED = '[扫描] 无法访问: %s'

# Classifier
CLASSIFY_START = '[分类] 开始匹配规则...'
CLASSIFY_DONE = '[分类] 完成，%d 个已分类，%d 个未分类'
CLASSIFY_MATCHED = '[分类] 命中规则: %s → %s'
CLASSIFY_UNCATERGORIZED = '[分类] 未分类: %s'

# Archiver
ARCHIVE_START = '[归档] 开始归档 (模式: %s)...'
ARCHIVE_DONE = '[归档] 完成: %d 成功, %d 跳过, %d 失败'
ARCHIVE_DRY_RUN = '[预览] 仅预览模式，不执行实际操作'
ARCHIVE_COPY = '[归档] 复制: %s -> %s'
ARCHIVE_MOVE = '[归档] 移动: %s -> %s'
ARCHIVE_SYMLINK = '[归档] 符号链接: %s -> %s'
ARCHIVE_HARDLINK = '[归档] 硬链接: %s -> %s'
ARCHIVE_SKIP_DUP = '[归档] 跳过（重复文件）: %s'
ARCHIVE_SKIP_EXISTS = '[归档] 跳过（目标已存在）: %s'
ARCHIVE_RENAME = '[归档] 自动重命名: %s -> %s'
ARCHIVE_FAILED = '[归档] 失败: %s, 原因: %s'
ARCHIVE_CONFLICT_ASK = '[归档] 目标已存在，如何处理? (s=跳过 r=重命名 o=覆盖): %s'

# Reporter
REPORT_TITLE = '═══════════════════════════════════════════'
REPORT_SUBJECT = '文件分类归档报告'
REPORT_SCAN_COUNT = '扫描文件:     %d 个'
REPORT_CLASSIFIED = '已分类:       %d 个 (%.1f%%)'
REPORT_UNCATERGORIZED = '未分类:       %d 个 (%.1f%%)'
REPORT_SKIPPED = '跳过(重复):    %d 个'
REPORT_CATEGORIES = '类别分布:'
REPORT_CATEGORY_LINE = '  %-30s %s %d'
REPORT_TOTAL_SIZE = '总大小:        %s'

# Config
CONFIG_LOADED = '[配置] 已加载: %s'
CONFIG_DEFAULT = '[配置] 使用默认配置'
CONFIG_INVALID = '[配置] 配置无效: %s'
CONFIG_NOT_FOUND = '[配置] 未找到: %s'

# Plugins
PLUGIN_LOADED = '[插件] 已加载: %s'
PLUGIN_FAILED = '[插件] 加载失败: %s, 原因: %s'
PLUGIN_NO_DIR = '[插件] 插件目录不存在: %s'

# Errors
ERR_SOURCE_NOT_FOUND = '错误: 源目录不存在: %s'
ERR_NO_SOURCES = '错误: 未指定源目录'
ERR_CONFIG_PARSE = '错误: 配置文件解析失败: %s'
