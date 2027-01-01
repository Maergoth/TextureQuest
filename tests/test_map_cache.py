"""Lossless local map storage, failure recovery and compatibility with plain DDS."""
import hashlib
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import zlib

import numpy as np

from test_material_1k import sample
import texturequest_map_cache as cache
from texturequest_channels import ChannelStore
from texturequest_release import Paused


class LocalMaterialCache(unittest.TestCase):
    def setUp(self):
        target = Path(__file__).resolve().parents[1] / 'build'
        target.mkdir(exist_ok=True)
        temp = tempfile.TemporaryDirectory(dir=target)
        self.addCleanup(temp.cleanup)
        self.store = ChannelStore(Path(temp.name))
        self.folder = self.store.objects/'dds'
        self.folder.mkdir(parents=True)

    def test_block_width_boundaries_and_byte_wrap(self):
        smoke = np.zeros((cache.MIP_BYTES//16,16),np.uint8)
        smoke[1,:4] = [254,255,0,1]
        smoke[2,:4] = [248,255,0,7]
        smoke[3,:4] = [224,255,0,31]
        smoke[4,:4] = [128,255,0,127]
        rng = np.random.default_rng(1612)
        for i,limit in enumerate((2,8,32,128)):
            smoke[5+i*500:505+i*500]=rng.integers(-limit,limit,(500,16),dtype=np.int16).astype(np.uint8)
        packed = cache.pack_blocks(smoke)
        self.assertEqual(packed[:5],bytes(range(5)))
        np.testing.assert_array_equal(cache.unpack_blocks(packed),smoke)
        for bad in (packed[:-1],packed+b'!',b'\xff'+packed[1:]):
            with self.assertRaises(ValueError):
                cache.unpack_blocks(bad)

    def test_round_trip_preserves_all_channels_and_tail(self):
        for kind in ('gloss','normal','reflection'):
            with self.subTest(kind=kind):
                row,_,_,raw = sample(kind)
                digest = row['object_sha256']
                packed = cache.encode(raw,kind=='gloss')
                self.assertLess(len(packed),len(raw))
                self.assertEqual(cache.decode(packed,len(raw),digest),raw)
                for bad in (b'',packed[:-1],packed+b'!',packed[:8]+b'bad!'+packed[12:]):
                    with self.assertRaises(ValueError):
                        cache.decode(bad,len(raw),digest)
                with self.assertRaises(ValueError):
                    cache.decode(packed,len(raw),'f'*64)
                with self.assertRaises(ValueError):
                    cache.decode(packed,len(raw)+4097,digest)

    def test_scalar_channels_and_bounded_inflate(self):
        _,_,_,raw = sample('gloss')
        corrupt = bytearray(raw)
        corrupt[128] ^= 1
        with self.assertRaises(ValueError):
            cache.encode(bytes(corrupt),True)
        packed = cache.MAGIC[1]+raw[:128]+b'export'+zlib.compress(bytes(cache.PIXELS+1))
        with self.assertRaises(ValueError):
            cache.decode(packed,len(raw),hashlib.sha256(raw).hexdigest())

    def test_upgrade_is_restartable_and_does_not_change_unrelated_files(self):
        row,_,_,raw = sample('normal')
        key = row['object_sha256']
        plain = self.folder/(key+'.dds')
        compressed = plain.with_suffix('.tqz')
        untouched = self.folder/'unrelated.dds'
        untouched.write_bytes(b'unrelated')
        obj = dict(sha256=key,bytes=len(raw))
        plain.write_bytes(raw)
        def check(compact=True,pins=None):
            return self.store._existing_material(plain,obj,False,pins or {},compact,None)
        self.assertIsNone(check(False))
        self.assertFalse(compressed.exists())
        with patch('texturequest_channels._write_new',side_effect=OSError('disk full')):
            with self.assertRaises(OSError):
                check()
        self.assertEqual(plain.read_bytes(),raw)
        # Simulate an interruption after writing the packed copy.
        compressed.write_bytes(cache.encode(raw,False))
        with patch('texturequest_channels.check_pause',side_effect=Paused()):
            with self.assertRaises(Paused):
                check()
        self.assertEqual(plain.read_bytes(),raw)
        pin=check()
        self.assertFalse(plain.exists())
        self.assertEqual(untouched.read_bytes(),b'unrelated')
        with patch.object(cache,'decode',side_effect=AssertionError('repeat decode')):
            self.assertEqual(check(pins={key:pin}),pin)
        damaged=bytearray(compressed.read_bytes())
        damaged[12]^=1
        compressed.write_bytes(damaged)
        with self.assertRaises(ValueError):
            check(pins={key:pin})
        plain.write_bytes(raw)
        with self.assertRaises(ValueError):
            check()
        self.assertEqual(plain.read_bytes(),raw)

    def test_unverified_raw_copy_is_preserved(self):
        row,_,_,raw = sample('gloss')
        key=row['object_sha256']
        plain=self.folder/(key+'.dds')
        invalid=raw[:-1]+b'?'
        plain.write_bytes(invalid)
        with self.assertRaises(ValueError):
            self.store._existing_material(plain,dict(sha256=key,bytes=len(raw)),True,{},True,None)
        self.assertEqual(plain.read_bytes(),invalid)
        self.assertFalse(plain.with_suffix('.tqz').exists())
