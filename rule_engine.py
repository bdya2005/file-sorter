# -*- coding: utf-8 -*-
"""Rule matching engine — evaluates FileEntry against classification rules."""

import os
import re
import fnmatch
import time

from i18n import CLASSIFY_MATCHED


def _match_list(value, candidates):
    """Check if value (case-insensitive) is in candidates. Empty list matches nothing."""
    if not candidates:
        return False
    return value.lower() in [c.lower() for c in candidates]


def _match_any_contains(value, substrings):
    """Check if value contains any substring (OR logic). Empty list matches nothing."""
    if not substrings:
        return False
    for sub in substrings:
        if sub in value:
            return True
    return False


def _match_any_prefix(value, prefixes):
    """Check if value starts with any prefix (OR logic)."""
    if not prefixes:
        return True
    for prefix in prefixes:
        if value.startswith(prefix):
            return True
    return False


def _match_any_suffix(value, suffixes):
    """Check if filename (without extension) ends with any suffix."""
    if not suffixes:
        return True
    name_no_ext = os.path.splitext(value)[0]
    for suffix in suffixes:
        if name_no_ext.endswith(suffix):
            return True
    return False


def _match_any_glob(value, patterns):
    """Check if value matches any glob pattern."""
    if not patterns:
        return True
    for pat in patterns:
        if fnmatch.fnmatch(value, pat):
            return True
    return False


def _match_any_regex(value, patterns):
    """Check if value matches any regex pattern."""
    if not patterns:
        return True
    for pat in patterns:
        try:
            if re.search(pat, value):
                return True
        except re.error:
            pass
    return False


def _match_mime_prefix(mime_type, prefixes):
    """Check if MIME type starts with any prefix."""
    if not prefixes:
        return True
    if isinstance(prefixes, str):
        prefixes = [prefixes]
    for prefix in prefixes:
        if mime_type.startswith(prefix):
            return True
    return False


def _match_size_range(size_bytes, min_size_mb, max_size_mb):
    """Check if file size is within the given MB range."""
    size_mb = size_bytes / (1024.0 * 1024.0)
    if min_size_mb is not None and size_mb < min_size_mb:
        return False
    if max_size_mb is not None and size_mb > max_size_mb:
        return False
    return True


def _match_time_range(timestamp, max_days):
    """Check if timestamp is within N days from now."""
    if max_days is None:
        return True
    cutoff = time.time() - (max_days * 86400.0)
    return timestamp >= cutoff


def _match_path_contains(entry_path, substrings):
    """Check if entry path contains any substring."""
    if not substrings:
        return True
    for sub in substrings:
        if sub in entry_path:
            return True
    return False


def match_rule(entry, rule):
    """Evaluate whether a FileEntry matches a rule.

    All match conditions use AND logic (all must pass).

    Args:
        entry: FileEntry to evaluate.
        rule: Rule dict with structure::
            {
                'name': 'Rule name',
                'priority': 10,
                'match': {
                    'ext': ['.pdf'],
                    'mime': ['application/pdf'],
                    'mime_prefix': 'video/',
                    'name': ['Dockerfile'],
                    'name_contains': ['report'],
                    'name_prefix': ['IMG_'],
                    'name_suffix': ['_draft'],
                    'name_pattern': ['IMG_*.jpg'],
                    'name_regex': [r'^\\d{8}_'],
                    'min_size_mb': 0,
                    'max_size_mb': 100,
                    'mtime_days': 7,
                    'ctime_days': 30,
                    'path_contains': ['/Downloads/'],
                },
                'target': 'Documents/PDF',
            }

    Returns:
        True if the entry matches all conditions, False otherwise.
    """
    match = rule.get('match', {})
    if not match:
        return False

    if 'ext' in match and not _match_list(entry.ext, match['ext']):
        return False
    if 'mime' in match and not _match_list(entry.mime_type, match['mime']):
        return False
    if 'mime_prefix' in match and not _match_mime_prefix(entry.mime_type, match['mime_prefix']):
        return False
    if 'name' in match and not _match_list(entry.name, match['name']):
        return False

    # name_contains fallback: empty keywords use target directory name
    if 'name_contains' in match:
        substrings = match['name_contains']
        if not substrings:
            target = rule.get('target', '')
            if target:
                substrings = [target.split('/')[-1]]
        if not _match_any_contains(entry.name, substrings):
            return False

    if 'name_prefix' in match and not _match_any_prefix(entry.name, match['name_prefix']):
        return False
    if 'name_suffix' in match and not _match_any_suffix(entry.name, match['name_suffix']):
        return False
    if 'name_pattern' in match and not _match_any_glob(entry.name, match['name_pattern']):
        return False
    if 'name_regex' in match and not _match_any_regex(entry.name, match['name_regex']):
        return False
    if not _match_size_range(entry.size, match.get('min_size_mb'), match.get('max_size_mb')):
        return False
    if 'mtime_days' in match and not _match_time_range(entry.mtime, match['mtime_days']):
        return False
    if 'ctime_days' in match and not _match_time_range(entry.ctime, match['ctime_days']):
        return False
    if 'path_contains' in match and not _match_path_contains(entry.path, match['path_contains']):
        return False

    return True


def sort_rules(rules):
    """Sort rules: deeper target paths first, then by priority (lower = higher)."""
    def _sort_key(r):
        target = r.get('target', '')
        depth = -target.count('/')
        return (depth, r.get('priority', 100))
    return sorted(rules, key=_sort_key)
