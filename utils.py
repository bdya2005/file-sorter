# -*- coding: utf-8 -*-
"""Shared utilities — hashing, MIME detection, path helpers."""

import os
import hashlib
import mimetypes


def expand_path(path):
    """Expand ~ and resolve to absolute path."""
    return os.path.abspath(os.path.expanduser(path))


def ensure_dir(path):
    """Create directory if it doesn't exist."""
    if path and not os.path.exists(path):
        try:
            os.makedirs(path)
        except OSError:
            pass


def get_ext(name):
    """Return lowercase file extension including dot, or ''."""
    return os.path.splitext(name)[1].lower()


def file_sha256(filepath):
    """Compute SHA256 hash of a file. Returns None on I/O error."""
    h = hashlib.sha256()
    try:
        with open(filepath, 'rb') as f:
            while True:
                chunk = f.read(65536)
                if not chunk:
                    break
                h.update(chunk)
        return h.hexdigest()
    except (IOError, OSError):
        return None


def detect_mime(filepath):
    """Detect MIME type via magic bytes with extension fallback."""
    magic_map = {
        b'\x89PNG\r\n\x1a\n': 'image/png',
        b'\xff\xd8\xff': 'image/jpeg',
        b'GIF8': 'image/gif',
        b'%PDF': 'application/pdf',
        b'PK\x03\x04': 'application/zip',
        b'Rar!\x1a\x07': 'application/x-rar-compressed',
        b'\x1f\x8b\x08': 'application/gzip',
        b'BZh': 'application/x-bzip2',
        b'\x7fELF': 'application/x-executable',
    }
    try:
        with open(filepath, 'rb') as f:
            header = f.read(16)
    except (IOError, OSError):
        return 'application/octet-stream'

    for magic, mime in magic_map.items():
        if header.startswith(magic):
            return mime

    ext = get_ext(filepath)
    mime_type, _ = mimetypes.guess_type('x' + ext)
    return mime_type or 'application/octet-stream'


def human_size(size_bytes):
    """Format byte count as human-readable string."""
    for unit in ('B', 'KB', 'MB', 'GB', 'TB'):
        if size_bytes < 1024.0:
            return '%.1f %s' % (size_bytes, unit)
        size_bytes /= 1024.0
    return '%.1f PB' % size_bytes
