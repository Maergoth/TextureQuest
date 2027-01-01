"""Lossless local storage for the approved 1K material maps only.

The manifest, lookup map and object roster describe the decoded DDS. Only
the local representation changes. Each object is independently readable.
"""
import hashlib
import os
import zlib

import numpy as np

import texturequest_graphics_catalog as catalog

PIXELS = sum((1024 >> m) ** 2 for m in range(9))
MIP_BYTES = PIXELS * 4
MIN_BYTES = 128 + MIP_BYTES
MAGIC = {1: b'TQM1Z001', 4: b'TQM1B004'}


def require(condition):
    if not condition:
        raise ValueError('Invalid compressed material map')


def eligible(size):
    return type(size) is int and MIN_BYTES <= size <= MIN_BYTES + 4096


def pack_blocks(planes):
    """Sixteen signed byte differences per block. Widths are 0, 2, 4, 6, 8.

    A byte per block selects the width. Grouping by width lets us pack and
    verify whole arrays in the launcher and stream them in the native reader.
    """
    x = planes.reshape(-1, 16)
    magnitude = (x << 1) ^ (np.uint8(0) - (x >> 7))
    widths = np.array([(v.bit_length()+1)//2 for v in range(256)], np.uint8)
    codes = widths[magnitude.max(axis=1)]
    a, b, c, d = np.split(x[codes == 1], 4, axis=1)
    two = (a & 3) | ((b & 3) << 2) | ((c & 3) << 4) | (d << 6)
    lo, hi = np.split(x[codes == 2], 2, axis=1)
    four = (lo & 15) | (hi << 4)
    # For six-bit values, put the fourth group of four into the top two
    # bits of each of the first three groups.
    a, b, c, d = np.split(x[codes == 3], 4, axis=1)
    six = np.concatenate(((a & 63) | (d << 6), (b & 63) | ((d << 4) & 192),
                          (c & 63) | ((d << 2) & 192)), axis=1)
    return b''.join(part.tobytes() for part in (codes, two, four, six, x[codes == 4]))


def unpack_blocks(body):
    blocks = MIP_BYTES // 16
    require(len(body) >= blocks)
    codes = np.frombuffer(body, np.uint8, blocks)
    require(codes.max() <= 4 and len(body) == blocks + int(codes.sum()) * 4)
    out = np.zeros((blocks, 16), np.uint8)
    pos = blocks
    for code in (1, 2, 3, 4):
        mask = codes == code
        count = int(mask.sum()) * code * 4
        data = np.frombuffer(body, np.uint8, count, pos).reshape(-1, code * 4)
        pos += count
        if code == 4:
            out[mask] = data
            continue
        if code == 3:
            a, b, c = np.split(data, 3, axis=1)
            d = (a >> 6) | ((b >> 4) & 12) | ((c >> 2) & 48)
            data = np.concatenate((data, d), axis=1)
        else:
            data = np.concatenate([data >> k for k in range(0, 8, code * 2)], axis=1)
        sign = 1 << (code * 2 - 1)
        out[mask] = ((data & (sign * 2 - 1)) ^ sign) - sign
    return out


def encode(raw, scalar):
    """Separate interleaved bytes, then record differences within each plane."""
    require(eligible(len(raw)))
    layout, pixels, tail = catalog.decode_dds(raw)
    require(layout[:3] == (1024, 1024, 9) and layout[3] in (4, 7) and len(pixels) == MIP_BYTES)
    data = np.frombuffer(pixels, np.uint8).reshape(PIXELS, 4)
    if scalar:
        require(layout[3] == 4 and np.all(data == data[:, :1]))
        data = data[:, :1]
    planes = data.T.copy()
    np.subtract(data.T[:, 1:], data.T[:, :-1], out=planes[:, 1:])
    body = zlib.compress(planes, 1) if scalar else pack_blocks(planes)
    packed = MAGIC[len(planes)] + raw[:128] + tail + body
    require(len(packed) < len(raw))
    return packed


def decode(packed, size, digest):
    require(eligible(size))
    offset = 8 + size - MIP_BYTES
    require(offset < len(packed) < size and packed[:8] in MAGIC.values())
    count = 1 if packed[:8] == MAGIC[1] else 4
    expected = count * PIXELS
    encoded = memoryview(packed)[offset:]
    if count == 4:
        body = unpack_blocks(encoded)
    else:
        decoder = zlib.decompressobj()
        try:
            body = decoder.decompress(encoded, expected + 1)
        except zlib.error as error:
            raise ValueError('Damaged compressed map') from error
        require(len(body) == expected and decoder.eof and not decoder.unused_data and not decoder.unconsumed_tail)
    planes = np.frombuffer(body, np.uint8).reshape(count, PIXELS)
    out = np.add.accumulate(planes, axis=1, dtype=np.uint8)
    pixels = np.empty((PIXELS, 4), np.uint8)
    pixels[:] = out.T
    raw = packed[8:136] + pixels.tobytes() + packed[136:offset]
    require(raw[:4] == b'DDS ' and len(raw) == size and hashlib.sha256(raw).hexdigest() == digest)
    return raw


def read(stream, stored, obj):
    """Use only the released logical length to bound memory allocations."""
    require(eligible(obj['bytes']) and 136 < stored < obj['bytes'] and
            os.fstat(stream.fileno()).st_nlink == 1)
    packed = stream.read(stored + 1)
    require(len(packed) == stored)
    return decode(packed, obj['bytes'], obj['sha256'])


def verify(path, obj, *, full=True):
    with catalog.held(path) as (stream, identity):
        stored = identity[2]
        if full:
            read(stream, stored, obj)
        else:
            require(eligible(obj['bytes']) and 136 < stored < obj['bytes'] and
                    os.fstat(stream.fileno()).st_nlink == 1 and stream.read(8) in MAGIC.values())
        return stored
