"""Bridge limits for an outgoing (approved) JPEG, checked offline before a package is built.

The production bridge refuses a photo over 1,100,000 bytes, a side over 2560 px, or more than
4,000,000 pixels. Stdlib only: the size is read from the JPEG start-of-frame header.
"""
from live_batch_input import need

MAX_BYTES = 1100000
MAX_SIDE = 2560
MAX_PIXELS = 4000000
_SOF = frozenset(range(0xC0, 0xD0)) - {0xC4, 0xC8, 0xCC}


def jpeg_size(data):
    need(isinstance(data, (bytes, bytearray)) and data[:2] == b'\xff\xd8', 'outgoing photo is not a JPEG')
    i, n = 2, len(data)
    while i + 4 <= n:
        need(data[i] == 0xFF, 'outgoing JPEG structure invalid')
        marker = data[i + 1]
        if marker == 0xFF: i += 1; continue
        if marker in (0x01,) or 0xD0 <= marker <= 0xD8: i += 2; continue
        length = int.from_bytes(data[i + 2:i + 4], 'big')
        need(length >= 2 and i + 2 + length <= n, 'outgoing JPEG structure invalid')
        if marker in _SOF:
            need(length >= 8, 'outgoing JPEG structure invalid')
            return int.from_bytes(data[i + 7:i + 9], 'big'), int.from_bytes(data[i + 5:i + 7], 'big')
        i += 2 + length
    raise ValueError('outgoing JPEG has no frame header')


def check_bridge_limits(data):
    """Refuse a photo the production bridge would refuse. Returns (width, height)."""
    need(0 < len(data) <= MAX_BYTES, 'outgoing photo over the bridge size limit (compress it first)')
    width, height = jpeg_size(data)
    need(1 <= width <= MAX_SIDE and 1 <= height <= MAX_SIDE and width * height <= MAX_PIXELS,
         'outgoing photo over the bridge pixel limit (compress it first)')
    return width, height
