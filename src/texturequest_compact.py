"""Compact v1 local DDS representation for the reviewed 1.3.6 selection.

The object name and the release roster use the original SHA-256. The immutable
index binds that identity to the exact allowed decoded bytes. Color is lossless.
Only generated 1K normal and gloss levels use reduced precision. Custom armor,
signed reflection vectors and unrecognized objects are outside this codec.
"""
from functools import lru_cache
import hashlib
from pathlib import Path
import struct
import threading
from typing import NamedTuple

import numpy as np
import zstandard as zstd

from texturequest_graphics_catalog import decode_dds, MAX_DDS
from texturequest_map_cache import PIXELS
from texturequest_materials import BGRA

MAGIC = b'TQCP0001'
INDEX_SHA256 = 'b3b2e5a6e545b908444934807be016928d65c033b62a7d3a5e65d659a12a74d1'
RECORD = struct.Struct('<32s32sBIIII')
COUNT = 39429
_INDEX = Path(__file__).resolve().parent / 'assets' / 'compact-v1.bin'
_STRIDES = {1: 8, 2: 16, 3: 16, 4: 4}
_THREADS = threading.local()

# PF64 uses stops 0..15 for controls, then tangent normals. A standalone
# palette entry is always preserved, even in generated detail levels.
_INV = np.zeros((256, 256), np.uint8)
_INV[BGRA[:, 0], BGRA[:, 2]] = np.arange(256)
_PALETTE = BGRA.view('<u4').ravel()
_VALUES = np.arange(256)
_NORMAL = (np.rint(_VALUES / 5) * 5).astype(np.uint8)
_NORMAL[127:129] = [127, 128]
# Residues 8 and 9 straddle PackGloss's rounding boundary. Keep both.
_STOPS = np.array([0, 4, 8, 9, 13, 17])
_NEAREST = np.argmin(abs(_VALUES[:, None] % 17 - _STOPS), axis=1)
_GLOSS = (_VALUES // 17 * 17 + _STOPS[_NEAREST]).astype(np.uint8)


class _Entry(NamedTuple):
    source: bytes
    target: bytes
    mode: int
    width: int
    pixels: int
    family: int
    size: int

    @property
    def top(self):
        return (1024**2 - self.width**2) * 4 // 3

    @property
    def body_size(self):
        if self.mode == 2:
            stride = _STRIDES[self.family]
            return self.pixels if stride == 4 else self.pixels + 2 * (self.pixels // stride)
        return (1 if self.mode == 3 else 4) * self.top + PIXELS - self.top


def _require(valid, message):
    if not valid:
        raise ValueError('Invalid compact cache ' + message)


@lru_cache(maxsize=1)
def _index():
    try:
        with _INDEX.open('rb') as stream:
            data = stream.read(COUNT * RECORD.size + 1)
    except OSError as error:
        raise ValueError('Compact texture index unavailable') from error
    _require(len(data) == COUNT * RECORD.size and hashlib.sha256(data).hexdigest() == INDEX_SHA256,
             'index identity')
    return data


def _lookup(obj):
    if not isinstance(obj, dict):
        return None
    key, size = obj.get('sha256'), obj.get('bytes')
    if type(size) is not int or not isinstance(key, str) or len(key) != 64:
        return None
    try:
        source = bytes.fromhex(key)
    except ValueError:
        return None
    if source.hex() != key:
        return None
    # Search the pinned sorted bytes without 39,429 Python objects at startup.
    data = _index()
    lo, hi = 0, COUNT
    while lo < hi:
        mid = (lo + hi) // 2
        offset = mid * RECORD.size
        found = data[offset:offset + 32]
        if source == found:
            entry = _Entry(*RECORD.unpack_from(data, offset))
            return entry if entry.size == size else None
        if source < found:
            hi = mid
        else:
            lo = mid + 1
    return None


def eligible(obj):
    """Accept only a reviewed source object with its exact original byte count."""
    return _lookup(obj) is not None


def _checked(obj):
    e = _lookup(obj)
    _require(e is not None, 'object identity')
    _require(128 < e.size <= MAX_DDS + 4096 and 128 <= e.size - e.pixels <= 128 + 4096,
             'object dimensions')
    if e.mode == 2:
        _require(e.source == e.target and e.family in _STRIDES and e.pixels > 0
                 and e.pixels % _STRIDES[e.family] == 0, 'color layout')
    else:
        _require(e.mode in (3, 4) and e.width in (8, 16, 32, 64, 128, 256, 512)
                 and e.family == 4 and e.pixels == 4 * PIXELS, 'material layout')
    return e


def decoded_sha256(obj):
    return _checked(obj).target.hex()


def _verify(raw, e, digest):
    _require(isinstance(raw, bytes) and len(raw) == e.size and hashlib.sha256(raw).digest() == digest,
             'DDS checksum')
    layout, pixels, tail = decode_dds(raw)
    _require(layout[3] == e.family and len(pixels) == e.pixels and len(tail) <= 4096, 'DDS layout')
    if e.mode != 2:
        _require(layout == (1024, 1024, 9, 4, 1), 'material dimensions')
    return pixels, tail


def _delta(x):
    planes = x.T.copy()
    planes[:, 1:] -= planes[:, :-1]
    return planes.tobytes()


def _color(px, stride):
    blocks = np.frombuffer(px, np.uint8).reshape(-1, stride)
    if stride == 4:
        return _delta(blocks)
    # BC1/2/3 share an eight-byte color block. Predict the two red and blue
    # endpoints from green. Preserve selector and alpha bits verbatim.
    rgb = blocks[:, -8:-4].copy().view('<u2')
    green = (rgb >> 5) & 63
    parts = (green, (rgb >> 11) - (green >> 1), (rgb & 31) - (green >> 1))
    planes = np.concatenate(parts, axis=1).astype(np.uint8)
    return _delta(planes) + blocks[:, -4:].tobytes() + blocks[:, :stride-8].T.tobytes()


def _undo_color(body, stride):
    data = np.frombuffer(body, np.uint8)
    if stride == 4:
        return np.add.accumulate(data.reshape(4, -1), axis=1, dtype=np.uint8).T.tobytes()
    n = len(data) // (stride + 2)
    p = np.add.accumulate(data[:6*n].reshape(6, n), axis=1, dtype=np.uint8)
    g = p[:2]
    r, b = p[2:4] + (g >> 1), p[4:] + (g >> 1)
    _require(g.max() <= 63 and r.max() <= 31 and b.max() <= 31, 'BC endpoints')
    words = (g.astype('<u2') << 5) | (r.astype('<u2') << 11) | b
    blocks = np.empty((n, stride), np.uint8)
    blocks[:, -8:-4] = words.T.copy().view(np.uint8)
    blocks[:, -4:] = data[6*n:10*n].reshape(n, 4)
    blocks[:, :stride-8] = data[10*n:].reshape(stride-8, n).T
    return blocks.tobytes()


def _material(px, e):
    pixels = np.frombuffer(px, np.uint8).reshape(-1, 4)
    top, native = pixels[:e.top], pixels[e.top:]
    indices = _INV[native[:, 0], native[:, 2]]
    mask = native[:, 3] != 255
    indices[mask] = native[mask, 3] // 17
    indices[(native.view('<u4').ravel() & 0xffffff) == 0xffffff] = 15
    _require(np.array_equal(_PALETTE[indices], native.view('<u4').ravel()), 'native palette')
    words = top.view('<u4').ravel()
    if e.mode == 3:
        _require(np.array_equal(top[:, 0].astype('<u4') * 0x01010101, words), 'gloss channels')
        values = _GLOSS[top[:, :1]]
    else:
        control = (top[:, 3] != 255) | ((words & 0xffffff) == 0xffffff)
        _require(np.array_equal(words[control], _PALETTE[top[control, 3] // 17]), 'normal controls')
        keep = control | (_PALETTE[_INV[top[:, 0], top[:, 2]]] == words)
        values = _NORMAL[top]
        values.view('<u4').ravel()[keep] = words[keep]
        _require(np.array_equal(top[:, 3], values[:, 3]), 'normal alpha')
    return _delta(values) + indices.tobytes()


def _undo_material(body, e):
    channels = 1 if e.mode == 3 else 4
    count = channels * e.top
    planes = np.frombuffer(body, np.uint8, count).reshape(channels, e.top)
    values = np.add.accumulate(planes, axis=1, dtype=np.uint8).T
    if channels == 1:
        values = values[:, 0].astype('<u4') * 0x01010101
    native = _PALETTE[np.frombuffer(body, np.uint8, offset=count)]
    return values.tobytes() + native.tobytes()


def _unpack(frame, e):
    _require(isinstance(frame, bytes) and 9 < len(frame) < e.size
             and frame[:8] == MAGIC and frame[8] == e.mode, 'header')
    # Never allocate from an untrusted size hint. A single independent frame
    # has exactly the expected expanded length, with no dictionary or suffix.
    meta = e.size - e.pixels
    length = meta + e.body_size
    payload = memoryview(frame)[9:]
    try:
        params = zstd.get_frame_parameters(payload)
        _require(params.content_size == length and params.window_size <= 128 << 20
                 and not params.dict_id, 'frame parameters')
        if not hasattr(_THREADS, 'reader'):
            _THREADS.reader = zstd.ZstdDecompressor()
        data = _THREADS.reader.decompress(payload, max_output_size=length, allow_extra_data=False)
    except zstd.ZstdError as error:
        raise ValueError('Damaged compact cache frame') from error
    _require(len(data) == length and data[:4] == b'DDS ', 'frame body')
    body = memoryview(data)[meta:]
    px = _undo_color(body, _STRIDES[e.family]) if e.mode == 2 else _undo_material(body, e)
    raw = data[:128] + px + data[128:meta]
    _verify(raw, e, e.target)
    return raw


def encode(raw, obj):
    """Encode the original DDS and verify a full decode against the reviewed pin."""
    e = _checked(obj)
    px, tail = _verify(raw, e, e.source)
    body = _color(px, _STRIDES[e.family]) if e.mode == 2 else _material(px, e)
    _require(len(body) == e.body_size, 'encoded layout')
    if not hasattr(_THREADS, 'writer'):
        _THREADS.writer = zstd.ZstdCompressor(level=6, write_content_size=True)
    try:
        frame = MAGIC + bytes([e.mode]) + _THREADS.writer.compress(raw[:128] + tail + body)
    except zstd.ZstdError as error:
        raise ValueError('Unable to encode compact cache') from error
    _unpack(frame, e)
    return frame


def decode(frame, obj):
    """Return the exact approved decoded DDS or raise ValueError."""
    return _unpack(frame, _checked(obj))
