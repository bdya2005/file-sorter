# 文件分类归档工具

基于规则驱动的本地文件分类与归档工具，提供 Tkinter 图形界面和命令行两种使用方式。扫描指定目录，根据关键词规则将文件自动分类并移动/复制到目标文件夹。

## 功能特性

- **规则匹配** — 支持文件名关键词、扩展名、glob 模式、正则表达式等多种匹配方式
- **多种归档模式** — 复制、移动、符号链接、硬链接
- **冲突处理** — 跳过、重命名、覆盖、交互询问
- **图形界面** — 完整的 Tkinter GUI，含三页签（执行日志、分类结果、重复文件）
- **配置向导** — 可视化编辑分类规则和关键词，目录对比（配置 vs 磁盘）
- **多配置文件** — 支持用户配置、项目配置、CLI 参数覆盖，多优先级合并
- **报告输出** — 终端文本 / JSON / CSV 三种格式
- **重复文件检测** — 基于 SHA256 的重复文件查找
- **插件系统** — 支持用户自定义分类插件（`~/.config/file-sorter/plugins/`）
- **撤销支持** — 归档操作可撤销（移动/复制操作可回滚）

## 环境要求

- Python 3.12+（Windows）或 Python 2.7.6+（UOS20）
- 纯标准库，无需 pip 安装任何第三方依赖

## 快速开始

### 命令行模式

```bash
# 扫描并归档（预览模式）
python main.py ~/Downloads ~/Documents -t ~/归档 --dry-run

# 移动模式归档
python main.py ~/Downloads -t ~/归档 -m move --conflict rename

# 生成 JSON 报告
python main.py ~/Documents -t ~/归档 --report json --report-file report.json
```

### 图形界面模式

```bash
python main.py --gui
```

## 安装部署（UOS20）

```bash
# 一键安装到 /opt/file-sorter
sudo bash file-sorter-UOS20-py27.run

# 用户级安装（无需 root）
bash file-sorter-UOS20-py27.run --user

# 验证安装包完整性
bash file-sorter-UOS20-py27.run --check
```

## 配置文件

配置文件位于 `~/.config/file-sorter/config.json`，格式如下：

```json
{
  "scanner": {
    "max_depth": 0,
    "min_size": 0,
    "max_size": 0,
    "exclude_patterns": [".*", "*.tmp", "__pycache__", "*.pyc"],
    "follow_symlinks": false,
    "skip_hidden": true
  },
  "profiles": {
    "D:/归档": {
      "archiver": {
        "mode": "move",
        "target_root": "D:/归档",
        "conflict": "rename",
        "keep_structure": false
      },
      "rules": [
        {
          "name": "报告",
          "target": "报告",
          "priority": 10,
          "match": {
            "name_contains": ["报告", "周报", "月报"]
          }
        },
        {
          "name": "照片",
          "target": "照片",
          "priority": 20,
          "match": {
            "extensions": [".jpg", ".png", ".gif"]
          }
        }
      ]
    }
  }
}
```

### 规则匹配优先级

1. **目录深度优先** — 更深的目录规则优先于父目录规则
2. **数值优先级** — `priority` 越小优先级越高

### 匹配方式

| 匹配器 | 配置字段 | 说明 |
|--------|---------|------|
| 文件名包含 | `name_contains` | 匹配文件名中是否包含关键词 |
| 扩展名 | `extensions` | 按文件后缀匹配 |
| Glob 模式 | `glob_patterns` | 通配符匹配，如 `*.pdf`、`IMG_*.jpg` |
| 正则表达式 | `regex_patterns` | 正则匹配文件名 |
| MIME 前缀 | `mime_prefix` | 按 MIME 类型前缀匹配 |

## CLI 参数

| 参数 | 说明 | 默认值 |
|------|------|--------|
| `sources` | 源目录（可多个） | 必填 |
| `-t, --target` | 归档目标根目录 | `~/归档` |
| `-m, --mode` | 归档模式 | `copy` |
| `--dry-run` | 预览模式，不实际执行 | — |
| `--conflict` | 冲突处理策略 | `rename` |
| `--max-depth` | 最大扫描深度（0=不限） | `0` |
| `--report` | 报告格式 | `text` |
| `--report-file` | 报告输出文件 | — |
| `--gui` | 启动图形界面 | — |
| `-q, --quiet` | 静默模式 | — |
| `-v, --verbose` | 详细输出 | — |
| `--version` | 显示版本号 | — |

## 项目结构

```
main.py              CLI 入口，命令行参数解析与流程编排
gui.py               Tkinter 主窗口
wizard.py            配置向导对话框
uncategorized.py     未分类文件处理对话框
pipeline.py          扫描→分类共享流水线（CLI 和 GUI 共用）
scanner.py           目录遍历，生成 FileEntry 列表
classifier.py        规则匹配调度，生成 CategoryResult 列表
rule_engine.py       规则匹配引擎（多种匹配器）
archiver.py          归档执行（复制/移动/链接 + 冲突处理）
config.py            配置加载/合并/多配置文件管理
reporter.py          报告生成（终端/JSON/CSV）
models.py            数据模型（FileEntry、CategoryResult）
utils.py             工具函数（哈希、MIME 检测、路径处理）
i18n.py              中文界面字符串
plugins.py           用户插件加载器
config.default.json  默认配置模板
build.sh             安装包构建脚本
packaging/           UOS20 打包资源（安装脚本、桌面入口、图标生成器）
```

## 开发

```bash
# 快速语法检查
python -m py_compile main.py

# 生成默认配置文件
python main.py --generate-config my-config.json

# 构建 UOS20 安装包
bash build.sh
```

## 许可证

MIT License
