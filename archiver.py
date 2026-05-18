# -*- coding: utf-8 -*-
"""Archive executor — copy/move/symlink/hardlink files with dedup and conflict resolution."""

import os
import shutil

try:
    input = raw_input
except NameError:
    pass

from models import (
    ARCHIVE_COPY, ARCHIVE_MOVE, ARCHIVE_SYMLINK, ARCHIVE_HARDLINK,
    CONFLICT_SKIP, CONFLICT_RENAME, CONFLICT_OVERWRITE, CONFLICT_ASK,
    ARCHIVE_MODES, CONFLICT_MODES,
)
from utils import file_sha256, ensure_dir, human_size
from i18n import (
    ARCHIVE_START, ARCHIVE_DONE, ARCHIVE_DRY_RUN,
    ARCHIVE_COPY as MSG_COPY, ARCHIVE_MOVE as MSG_MOVE,
    ARCHIVE_SYMLINK as MSG_SYMLINK, ARCHIVE_HARDLINK as MSG_HARDLINK,
    ARCHIVE_SKIP_DUP, ARCHIVE_SKIP_EXISTS, ARCHIVE_RENAME,
    ARCHIVE_FAILED, ARCHIVE_CONFLICT_ASK,
)


def _resolve_conflict(src_path, target_path, conflict_mode):
    """Handle target path conflict.

    Returns:
        (target_path, action) where action is 'ok', 'skip', 'rename', or 'overwrite'.
        Returns (None, 'skip') if the file should be skipped.
    """
    if not os.path.exists(target_path):
        return target_path, 'ok'

    if conflict_mode == CONFLICT_SKIP:
        return None, 'skip'
    elif conflict_mode == CONFLICT_RENAME:
        new_path = _generate_rename_path(target_path)
        return new_path, 'rename'
    elif conflict_mode == CONFLICT_OVERWRITE:
        return target_path, 'overwrite'
    elif conflict_mode == CONFLICT_ASK:
        print(ARCHIVE_CONFLICT_ASK % target_path)
        choice = input('> ').strip().lower()
        if choice == 's':
            return None, 'skip'
        elif choice == 'o':
            return target_path, 'overwrite'
        else:
            new_path = _generate_rename_path(target_path)
            return new_path, 'rename'

    return None, 'skip'


def _generate_rename_path(target_path):
    """Generate a numbered suffix path to avoid collisions."""
    base, ext = os.path.splitext(target_path)
    counter = 1
    while True:
        new_path = '%s_%d%s' % (base, counter, ext)
        if not os.path.exists(new_path):
            return new_path
        counter += 1


def _is_duplicate(src_path, target_path):
    """Check if two files are identical (size → 4KB header → full hash)."""
    if not os.path.exists(target_path):
        return False
    try:
        src_stat = os.stat(src_path)
        tgt_stat = os.stat(target_path)
    except OSError:
        return False
    if src_stat.st_size != tgt_stat.st_size:
        return False
    try:
        with open(src_path, 'rb') as fs, open(target_path, 'rb') as ft:
            if fs.read(4096) != ft.read(4096):
                return False
    except (IOError, OSError):
        return False
    src_hash = file_sha256(src_path)
    tgt_hash = file_sha256(target_path)
    if src_hash is None or tgt_hash is None:
        return False
    return src_hash == tgt_hash


def _execute_action(src_path, target_path, action_mode):
    """Perform a single copy/move/link operation."""
    if action_mode == ARCHIVE_COPY:
        shutil.copy2(src_path, target_path)
    elif action_mode == ARCHIVE_MOVE:
        shutil.move(src_path, target_path)
    elif action_mode == ARCHIVE_SYMLINK:
        if os.path.islink(target_path) or os.path.exists(target_path):
            os.remove(target_path)
        os.symlink(src_path, target_path)
    elif action_mode == ARCHIVE_HARDLINK:
        os.link(src_path, target_path)


def archive(results, archiver_config, dry_run=False, verbose=False):
    """Execute archive operations on classified results.

    Args:
        results: List of CategoryResult objects.
        archiver_config: Dict with keys mode, conflict.
        dry_run: If True, preview without executing.
        verbose: Print per-file progress.

    Returns:
        (success_count, skipped_count, failed_count) tuple.
    """
    mode = archiver_config.get('mode', ARCHIVE_COPY)
    conflict_mode = archiver_config.get('conflict', CONFLICT_RENAME)

    if mode not in ARCHIVE_MODES:
        mode = ARCHIVE_COPY
    if conflict_mode not in CONFLICT_MODES:
        conflict_mode = CONFLICT_RENAME

    if dry_run:
        print(ARCHIVE_DRY_RUN)
    else:
        print(ARCHIVE_START % mode)

    success_count = skipped_count = failed_count = 0
    total_size = 0

    MSG_MAP = {
        ARCHIVE_COPY: MSG_COPY, ARCHIVE_MOVE: MSG_MOVE,
        ARCHIVE_SYMLINK: MSG_SYMLINK, ARCHIVE_HARDLINK: MSG_HARDLINK,
    }
    action_msg = MSG_MAP.get(mode, MSG_COPY)

    for result in results:
        src = result.entry.path
        target = result.target_path

        if not os.path.isfile(src):
            if verbose:
                print(ARCHIVE_FAILED % (src, '源文件不存在'))
            result.status = 'failed'
            failed_count += 1
            continue

        if os.path.exists(target):
            if _is_duplicate(src, target):
                if verbose:
                    print(ARCHIVE_SKIP_DUP % src)
                result.status = 'skipped'
                skipped_count += 1
                continue

            resolved_target, resolution = _resolve_conflict(src, target, conflict_mode)
            if resolved_target is None:
                if verbose:
                    print(ARCHIVE_SKIP_EXISTS % src)
                result.status = 'skipped'
                skipped_count += 1
                continue
            target = resolved_target

        if verbose or dry_run:
            print(action_msg % (src, target))

        if not dry_run:
            try:
                ensure_dir(os.path.dirname(target))
                _execute_action(src, target, mode)
                result.status = 'done'
                success_count += 1
                result.entry.sha256 = result.entry.sha256 or file_sha256(src)
                total_size += result.entry.size
            except (IOError, OSError) as e:
                print(ARCHIVE_FAILED % (src, str(e)))
                result.status = 'failed'
                failed_count += 1
        else:
            success_count += 1
            total_size += result.entry.size

        result.action = mode

    print(ARCHIVE_DONE % (success_count, skipped_count, failed_count))
    return success_count, skipped_count, failed_count
