# -*- coding: utf-8 -*-
"""Shared scan→classify pipeline used by both CLI and GUI."""

import os

from scanner import scan_multiple
from classifier import classify
from plugins import load_plugins, apply_plugins
from utils import expand_path
from config import PLUGIN_DIR


def run_scan_classify(sources, config, target_root=None, verbose=False,
                       progress_callback=None):
    """Scan source directories and classify all found files.

    Args:
        sources: List of source directory paths.
        config: Full configuration dict.
        target_root: Archive root (defaults to config['archiver']['target_root']).
        verbose: Print progress details.
        progress_callback: Optional callable(percent) for progress updates.

    Returns:
        (entries, results) tuple. Both are empty lists if no files found.
    """
    if progress_callback:
        progress_callback(15)

    need_mime = any(
        r.get('match', {}).get('mime') or r.get('match', {}).get('mime_prefix')
        for r in config.get('rules', [])
    )

    entries = scan_multiple(
        sources,
        config.get('scanner', {}),
        verbose=verbose,
        skip_mime=not need_mime,
    )

    if not entries:
        if progress_callback:
            progress_callback(100)
        return [], []

    classifiers = load_plugins(PLUGIN_DIR)
    for entry in entries:
        plugin_result = apply_plugins(entry, classifiers)
        if plugin_result:
            entry._plugin_category = plugin_result

    if progress_callback:
        progress_callback(50)

    if target_root is None:
        target_root = config['archiver']['target_root']

    results = classify(
        entries,
        config.get('rules', []),
        target_root=target_root,
        keep_structure=config['archiver'].get('keep_structure', False),
        verbose=verbose,
    )

    for result in results:
        if hasattr(result.entry, '_plugin_category'):
            plugin_cat = result.entry._plugin_category
            tgt_root = expand_path(target_root)
            result.target_path = os.path.normpath(
                os.path.join(tgt_root, plugin_cat, result.entry.name))
            result.rule_name = '[插件] ' + plugin_cat

    return entries, results
