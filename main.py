#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""File classification and archiving tool — CLI entry point."""

from __future__ import print_function

import os
import sys
import argparse

from config import load_config, apply_cli_overrides, save_default_config
from archiver import archive
from reporter import (
    generate_terminal_report,
    generate_json_report,
    generate_csv_report,
)
from pipeline import run_scan_classify
from i18n import (
    APP_NAME, APP_VERSION, CLI_DESCRIPTION, CLI_EPILOG,
    ERR_SOURCE_NOT_FOUND, ERR_NO_SOURCES,
)


def parse_args():
    """Parse command-line arguments."""
    parser = argparse.ArgumentParser(
        description=CLI_DESCRIPTION,
        epilog=CLI_EPILOG,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )

    parser.add_argument('sources', nargs='+', help='源目录（一个或多个）')
    parser.add_argument('-t', '--target', help='目标归档根目录（默认: ~/归档）')
    parser.add_argument('-c', '--config', help='用户配置文件路径（JSON）')
    parser.add_argument('--project-config', help='项目级配置文件路径')
    parser.add_argument('-m', '--mode', choices=['copy', 'move', 'symlink', 'hardlink'],
                        help='归档模式（默认: copy）')
    parser.add_argument('--dry-run', action='store_true', help='仅预览，不执行实际操作')
    parser.add_argument('--conflict', choices=['skip', 'rename', 'overwrite', 'ask'],
                        help='冲突处理方式（默认: rename）')
    parser.add_argument('--max-depth', type=int, default=None,
                        help='最大扫描深度（0=无限）')
    parser.add_argument('--report', choices=['text', 'json', 'csv'], default='text',
                        help='报告输出格式（默认: text）')
    parser.add_argument('--report-file', help='报告输出文件路径')
    parser.add_argument('-q', '--quiet', action='store_true', help='静默模式')
    parser.add_argument('-v', '--verbose', action='store_true', help='详细输出')
    parser.add_argument('--no-color', action='store_true', help='禁用彩色输出')
    parser.add_argument('--version', action='version',
                        version='%(prog)s ' + APP_VERSION)
    parser.add_argument('--generate-config', help='生成默认配置文件到指定路径并退出')
    parser.add_argument('--gui', action='store_true', help='启动图形界面')

    return parser.parse_args()


def main():
    """Main entry point."""
    if '--gui' in sys.argv:
        from gui import launch_gui
        launch_gui()
        return 0

    args = parse_args()

    if args.generate_config:
        path = save_default_config(args.generate_config)
        print('默认配置已导出到: ' + path)
        return 0

    valid_sources = []
    for src in args.sources:
        expanded = os.path.abspath(os.path.expanduser(src))
        if not os.path.isdir(expanded):
            print(ERR_SOURCE_NOT_FOUND % src, file=sys.stderr)
        else:
            valid_sources.append(expanded)

    if not valid_sources:
        print(ERR_NO_SOURCES, file=sys.stderr)
        return 1

    project_config = args.project_config
    if not project_config:
        for src in valid_sources:
            candidate = os.path.join(src, '.filesorter.json')
            if os.path.isfile(candidate):
                project_config = candidate
                break

    config = load_config(
        user_config_path=args.config,
        project_config_path=project_config,
    )
    config = apply_cli_overrides(config, args)

    entries, results = run_scan_classify(
        valid_sources, config, verbose=args.verbose)

    if not entries:
        print('没有找到符合条件的文件。')
        return 0

    to_archive = [r for r in results if r.rule_name != '未分类']
    for r in results:
        if r.rule_name == '未分类':
            r.status = 'skipped'

    if to_archive:
        archive(to_archive, config.get('archiver', {}),
                dry_run=args.dry_run,
                verbose=args.verbose or not args.quiet)
    elif not args.quiet:
        print('没有需要归档的文件（均为未分类）。')

    use_color = not args.no_color

    if args.report == 'text':
        generate_terminal_report(results, use_color=use_color)
    elif args.report == 'json':
        json_str = generate_json_report(results, args.report_file)
        if args.report_file:
            print('JSON 报告已写入: ' + args.report_file)
        elif not args.quiet:
            print(json_str)
    elif args.report == 'csv':
        csv_str = generate_csv_report(results, args.report_file)
        if args.report_file:
            print('CSV 报告已写入: ' + args.report_file)
        elif not args.quiet:
            print(csv_str)

    return 0


if __name__ == '__main__':
    sys.exit(main())
