"""Compact codec integrity, channel protection and native cache compatibility."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import os
from pathlib import Path
import struct
import sys
import unittest
from unittest.mock import patch

import numpy as np
import zstandard as zstd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
import texturequest_compact as codec
import texturequest_map_cache as legacy
from texturequest_materials import BGRA


def dds(family, side, levels, pixels):
    header = bytearray(128)
    struct.pack_into('<4s7I', header, 0, b'DDS ', 124, 0x2100f, side, side, 0, 0, levels)
    if family == 4:
        struct.pack_into('<8I', header, 76, 32, 65, 0, 32, 0xff0000, 0xff00, 0xff, 0xff000000)
    else:
        fmt = {1: b'DXT1', 2: b'DXT3', 3: b'DXT5'}[family]
        struct.pack_into('<2I4s', header, 76, 32, 4, fmt)
    return bytes(header) + pixels + b'export'


def pin(raw, target, mode, family, width):
    return codec._Entry(hashlib.sha256(raw).digest(), hashlib.sha256(target).digest(), mode,
                        width, len(raw)-128-len(b'export'), family, len(raw))


def obj(e):
    return dict(sha256=e.source.hex(), bytes=e.size)


def color(family):
    # Repeated random blocks exercise wrapped endpoint predictors, selectors and alpha.
    pixels = {1: 2048, 2: 4096, 3: 4096, 4: 16384}[family]
    raw = dds(family, 64, 1, np.random.default_rng(13).bytes(1024) * (pixels // 1024))
    return raw, pin(raw, raw, 2, family, 32)


class CompactCodec(unittest.TestCase):
    def test_complete_sorted_index_and_source_identity(self):
        data = codec._index()
        self.assertEqual(hashlib.sha256(data).hexdigest(), codec.INDEX_SHA256)
        rows = [codec._Entry(*r) for r in codec.RECORD.iter_unpack(data)]
        self.assertEqual(len(rows), len({r.source for r in rows}))
        self.assertEqual(rows, sorted(rows))
        self.assertEqual(Counter(r.mode for r in rows), {2: 23874, 3: 9578, 4: 5977})
        for row in rows:
            self.assertEqual(codec.decoded_sha256(obj(row)), row.target.hex())
        known = obj(rows[0])
        self.assertTrue(codec.eligible(dict(known, entry='optional')))
        for invalid in (None, {}, dict(known, bytes=True), dict(known, bytes=known['bytes']+1),
                        dict(known, sha256='0'*64), dict(known, sha256='x'*64)):
            self.assertFalse(codec.eligible(invalid))
            with self.assertRaises(ValueError):
                codec.decode(b'', invalid)

    def test_missing_or_changed_index_fails_closed(self):
        read_index = codec._index.__wrapped__
        with patch.object(codec, '_INDEX', Path(__file__)):
            with self.assertRaisesRegex(ValueError, 'index identity'):
                read_index()
        with patch.object(codec, '_INDEX', Path(__file__).with_suffix('.missing')):
            with self.assertRaisesRegex(ValueError, 'index unavailable'):
                read_index()

    def test_color_exact_all_families(self):
        for family in range(1, 5):
            raw, entry = color(family)
            with self.subTest(family=family), patch.object(codec, '_lookup', return_value=entry):
                frame = codec.encode(raw, obj(entry))
                self.assertEqual(frame[:9], b'TQCP0001\x02')
                self.assertLess(len(frame), len(raw))
                self.assertEqual(codec.decode(frame, obj(entry)), raw)

    def test_precision_preserves_nibbles_control_alpha_and_neutral_values(self):
        original = np.arange(256)
        gloss = codec._GLOSS.astype(int)
        normals = codec._NORMAL.astype(int)
        np.testing.assert_array_equal((gloss+8)//17, (original+8)//17)
        np.testing.assert_array_equal(gloss[::17], original[::17])
        self.assertEqual(list(normals[127:129]), [127, 128])
        for table in (gloss, normals):
            self.assertLessEqual(abs(table-original).max(), 2)

    def test_native_palette_and_top_level_controls(self):
        top = 1024*1024
        native = BGRA.tobytes() * ((legacy.PIXELS-top)//256) + BGRA[:(legacy.PIXELS-top)%256].tobytes()
        for mode in (3, 4):
            if mode == 3:
                src = bytes([9]*4 + [11]*4 + [15]*4 + [17]*4)
                dst = bytes([9]*4 + [9]*4 + [13]*4 + [17]*4)
            else:
                src = bytes([102, 254, 127, 255]) + BGRA.tobytes()
                dst = bytes([100, 255, 127, 255]) + BGRA.tobytes()
            def make(pattern):
                detail = (pattern * (top*4//len(pattern)+1))[:top*4]
                return dds(4, 1024, 9, detail + native)
            raw, expected = make(src), make(dst)
            e = pin(raw, expected, mode, 4, 512)
            with self.subTest(mode=mode), patch.object(codec, '_lookup', return_value=e):
                frame = codec.encode(raw, obj(e))
                self.assertEqual(frame[8], mode)
                self.assertEqual(codec.decode(frame, obj(e)), expected)
            wrong = e._replace(target=e.source)
            with patch.object(codec, '_lookup', return_value=wrong), self.assertRaises(ValueError):
                codec.encode(raw, obj(wrong))

    def test_invalid_frame_and_damaged_data(self):
        raw, entry = color(1)
        with patch.object(codec, '_lookup', return_value=entry):
            frame = codec.encode(raw, obj(entry))
            data = zstd.ZstdDecompressor().decompress(frame[9:])
            def packed(body, **kw):
                return frame[:9] + zstd.ZstdCompressor(**kw).compress(body)
            bad = [b'', b'x'+frame[1:], frame[:8]+b'\x03'+frame[9:], frame[:-1], frame+b'x',
                   frame+frame[9:], frame+zstd.ZstdCompressor().compress(b''),
                   frame.ljust(len(raw), b'x'), packed(data, write_content_size=False),
                   packed(data[:-1]), packed(data+b'x'), packed(b'\0'+data[1:]),
                   packed(data[:128]+b'X'+data[129:]), packed(data[:134]+b'\xff'+data[135:])]
            for i, item in enumerate(bad):
                with self.subTest(case=i), self.assertRaises(ValueError):
                    codec.decode(item, obj(entry))
            with self.assertRaises(ValueError):
                codec.encode(b'!'+raw[1:], obj(entry))
            self.assertEqual(codec.decode(frame, obj(entry)), raw)

    def test_wrong_layout_rejected(self):
        raw, entry = color(1)
        for changed in (entry._replace(family=2), entry._replace(pixels=7),
                        entry._replace(mode=1), entry._replace(mode=4, family=4, width=1)):
            with patch.object(codec, '_lookup', return_value=changed), self.assertRaises(ValueError):
                codec.encode(raw, obj(changed))

    @unittest.skipUnless(os.getenv('TQ_TRIAL') and os.getenv('TQ_ORIGINAL_DDS'),
                         'requires the local trial catalog and original cache')
    def test_against_reviewed_files(self):
        # External fixture files are read only. Never include real game assets in the test suite.
        trial = Path(os.environ['TQ_TRIAL'])
        original = Path(os.environ['TQ_ORIGINAL_DDS'])
        with (trial/'catalog.jsonl').open('rb') as stream:
            samples = {}
            for line in stream:
                row = json.loads(line)
                mode, layout = row['mode'], row['layout']
                obj = dict(sha256=row['src'], bytes=row['bytes'])
                self.assertEqual(codec.eligible(obj), mode != 0)
                if mode:
                    self.assertEqual(codec.decoded_sha256(obj), row['dst'])
                    samples.setdefault((mode, layout[7], layout[0] if mode > 2 else 1), row)

        def check(row):
            obj = dict(sha256=row['src'], bytes=row['bytes'])
            color = row['mode'] == 2
            raw = (original/(row['src'] + ('.dds' if color else '.tqz'))).read_bytes()
            if not color:
                raw = legacy.decode(raw, row['bytes'], row['src'])
            actual = codec.encode(raw, obj)
            self.assertEqual(actual, (trial/'objects/dds'/(row['dst']+'.dds')).read_bytes())
            decoded = codec.decode(actual, obj)
            self.assertEqual(hashlib.sha256(decoded).hexdigest(), row['dst'])
            if color:
                self.assertEqual(raw, decoded)
            with self.assertRaises(ValueError):
                codec.decode(actual[:-1], obj)
            return row['mode']

        with ThreadPoolExecutor(max_workers=6) as pool:
            self.assertEqual(set(pool.map(check, samples.values())), {2, 3, 4})


if __name__ == '__main__':
    unittest.main()
