# -*- coding: utf-8 -*-
"""Classifier — drives the rule engine to assign FileEntries to target categories."""

import os

from rule_engine import match_rule, sort_rules
from models import CategoryResult
from utils import expand_path
from i18n import CLASSIFY_START, CLASSIFY_DONE, CLASSIFY_MATCHED, CLASSIFY_UNCATERGORIZED

DEFAULT_CATEGORY = '未分类'


def _build_target_path(entry, target_base, rule_target, keep_structure=False):
    """Build the full destination path for an entry.

    Args:
        entry: FileEntry.
        target_base: Archive root directory (expanded).
        rule_target: Rule-defined subdirectory, e.g. 'Images/Screenshots'.
        keep_structure: Preserve original relative directory structure.

    Returns:
        Normalized absolute target path.
    """
    if keep_structure and entry.relpath:
        target = os.path.join(target_base, rule_target, entry.relpath)
    else:
        target = os.path.join(target_base, rule_target, entry.name)
    return os.path.normpath(target)


def classify(entries, rules, target_root='~/归档', keep_structure=False, verbose=False):
    """Classify FileEntries by matching against rules in priority order.

    Args:
        entries: List of FileEntry objects.
        rules: List of rule dicts.
        target_root: Archive root directory.
        keep_structure: If True, preserve relative directory structure in target.
        verbose: Print match details.

    Returns:
        List of CategoryResult objects. Unmatched entries receive
        rule_name='未分类'.
    """
    print(CLASSIFY_START)

    target_root = expand_path(target_root)
    sorted_rules = sort_rules(rules)
    results = []

    for entry in entries:
        matched = False
        for rule in sorted_rules:
            if match_rule(entry, rule):
                rule_name = rule.get('name', '(unnamed)')
                rule_target = rule.get('target', DEFAULT_CATEGORY)
                target_path = _build_target_path(entry, target_root, rule_target, keep_structure)
                results.append(CategoryResult(
                    entry=entry, target_path=target_path, rule_name=rule_name))
                if verbose:
                    print(CLASSIFY_MATCHED % (entry.name, rule_target))
                matched = True
                break

        if not matched:
            target_path = _build_target_path(entry, target_root, DEFAULT_CATEGORY, keep_structure)
            results.append(CategoryResult(
                entry=entry, target_path=target_path, rule_name=DEFAULT_CATEGORY))
            if verbose:
                print(CLASSIFY_UNCATERGORIZED % entry.name)

    classified = sum(1 for r in results if r.rule_name != DEFAULT_CATEGORY)
    uncategorized = sum(1 for r in results if r.rule_name == DEFAULT_CATEGORY)
    print(CLASSIFY_DONE % (classified, uncategorized))
    return results


def get_category_summary(results):
    """Count files per category.

    Returns:
        Dict mapping category name to file count.
    """
    summary = {}
    for r in results:
        cat = r.rule_name or DEFAULT_CATEGORY
        summary[cat] = summary.get(cat, 0) + 1
    return summary
