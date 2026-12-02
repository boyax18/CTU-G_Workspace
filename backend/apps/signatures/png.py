"""Strict, standard-library PNG validation for signature images (MT-04). No third-party image library.

Accepts only what a signature needs: an 8-bit, non-interlaced PNG (grayscale, RGB, palette, grayscale+alpha or
RGBA) with a bounded size and dimensions, valid chunk CRCs, only harmless chunk types (no text or EXIF
metadata), a decompressed size that matches its dimensions exactly (decompression-bomb guard), and enough
visible "ink" to be a real signature. Anything else is refused with a fixed reason code; the submitted content
is never echoed or logged.
"""

import struct
import zlib
from itertools import accumulate, repeat
from operator import add

SIGNATURE = b"\x89PNG\r\n\x1a\n"
MAX_BYTES = 300_000
MIN_WIDTH, MAX_WIDTH = 60, 1000
MIN_HEIGHT, MAX_HEIGHT = 20, 400
MIN_INK_PIXELS = 40
MAX_INK_RATIO = 0.85
CHANNELS = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}
ALLOWED_CHUNKS = frozenset({b"IHDR", b"PLTE", b"IDAT", b"IEND", b"tRNS", b"gAMA", b"cHRM", b"sRGB", b"pHYs", b"bKGD"})


class PNGRejected(ValueError):
    """A fixed reason code: too_large, not_png, unsupported, dimensions, corrupt, empty, not_signature."""

    def __init__(self, reason):
        self.reason = reason
        super().__init__("The signature image was refused.")


def _chunks(data):
    position = len(SIGNATURE)
    while position < len(data):
        if position + 12 > len(data):
            raise PNGRejected("corrupt")
        length, kind = struct.unpack(">I4s", data[position:position + 8])
        end = position + 12 + length
        if length > len(data) or end > len(data):
            raise PNGRejected("corrupt")
        body = data[position + 8:position + 8 + length]
        if zlib.crc32(kind + body) & 0xFFFFFFFF != struct.unpack(">I", data[end - 4:end])[0]:
            raise PNGRejected("corrupt")
        yield kind, body
        position = end
        if kind == b"IEND":
            if position != len(data):
                raise PNGRejected("corrupt")  # nothing may follow IEND
            return
    raise PNGRejected("corrupt")


def _unfilter(raw, width, height, bpp):
    stride = width * bpp
    previous = bytes(stride)
    rows = []
    for y in range(height):
        start = y * (stride + 1)
        kind, line = raw[start], raw[start + 1:start + 1 + stride]
        if kind == 0:
            row = line
        elif kind == 1:  # Sub: cumulative per channel
            out = bytearray(stride)
            for channel in range(bpp):
                out[channel::bpp] = bytes(value & 0xFF for value in accumulate(line[channel::bpp]))
            row = bytes(out)
        elif kind == 2:  # Up
            row = bytes(map(int.__and__, map(add, line, previous), repeat(0xFF)))
        elif kind == 3:  # Average
            out = bytearray(stride)
            for i in range(stride):
                left = out[i - bpp] if i >= bpp else 0
                out[i] = (line[i] + ((left + previous[i]) >> 1)) & 0xFF
            row = bytes(out)
        elif kind == 4:  # Paeth
            out = bytearray(stride)
            for i in range(stride):
                a = out[i - bpp] if i >= bpp else 0
                b = previous[i]
                c = previous[i - bpp] if i >= bpp else 0
                p = a + b - c
                pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
                predictor = a if pa <= pb and pa <= pc else (b if pb <= pc else c)
                out[i] = (line[i] + predictor) & 0xFF
            row = bytes(out)
        else:
            raise PNGRejected("corrupt")
        rows.append(row)
        previous = row
    return rows


def _ink(rows, color_type, palette, transparency):
    """Count pixels dark and opaque enough to be signature strokes."""
    ink = 0
    for row in rows:
        if color_type == 6:
            for r, g, b, a in zip(row[0::4], row[1::4], row[2::4], row[3::4]):
                ink += a >= 64 and (r * 299 + g * 587 + b * 114) <= 200_000
        elif color_type == 2:
            for r, g, b in zip(row[0::3], row[1::3], row[2::3]):
                ink += (r * 299 + g * 587 + b * 114) <= 200_000
        elif color_type == 4:
            for v, a in zip(row[0::2], row[1::2]):
                ink += a >= 64 and v <= 200
        elif color_type == 0:
            ink += sum(1 for v in row if v <= 200)
        else:
            for index in row:
                if index * 3 + 2 >= len(palette):
                    raise PNGRejected("corrupt")
                alpha = transparency[index] if index < len(transparency) else 255
                r, g, b = palette[index * 3:index * 3 + 3]
                ink += alpha >= 64 and (r * 299 + g * 587 + b * 114) <= 200_000
    return ink


def validate(data):
    """Return (width, height) for an acceptable signature PNG; raise PNGRejected otherwise."""
    if type(data) is not bytes or not data:
        raise PNGRejected("empty")
    if len(data) > MAX_BYTES:
        raise PNGRejected("too_large")
    if not data.startswith(SIGNATURE):
        raise PNGRejected("not_png")
    header, palette, transparency, idat, seen = None, b"", b"", [], []
    for kind, body in _chunks(data):
        if kind not in ALLOWED_CHUNKS:
            raise PNGRejected("unsupported")  # text, EXIF and other metadata are refused, not stored
        if not seen and kind != b"IHDR":
            raise PNGRejected("corrupt")
        seen.append(kind)
        if kind == b"IHDR":
            if header is not None or len(body) != 13:
                raise PNGRejected("corrupt")
            header = struct.unpack(">IIBBBBB", body)
        elif kind == b"PLTE":
            if len(body) % 3 or not 3 <= len(body) <= 768:
                raise PNGRejected("corrupt")
            palette = body
        elif kind == b"tRNS":
            transparency = body
        elif kind == b"IDAT":
            idat.append(body)
    width, height, depth, color_type, compression, filtering, interlace = header
    if depth != 8 or color_type not in CHANNELS or (compression, filtering, interlace) != (0, 0, 0):
        raise PNGRejected("unsupported")
    if not (MIN_WIDTH <= width <= MAX_WIDTH and MIN_HEIGHT <= height <= MAX_HEIGHT):
        raise PNGRejected("dimensions")
    if not idat or (color_type == 3 and not palette):
        raise PNGRejected("corrupt")
    bpp = CHANNELS[color_type]
    expected = height * (1 + width * bpp)
    decompressor = zlib.decompressobj()
    try:
        raw = decompressor.decompress(b"".join(idat), expected + 1)
    except zlib.error as exc:
        raise PNGRejected("corrupt") from exc
    if len(raw) != expected or decompressor.unconsumed_tail:
        raise PNGRejected("corrupt")  # also refuses a decompression bomb
    ink = _ink(_unfilter(raw, width, height, bpp), color_type, palette, transparency)
    if ink < MIN_INK_PIXELS:
        raise PNGRejected("empty")
    if ink > MAX_INK_RATIO * width * height:
        raise PNGRejected("not_signature")
    return width, height
