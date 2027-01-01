"""Synthetic PF64 additions, with no game data or graphics device."""
import hashlib
from pathlib import Path
import struct
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
import texturequest_materials as materials
import texturequest_graphics_catalog as catalog

class MaterialTest(unittest.TestCase):
    def test_palette(self):
        self.assertEqual(materials.BGRA[:16].tobytes(), b''.join(bytes([17*i])*4 for i in range(16)))
        self.assertEqual(hashlib.sha256(materials.BGRA[:,2::-1].tobytes()).hexdigest(),
                         '31f3f0ff15177c7cd5e08aedcdd8b1a73268e3ec8c9f14b8576d6cc95fce718e')
        self.assertTrue((materials.BGRA[16:,3]==255).all())

    def test_unknown_member(self):
        with self.assertRaises(ValueError):
            materials.approval('Unrelated.vpk', materials.ROOT+'bump.dds')

    def test_local_reconstruction(self):
        for role in [materials.GLOSS,materials.NORMAL]:
            with self.subTest(role=role):
                side=16
                layout=(side,side,3,6,1)
                length=sum(level[4] for level in catalog.mip_levels(layout))
                header=bytearray(128)
                struct.pack_into('<4s6I',header,0,b'DDS ',124,0x2100f,side,side,0,0)
                struct.pack_into('<I',header,28,3)
                struct.pack_into('<8I',header,76,32,64,0,8,0,0,0,0)
                struct.pack_into('<I',header,108,0x401008)
                raw=bytes(header)+bytes([3])+bytes([8 if role==materials.GLOSS else 170])*(length-1)+b'trailer'
                key=('Item.vpk','cooked/fake.dds')
                with patch.dict(materials.APPROVED,{key:(role,materials.sha(raw),side)}):
                    meta=materials.spec(*key)
                    _,prefix,a,base=materials.details(raw,meta)
                    count=20*side**2
                    detail=bytearray((b'\x81'*4 if role==materials.GLOSS else bytes([128,255,128,255]))*count)
                    if role==materials.NORMAL:
                        for size,start in [(4,0),(2,16*side*side)]:
                            for y in range(size):
                                p=4*(start+y*side*size)
                                detail[p:p+4*size]=bytes([51])*(4*size)
                    target=prefix+detail+base
                    row,data=materials.publish(*key,raw,target)
                    self.assertEqual(len(data),24+count*(1 if role==materials.GLOSS else 3))
                    self.assertEqual(materials.assemble(raw,data,row),target)
                    self.assertTrue(target.endswith(b'trailer'))
                    if role==materials.NORMAL:
                        self.assertEqual(data[24:27],bytes(3))
                    with self.assertRaises(ValueError):
                        materials.assemble(raw,data[:-1],row)
                    with self.assertRaises(ValueError):
                        materials.assemble(raw[:-1],data,row)
                    with self.assertRaises(ValueError):
                        materials.publish(*key,raw,target[:-1]+b'!')
                    with self.assertRaises(ValueError):
                        materials.assemble(raw,data,dict(row,member='cooked/unapproved.dds'))
                    with self.assertRaises(ValueError):
                        materials.validate(dict(row,profile='RGB'))
                    with self.assertRaises(ValueError):
                        materials.publish(*key,raw,prefix+bytes([200])+detail[1:]+base)
