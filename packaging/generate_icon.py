# -*- coding: utf-8 -*-
"""Generate a simple 48x48 PNG icon — compatible with Python 2.7 and Python 3."""

from __future__ import print_function
import struct
import zlib
import sys
import os

W, H = 48, 48
BLUE = (41, 98, 255)
WHITE = (255, 255, 255)
BG = (240, 240, 240)


def chunk(chunk_type, data):
    c = chunk_type + data
    crc = zlib.crc32(c) & 0xffffffff
    if crc > 0x7fffffff:
        crc -= 0x100000000  # signed 32-bit for Python 2 struct
    return struct.pack('>I', len(data)) + c + struct.pack('>i', crc)


def in_corner(x, y):
    """Check if pixel is in one of the four rounded corners."""
    r = 6
    corners = [(r, r), (W - 1 - r, r), (r, H - 1 - r), (W - 1 - r, H - 1 - r)]
    for cx, cy in corners:
        dx = x - cx
        dy = y - cy
        if dx * dx + dy * dy < r * r:
            return True
    return False


def draw_pixel(x, y):
    """Return (r, g, b) for pixel at (x, y)."""
    if in_corner(x, y):
        return BG

    # F letter bounds
    left = 12
    top = 10
    right = 38
    bottom = 30
    mid_y = (top + bottom) // 2

    if left <= x <= right and top <= y <= bottom:
        is_vertical = (x - left) <= 5
        is_top_bar = (y - top) <= 5
        is_mid_bar = abs(y - mid_y) <= 3 and (x - left) <= 30
        if is_vertical or is_top_bar or is_mid_bar:
            return WHITE
        return BLUE
    return BLUE


def build_png():
    raw_data = b''
    for y in range(H):
        raw_data += b'\x00'  # filter: none
        for x in range(W):
            r, g, b = draw_pixel(x, y)
            raw_data += bytes(bytearray([r, g, b]))

    ihdr = struct.pack('>IIBBBBB', W, H, 8, 2, 0, 0, 0)
    png = b'\x89PNG\r\n\x1a\n'
    png += chunk(b'IHDR', ihdr)
    png += chunk(b'IDAT', zlib.compress(raw_data))
    png += chunk(b'IEND', b'')
    return png


def main():
    outpath = sys.argv[1] if len(sys.argv) > 1 else 'file-sorter.png'
    outdir = os.path.dirname(outpath)
    if outdir and not os.path.exists(outdir):
        os.makedirs(outdir)
    with open(outpath, 'wb') as f:
        f.write(build_png())
    print('Icon written: %s (%dx%d)' % (outpath, W, H))


if __name__ == '__main__':
    main()
