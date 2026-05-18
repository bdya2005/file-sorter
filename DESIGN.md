# 文件检索自动分类归档工具 — 设计框架

> 目标环境：统信 UOS 20 · Python 2.7.6  
> 状态：框架设计阶段，暂不编写代码

---

## 1. 约束分析

### Python 2.7.6 限制
| 不可用 | 替代方案 |
|--------|----------|
| `pathlib` | `os.path` |
| f-string | `str.format()` / `%` |
| type hints | docstring 说明 |
| `subprocess.run()` | `subprocess.call()` / `Popen` |
| `lru_cache` | 手动实现简单字典缓存 |
| `enum` | 类常量 |
| `scandir()` 快速遍历 | `os.listdir()` / `os.walk()` |
| Unicode 文件名 | 全程 `.decode('utf-8')` 处理 |

### UOS 20 环境
- apt 包管理，优先用系统自带 Python 包
- 避免 C 扩展依赖 → 纯 Python 实现
- 文件系统 ext4，支持中文文件名

---

## 2. 工具定位

一个 **规则驱动的本地文件分类归档引擎**：

```
输入：一个或多个待整理目录
处理：扫描 → 分析 → 分类 → (可选) 移动/复制/链接
输出：按规则整理后的目标目录结构 + 分类报告
```

---

## 3. 架构总览

```
┌─────────────────────────────────────────────────────────┐
│                     CLI 入口 (main.py)                    │
│              参数解析 · 配置加载 · 模式选择               │
└──────────┬──────────────┬──────────────┬────────────────┘
           │              │              │
    ┌──────▼──────┐ ┌─────▼──────┐ ┌────▼──────┐
    │   Scanner   │ │ Classifier │ │  Archiver  │
    │  文件扫描器  │ │  分类器     │ │  归档执行器 │
    └──────┬──────┘ └─────┬──────┘ └────┬──────┘
           │              │              │
    ┌──────▼──────┐ ┌─────▼──────┐       │
    │   Plugins   │ │  RuleEngine│       │
    │  插件管理器  │ │  规则引擎   │       │
    └─────────────┘ └────────────┘       │
           │                             │
    ┌──────▼──────────────────────────────▼──────┐
    │              Core Utils                      │
    │  文件哈希 · MIME 检测 · 日志 · 配置管理      │
    └──────────────────────────────────────────────┘
```

---

## 4. 模块设计

### 4.1 `scanner.py` — 文件扫描器

**职责**：遍历目录，收集文件元信息，生成 `FileEntry` 列表。

**流程**：
1. 接收一个或多个根目录路径
2. 递归遍历（`os.walk`），接收 include/exclude 过滤
3. 对每个文件收集元信息：
   - 路径、大小、修改时间、创建时间
   - 扩展名、MIME 类型（通过 `mimetypes` + magic bytes 双重判定）
   - SHA256 哈希（按需，用于去重）
4. 输出 `FileEntry` 对象列表

**配置项**：
- `max_depth`: 最大递归深度
- `min_size` / `max_size`: 文件大小过滤（字节）
- `exclude_patterns`: glob 排除列表（如 `*.tmp`, `.*`）
- `follow_symlinks`: 是否跟踪符号链接

**关键数据结构 — `FileEntry`**：
| 字段 | 类型 | 说明 |
|------|------|------|
| path | str | 绝对路径 |
| relpath | str | 相对扫描根的路径 |
| name | str | 文件名 |
| ext | str | 扩展名（小写） |
| size | int | 字节数 |
| mtime | float | 修改时间戳 |
| ctime | float | 创建时间戳 |
| mime_type | str | MIME 类型 |
| sha256 | str/None | 文件哈希（延迟计算） |
| is_symlink | bool | 是否为符号链接 |

### 4.2 `classifier.py` — 分类器

**职责**：接收 `FileEntry` 列表，通过规则引擎将其分配到目标类别。

**流程**：
1. 加载规则配置（JSON/YAML）
2. 对每个 `FileEntry` 按规则优先级依次匹配
3. 匹配成功 → 分配类别标签
4. 未匹配 → 归入 `uncategorized`（默认类别）
5. 输出 `(FileEntry, category_path)` 映射

**类别路径示例**：
```
文档/PDF/工作       ← 按内容类型 + 来源细分
图片/照片/2024      ← 按类型 + 时间分组
视频/原始素材        ← 按类型 + 用途
安装包/Linux/deb   ← 按格式 + 平台
未分类              ← 兜底
```

### 4.3 `rule_engine.py` — 规则引擎

**职责**：可配置的规则匹配系统，支持多种匹配策略。

**规则结构**：
```yaml
rules:
  - name: "PDF 文档"
    priority: 10
    match:
      ext: [".pdf"]
      mime: ["application/pdf"]
    target: "文档/PDF"
    
  - name: "最近一周的图片"
    priority: 20
    match:
      ext: [".jpg", ".jpeg", ".png", ".gif", ".webp", ".bmp"]
      mtime_days: 7
    target: "图片/近期"
    
  - name: "截图文件"
    priority: 15
    match:
      name_contains: ["截图", "截屏", "screenshot", "Screenshot"]
    target: "图片/截图"
    
  - name: "照片原片 (IMG_/DSC_/PXL_ 开头)"
    priority: 18
    match:
      name_prefix: ["IMG_", "DSC_", "PXL_", "VID_"]
    target: "图片/照片/原片"
    
  - name: "临时或草稿文件"
    priority: 5
    match:
      name_suffix: ["_tmp", "_draft", "_bak", "_old"]
    target: "临时文件"
    
  - name: "微信图片 (mmexport 开头)"
    priority: 17
    match:
      name_prefix: ["mmexport"]
    target: "图片/微信"

  - name: "大于 500M 的视频"
    priority: 15
    match:
      mime_prefix: "video/"
      min_size_mb: 500
    target: "视频/大文件"
```

**匹配策略（AND 逻辑，即所有条件同时满足）**：
| 策略 | 字段 | 说明 |
|------|------|------|
| 扩展名匹配 | `ext` | 文件后缀列表 |
| MIME 匹配 | `mime` | 精确 MIME 列表 |
| MIME 前缀 | `mime_prefix` | 如 `image/`, `video/` |
| 文件名匹配 | `name` | 文件名精确匹配列表 |
| 文件名包含 | `name_contains` | 文件名包含指定字符串（列表，OR） |
| 文件名前缀 | `name_prefix` | 文件名以指定字符串开头 |
| 文件名后缀 | `name_suffix` | 文件名以指定字符串结尾（不含扩展名） |
| 文件名模式 | `name_pattern` | glob 模式（如 `IMG_*.jpg`） |
| 文件名正则 | `name_regex` | 正则表达式匹配 |
| 大小范围 | `min_size_mb` / `max_size_mb` | 单位 MB |
| 时间范围 | `mtime_days` / `ctime_days` | N 天内 |
| 路径包含 | `path_contains` | 路径中包含某字符串 |

**规则优先级**：数字越小越优先。同优先级的规则，先定义先匹配。

### 4.4 `archiver.py` — 归档执行器

**职责**：根据分类结果执行实际的归档操作。

**支持的操作模式**：
| 模式 | 说明 | 安全等级 |
|------|------|----------|
| `dry-run` | 仅预览，不执行任何操作 | 最高 |
| `copy` | 复制到目标目录 | 安全 |
| `move` | 移动到目标目录 | 中等 |
| `symlink` | 创建符号链接 | 安全 |
| `hardlink` | 创建硬链接（同分区） | 安全 |

**去重策略**：
- 目标已存在同名文件时：比较哈希
  - 相同 → 跳过（或删除源文件）
  - 不同 → 自动重命名（添加序号后缀）

**冲突处理**：
- `skip`: 跳过
- `rename`: 自动重命名
- `overwrite`: 覆盖（需确认）
- `ask`: 交互式询问

**目标目录结构示例**：
```
~/归档/
├── 文档/
│   ├── PDF/
│   ├── Office/
│   └── 文本/
├── 图片/
│   ├── 照片/
│   ├── 截图/
│   └── 设计稿/
├── 视频/
├── 音频/
├── 安装包/
│   ├── deb/
│   └── AppImage/
├── 压缩包/
├── 代码/
└── 未分类/
```

### 4.5 `config.py` — 配置管理

**职责**：加载、验证、合并配置文件。

**配置层级（低→高优先级）**：
1. 内置默认配置（代码内硬编码）
2. 用户配置文件 `~/.config/file-sorter/config.yaml`
3. 项目级配置 `.filesorter.yaml`（扫描目录下）
4. CLI 参数覆盖

**核心配置项**：
```yaml
scanner:
  max_depth: 0        # 0 = 无限制
  exclude_patterns:
    - ".*"
    - "*.tmp"
    - "__pycache__"
  follow_symlinks: false

archiver:
  mode: "copy"        # copy | move | symlink | hardlink
  target_root: "~/归档"
  conflict: "rename"  # skip | rename | overwrite | ask
  keep_structure: false  # 是否保留原始目录结构

rules:
  # ... 规则定义
```

### 4.6 `plugins.py` — 插件管理器

**职责**：支持用户自定义分类插件，扩展分类能力。

**插件接口**（Python 函数/类）：
```python
def classify(file_entry):
    """
    接收 FileEntry，返回类别路径字符串或 None
    返回 None 表示不处理，交由下一个插件/规则
    """
    pass
```

**插件目录**：`~/.config/file-sorter/plugins/`  
自动加载目录下所有 `.py` 文件中实现了 `classify` 函数的模块。

### 4.7 `reporter.py` — 报告生成器

**职责**：生成分类归档结果报告。

**输出格式**：
- 终端彩色摘要（ANSI color codes，兼容终端）
- JSON 详细报告
- CSV 清单

**摘要示例**：
```
═══════════════════════════════════════════
  文件分类归档报告 — 2026-05-08 16:30:00
═══════════════════════════════════════════
  扫描文件:      1,247 个
  已分类:        1,189 个 (95.3%)
  未分类:           58 个 (4.7%)
  跳过(重复):      123 个
  
  类别分布:
    文档/PDF        ████████████ 312
    图片/照片       ██████████   287
    视频/短片       ██████       156
    ...
═══════════════════════════════════════════
```

---

## 5. 数据流

```
                       ┌─────────────┐
                       │  config.yaml │
                       └──────┬──────┘
                              │
  ┌──────────┐          ┌────▼─────┐          ┌──────────┐
  │  source   │ ──scan── │Classifier│ ──map─── │ Archiver │
  │   dirs    │  entries │+RuleEng  │  (entry, │          │
  └──────────┘          └──────────┘  target)  └────┬─────┘
                                                   │
                                        ┌──────────▼──────┐
                                        │   target_root/   │
                                        │   分类/...       │
                                        └─────────────────┘
```

一次典型运行的生命周期：
1. CLI 解析参数 → 加载配置
2. Scanner 遍历源目录 → 生成 `FileEntry` 列表
3. Classifier 按规则匹配 → 分配类别
4. 生成预览报告，`dry-run` 模式则到此结束
5. Archiver 执行实际文件操作
6. Reporter 输出最终报告

---

## 6. 目录结构

```
file-sorter/
├── main.py              # CLI 入口
├── scanner.py           # 文件扫描
├── classifier.py        # 分类器
├── rule_engine.py       # 规则引擎
├── archiver.py          # 归档执行
├── config.py            # 配置管理
├── plugins.py           # 插件管理
├── reporter.py          # 报告生成
├── models.py            # 数据模型 (FileEntry 等)
├── utils.py             # 通用工具 (哈希, MIME)
├── i18n.py              # 中文提示信息
├── config.default.yaml  # 默认配置模板
├── DESIGN.md            # 本设计文档
└── test/                # 测试
    ├── test_scanner.py
    ├── test_classifier.py
    └── ...
```

---

## 7. CLI 接口设计

```
用法: file-sorter <源目录...> [选项]

位置参数:
  sources              一个或多个待整理目录

可选参数:
  -t, --target DIR     目标归档根目录 (默认: ~/归档)
  -c, --config FILE    配置文件路径
  -m, --mode MODE      归档模式: copy|move|symlink|hardlink
  --dry-run            仅预览，不执行实际操作
  --conflict METHOD    冲突处理: skip|rename|overwrite|ask
  --report FORMAT      报告格式: text|json|csv
  -q, --quiet          静默模式
  -v, --verbose        详细输出
  --no-color           禁用彩色输出
  --version            显示版本
```

---

## 8. 与 UOS 集成点（未来）

| 功能 | 实现思路 |
|------|----------|
| 右键菜单「归档到...」 | 注册 `.desktop` 文件到 Nautilus/Caja Actions |
| 定时自动归档 | systemd timer / crontab |
| 监控目录自动归档 | inotify (pyinotify 或 polling fallback) |
| UOS 应用商店发布 | deb 打包 + 签名 |

---

## 9. 技术决策记录

| # | 决策 | 理由 |
|---|------|------|
| 1 | 纯 Python + 仅标准库 | Python 2.7.6 环境，避免 pip 依赖链 |
| 2 | YAML 配置，JSON 备选 | 可读性好；Python 2.7 无内置 YAML 解析，用 JSON 兜底 |
| 3 | 规则优先级数字排序 | 简单直观，无需拓扑排序 |
| 4 | 先 dry-run 再执行 | 安全第一，文件操作不可逆 |
| 5 | MIME 检测用 magic bytes | `mimetypes` 只看扩展名不够准确 |
| 6 | 文件名全程 unicode(str) 处理 | UOS 中文环境，`sys.getfilesystemencoding()` 通常为 UTF-8 |

---

## 10. 下一步

- [ ] 确认框架无误后，开始编写 `models.py`（数据结构）
- [ ] 然后 `scanner.py` → `rule_engine.py` → `classifier.py` → `archiver.py`
- [ ] 最后组装 `main.py` CLI 入口
- [ ] 编写单元测试
- [ ] 在 UOS 20 环境实际测试
