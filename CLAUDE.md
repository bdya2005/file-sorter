# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project overview

文件分类归档工具 — a rule-driven local file classifier and archiver with Tkinter GUI. Scans directories, classifies files by keyword rules, then moves/copies them to target folders.

**Runtime**: Python 3.12+ on Windows (originally designed for Python 2.7 on UOS, now Python 3 only). Pure stdlib, no pip dependencies.

## Commands

```bash
# Launch GUI
python main.py --gui

# CLI mode
python main.py <source_dirs> -t <target_dir> --dry-run

# Quick syntax check any module
python -m py_compile <file>.py
```

No tests, no linter, no build system.

## Architecture

```
main.py          CLI entry + pipeline orchestrator
gui.py           Tkinter main window (~800 lines)
wizard.py        SetupWizard — profile/directory/keyword config (~1000 lines)
uncategorized.py UncategorizedHandler — post-archive file triage dialog
pipeline.py      Shared scan→classify function used by both CLI and GUI
scanner.py       os.walk → FileEntry list
classifier.py    Rule matching → CategoryResult list
rule_engine.py   Rule match logic (ext, name_contains, mime_prefix, etc.)
archiver.py      File copy/move/symlink/hardlink execution
config.py        Config load/merge + profile management + ConfigTransaction
reporter.py      Terminal/JSON/CSV report generation
models.py        FileEntry, CategoryResult data classes + mode constants
utils.py         SHA256, MIME detection, path helpers
i18n.py          Chinese UI strings
plugins.py       User Python plugin loader (~/.config/file-sorter/plugins/)
```

## Key design points

### Rule matching priority
`rule_engine.sort_rules` sorts by **directory depth first** (leaf directories win over parents), then by numeric `priority` (lower = higher priority). When `name_contains` is empty, the engine falls back to using the target directory's leaf name as a keyword.

### Config format (JSON, `~/.config/file-sorter/config.json`)
```json
{
  "scanner": {"max_depth": 0, "exclude_patterns": [".*", "*.tmp", ...]},
  "profiles": {
    "D:/归档": {
      "archiver": {"mode": "move", "conflict": "rename", "target_root": "D:/归档"},
      "rules": [{"name": "报告", "target": "报告", "match": {"name_contains": ["报告"]}}]
    }
  }
}
```

Each archive root has its own profile with independent rules. `config.py` auto-migrates old flat format. Key functions: `get_profile()`, `set_profile_rules()`, `ConfigTransaction` (context manager for read-modify-write).

### GUI threading
`_run_scan_classify` and `_run_archive` run in background daemon threads. All tkinter widget access from threads MUST use `self.root.after(0, lambda: ...)`. Direct widget mutation from threads causes crashes on Windows.

### Keyword uniqueness constraint
One keyword must not appear in multiple directories' rules. Wizard's `_add_keyword` shows a warning and rejects duplicates. Uncategorized handler's `_append_rules_to_config` skips conflicting keywords silently.

### Uncategorized files
Files not matching any rule are NOT archived. The uncategorized handler dialog appears AFTER archiving completes (not after scanning). The "追加规则并归档" button appends keywords to existing rules without overwriting.

### State persistence
Source directories and target directory are saved to `gui-state.json` and restored on next launch. Default archive root is tracked there too.

## Common pitfalls

- `_check_uncategorized` clears `_last_results` when user clicks "No" on the dialog — this used to break the archive button. Now it preserves results.
- `_append_rules_to_config` in uncategorized.py must iterate ALL keywords in `name_contains`, not just `[0]`, or user keywords get silently dropped.
- tkinter `overstrike` tag option doesn't work on ttk.Treeview — use foreground color only.
- Config file encoding must be explicit `encoding='utf-8'` on all `open()` calls, or Windows GBK locale breaks on Chinese characters.
- `config.default.json` rules were removed — the file now has `"rules": []`. Built-in classification by extension no longer exists.
