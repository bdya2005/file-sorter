# -*- coding: utf-8 -*-
"""File scanner — recursive directory traversal producing FileEntry lists."""

import os
import stat
import fnmatch
import time

from models import FileEntry
from utils import detect_mime, get_ext, expand_path
from i18n import (
    SCAN_START, SCAN_DONE, SCAN_SKIP_SYMLINK,
    SCAN_SKIP_SIZE, SCAN_SKIP_DEPTH, SCAN_SKIP_EXCLUDE, SCAN_ACCESS_DENIED,
)


def _is_excluded(name, patterns):
    """Check if a filename matches any exclusion pattern."""
    for pat in patterns:
        if fnmatch.fnmatch(name, pat):
            return True
    return False


def scan_directory(root_path, scanner_config, verbose=False, skip_mime=False):
    """Scan a single directory tree and return FileEntry list.

    Args:
        root_path: Root directory to scan.
        scanner_config: Dict with keys max_depth, min_size, max_size,
            exclude_patterns, follow_symlinks, skip_hidden.
        verbose: Print per-file skip details.
        skip_mime: Skip MIME detection for speed when no MIME rules exist.

    Returns:
        List of FileEntry objects.
    """
    root_path = expand_path(root_path)
    if not os.path.isdir(root_path):
        print(SCAN_ACCESS_DENIED % root_path)
        return []

    max_depth = scanner_config.get('max_depth', 0)
    min_size = scanner_config.get('min_size', 0)
    max_size = scanner_config.get('max_size', 0)
    exclude_patterns = scanner_config.get('exclude_patterns', [])
    follow_symlinks = scanner_config.get('follow_symlinks', False)
    skip_hidden = scanner_config.get('skip_hidden', True)

    entries = []
    root_depth = root_path.rstrip(os.sep).count(os.sep)

    for dirpath, dirnames, filenames in os.walk(root_path, followlinks=follow_symlinks):
        current_depth = dirpath.rstrip(os.sep).count(os.sep) - root_depth
        if max_depth > 0 and current_depth >= max_depth:
            if verbose:
                print(SCAN_SKIP_DEPTH % dirpath)
            dirnames[:] = []
            continue

        if skip_hidden:
            dirnames[:] = [d for d in dirnames if not d.startswith('.')]

        for filename in filenames:
            full_path = os.path.join(dirpath, filename)

            if skip_hidden and filename.startswith('.'):
                if verbose:
                    print(SCAN_SKIP_EXCLUDE % full_path)
                continue

            if exclude_patterns and _is_excluded(filename, exclude_patterns):
                if verbose:
                    print(SCAN_SKIP_EXCLUDE % full_path)
                continue

            try:
                st = os.lstat(full_path)
            except (OSError, IOError):
                if verbose:
                    print(SCAN_ACCESS_DENIED % full_path)
                continue

            is_symlink = stat.S_ISLNK(st.st_mode)

            if is_symlink and not follow_symlinks:
                if verbose:
                    print(SCAN_SKIP_SYMLINK % full_path)
                continue

            if is_symlink and follow_symlinks:
                try:
                    st = os.stat(full_path)
                except (OSError, IOError):
                    if verbose:
                        print(SCAN_ACCESS_DENIED % full_path)
                    continue

            if not stat.S_ISREG(st.st_mode):
                continue

            size = st.st_size

            if min_size > 0 and size < min_size:
                if verbose:
                    print(SCAN_SKIP_SIZE % full_path)
                continue
            if max_size > 0 and size > max_size:
                if verbose:
                    print(SCAN_SKIP_SIZE % full_path)
                continue

            entry = FileEntry(
                path=full_path,
                relpath=os.path.relpath(full_path, root_path),
                name=filename,
                ext=get_ext(filename),
                size=size,
                mtime=st.st_mtime,
                ctime=st.st_ctime,
                mime_type=detect_mime(full_path) if not skip_mime else 'application/octet-stream',
                is_symlink=is_symlink,
            )
            entries.append(entry)

    return entries


def scan_multiple(source_dirs, scanner_config, verbose=False, skip_mime=False):
    """Scan multiple source directories.

    Uses ThreadPoolExecutor for parallel scanning when multiple sources exist.

    Args:
        source_dirs: List of root directory paths.
        scanner_config: Scanner configuration dict.
        verbose: Print progress details.
        skip_mime: Skip MIME detection.

    Returns:
        Combined list of FileEntry objects from all sources.
    """
    if verbose:
        print(SCAN_START)

    if len(source_dirs) <= 1:
        all_entries = []
        for src in source_dirs:
            entries = scan_directory(src, scanner_config, verbose=verbose,
                                     skip_mime=skip_mime)
            all_entries.extend(entries)
    else:
        try:
            from concurrent.futures import ThreadPoolExecutor, as_completed
        except ImportError:
            # Python 2.7 without futures package — fall back to sequential
            ThreadPoolExecutor = None

        if ThreadPoolExecutor is not None:
            all_entries = []
            with ThreadPoolExecutor(max_workers=min(len(source_dirs), 4)) as executor:
                futures = {
                    executor.submit(scan_directory, src, scanner_config,
                                    verbose, skip_mime): src
                    for src in source_dirs
                }
                for future in as_completed(futures):
                    src = futures[future]
                    try:
                        entries = future.result()
                        all_entries.extend(entries)
                    except (OSError, IOError) as e:
                        print(SCAN_ACCESS_DENIED % (src + ': ' + str(e)))
        else:
            all_entries = []
            for src in source_dirs:
                entries = scan_directory(src, scanner_config, verbose=verbose,
                                         skip_mime=skip_mime)
                all_entries.extend(entries)

    print(SCAN_DONE % len(all_entries))
    return all_entries
