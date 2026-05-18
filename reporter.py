# -*- coding: utf-8 -*-
"""Report generation — terminal summary, JSON, and CSV output formats."""

from io import open

import json
import time

from i18n import (
    REPORT_TITLE, REPORT_SUBJECT,
    REPORT_SCAN_COUNT, REPORT_CLASSIFIED, REPORT_UNCATERGORIZED,
    REPORT_SKIPPED, REPORT_CATEGORIES, REPORT_CATEGORY_LINE,
    REPORT_TOTAL_SIZE,
)
from utils import human_size

COLOR_RESET = '\033[0m'
COLOR_BOLD = '\033[1m'
COLOR_GREEN = '\033[32m'
COLOR_YELLOW = '\033[33m'
COLOR_CYAN = '\033[36m'
COLOR_RED = '\033[31m'


def _colorize(text, color, use_color=True):
    """Wrap text with ANSI color codes."""
    if not use_color:
        return text
    return color + text + COLOR_RESET


def _bar(value, max_value, width=30):
    """Generate a simple bar chart character bar."""
    if max_value == 0:
        return ''
    filled = int(round(float(value) / max_value * width))
    return '█' * filled


def generate_terminal_report(results, use_color=True, stderr=None):
    """Print a colored terminal summary report.

    Args:
        results: List of CategoryResult objects.
        use_color: Enable ANSI color codes.
        stderr: Output file object (defaults to stdout).
    """
    import sys
    out = stderr or sys.stdout

    total = len(results)
    if total == 0:
        out.write('没有文件需要归档。\n')
        return

    skipped = sum(1 for r in results if r.status == 'skipped')
    classified = sum(1 for r in results if r.rule_name != '未分类')
    uncategorized = total - classified
    total_size = sum(r.entry.size for r in results if r.status in ('done', 'pending'))

    cat_summary = {}
    for r in results:
        cat = r.rule_name or '未分类'
        if cat == '未分类':
            continue
        cat_summary[cat] = cat_summary.get(cat, 0) + 1

    out.write('\n')
    out.write(_colorize(REPORT_TITLE, COLOR_CYAN, use_color) + '\n')
    out.write(_colorize('  ' + REPORT_SUBJECT + ' — ' +
                        time.strftime('%Y-%m-%d %H:%M:%S'),
                        COLOR_BOLD, use_color) + '\n')
    out.write(_colorize(REPORT_TITLE, COLOR_CYAN, use_color) + '\n')
    out.write('\n')

    out.write(REPORT_SCAN_COUNT % total + '\n')
    out.write(_colorize(REPORT_CLASSIFIED % (
        classified, float(classified) / total * 100 if total > 0 else 0
    ), COLOR_GREEN, use_color) + '\n')
    out.write(_colorize(REPORT_UNCATERGORIZED % (
        uncategorized, float(uncategorized) / total * 100 if total > 0 else 0
    ), COLOR_YELLOW, use_color) + '\n')
    out.write(REPORT_SKIPPED % skipped + '\n')
    out.write(REPORT_TOTAL_SIZE % human_size(total_size) + '\n')
    out.write('\n')

    out.write(_colorize(REPORT_CATEGORIES, COLOR_BOLD, use_color) + '\n')
    max_count = max(cat_summary.values()) if cat_summary else 1
    for cat, count in sorted(cat_summary.items(), key=lambda x: x[0]):
        bar = _bar(count, max_count)
        out.write((REPORT_CATEGORY_LINE % (cat, bar, count)) + '\n')

    out.write('\n')
    out.write(_colorize(REPORT_TITLE, COLOR_CYAN, use_color) + '\n')


def generate_json_report(results, filepath=None):
    """Generate JSON format report.

    Args:
        results: List of CategoryResult objects.
        filepath: Output file path. If None, returns JSON string.

    Returns:
        JSON string when filepath is None.
    """
    report = {
        'timestamp': time.strftime('%Y-%m-%d %H:%M:%S'),
        'total': len(results),
        'classified': sum(1 for r in results if r.rule_name != '未分类'),
        'results': [r.to_dict() for r in results],
    }

    json_str = json.dumps(report, ensure_ascii=False, indent=2, default=str)

    if filepath:
        with open(filepath, 'w', encoding='utf-8') as f:
            f.write(json_str)
    return json_str


def generate_csv_report(results, filepath=None):
    """Generate CSV format report.

    Args:
        results: List of CategoryResult objects.
        filepath: Output file path. If None, returns CSV string.

    Returns:
        CSV string when filepath is None.
    """
    import io
    try:
        from StringIO import StringIO
        output = StringIO()
    except ImportError:
        output = io.StringIO()

    headers = ['状态', '源路径', '目标路径', '大小(字节)', '文件类型', '分类规则', '操作方式']
    output.write(','.join(headers) + '\n')

    for r in results:
        row = [
            r.status, r.entry.path, r.target_path, str(r.entry.size),
            r.entry.mime_type, r.rule_name, r.action,
        ]
        escaped = ['"%s"' % str(f).replace('"', '""') for f in row]
        output.write(','.join(escaped) + '\n')

    csv_str = output.getvalue()
    if filepath:
        with open(filepath, 'w', encoding='utf-8') as f:
            f.write(csv_str)
    return csv_str
