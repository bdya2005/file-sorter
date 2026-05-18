# -*- coding: utf-8 -*-
"""Data models for file entries and classification results."""


class FileEntry:
    """File metadata collected during scanning."""

    __slots__ = (
        'path', 'relpath', 'name', 'ext', 'size',
        'mtime', 'ctime', 'mime_type', 'sha256', 'is_symlink',
    )

    def __init__(self, path, relpath, name, ext, size,
                 mtime, ctime, mime_type, is_symlink=False):
        self.path = path
        self.relpath = relpath
        self.name = name
        self.ext = ext
        self.size = size
        self.mtime = mtime
        self.ctime = ctime
        self.mime_type = mime_type
        self.sha256 = None
        self.is_symlink = is_symlink

    def to_dict(self):
        """Serialize to dict for JSON export."""
        return {
            'path': self.path,
            'relpath': self.relpath,
            'name': self.name,
            'ext': self.ext,
            'size': self.size,
            'mtime': self.mtime,
            'ctime': self.ctime,
            'mime_type': self.mime_type,
            'sha256': self.sha256,
            'is_symlink': self.is_symlink,
        }

    def __repr__(self):
        return '<FileEntry name=%r size=%d>' % (self.name, self.size)


class CategoryResult:
    """Classification result linking a FileEntry to its target path."""

    __slots__ = ('entry', 'target_path', 'rule_name', 'action', 'status')

    def __init__(self, entry, target_path, rule_name='', action='copy', status='pending'):
        self.entry = entry
        self.target_path = target_path
        self.rule_name = rule_name
        self.action = action
        self.status = status

    def to_dict(self):
        """Serialize to dict for JSON export."""
        return {
            'entry': self.entry.to_dict(),
            'target_path': self.target_path,
            'rule_name': self.rule_name,
            'action': self.action,
            'status': self.status,
        }


# Archive mode constants
ARCHIVE_COPY = 'copy'
ARCHIVE_MOVE = 'move'
ARCHIVE_SYMLINK = 'symlink'
ARCHIVE_HARDLINK = 'hardlink'

ARCHIVE_MODES = (ARCHIVE_COPY, ARCHIVE_MOVE, ARCHIVE_SYMLINK, ARCHIVE_HARDLINK)

ARCHIVE_MODE_LABELS = {
    ARCHIVE_COPY: '复制',
    ARCHIVE_MOVE: '移动',
    ARCHIVE_SYMLINK: '符号链接',
    ARCHIVE_HARDLINK: '硬链接',
}

# Conflict resolution constants
CONFLICT_SKIP = 'skip'
CONFLICT_RENAME = 'rename'
CONFLICT_OVERWRITE = 'overwrite'
CONFLICT_ASK = 'ask'

CONFLICT_MODES = (CONFLICT_SKIP, CONFLICT_RENAME, CONFLICT_OVERWRITE, CONFLICT_ASK)

CONFLICT_MODE_LABELS = {
    CONFLICT_SKIP: '跳过',
    CONFLICT_RENAME: '重命名',
    CONFLICT_OVERWRITE: '覆盖',
    CONFLICT_ASK: '询问',
}
