"""Synthetic material reconstruction and grouped-release bounds."""
from pathlib import Path
import copy
import struct
import sys
import unittest
from unittest.mock import patch

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'src'))
import texturequest_channels as channels
import texturequest_graphics_catalog as catalog
import texturequest_material_1k as one
from texturequest_materials import BGRA, sha


def sample(kind):
    n = 512
    layout, target, header, size = one.geometry(kind, n)
    count = sum(x[4] for x in catalog.mip_levels(layout))
    h = bytearray(128)
    struct.pack_into('<4s7I',h,0,b'DDS ',124,0x2100f,n,n,0,0,8)
    struct.pack_into('<I',h,108,0x401008)
    if kind=='reflection':
        struct.pack_into('<2I4s',h,76,32,4,b'QWVU')
        native = original = bytes([0,246,120,0])*(count//4)
    else:
        struct.pack_into('<8I',h,76,32,64,0,8,0,0,0,0)
        original = bytes([3])+bytes([11 if kind=='gloss' else 44])*(count-1)
        native = BGRA[np.frombuffer(original,np.uint8)].tobytes()
    raw = bytes(h)+original+b'export'
    row = dict(one.spec('Synthetic.vpk','material.dds',kind),
               source={'layout':list(layout),'dds_sha256':sha(raw)},target={'layout':list(target)})
    if kind!='reflection':
        struct.pack_into('<I',h,20,4096)
        struct.pack_into('<8I',h,76,32,65,0,32,0xff0000,0xff00,0xff,0xff000000)
    struct.pack_into('<II',h,12,1024,1024)
    struct.pack_into('<I',h,28,9)
    color = {'normal':[4,230,60,255],'gloss':[41]*4,'reflection':[239,7,108,0]}[kind]
    upper = np.full((1024,1024,4), color, np.uint8)
    planes = upper[:,:,:1 if kind=='gloss' else 3].transpose(2,0,1).copy()
    if kind=='normal':
        upper[:2,:2]=BGRA[3]
        planes[:,:2,:2]=0
    planes[:,:,1:]-=planes[:,:,:-1]
    payload = header+planes.tobytes()
    expected = bytes(h)+upper.tobytes()+native+b'export'
    row.update(object_sha256=sha(expected),payload={'sha256':sha(payload),'bytes':len(payload)})
    assert size==len(payload)-len(header)
    return row,raw,payload,expected


class RegularMaterials(unittest.TestCase):
    def test_marr_replaces_only_reviewed_inputs_and_preserves_every_original_level(self):
        for member, (kind, _, _) in one.MARR_PINS.items():
            with self.subTest(kind=kind):
                prior, original, _, regular = sample(kind)
                prior.update(one.spec('Char_B2.vpk', member, kind))
                header = bytearray(regular[:128])
                struct.pack_into('<II',header,12,2048,2048)
                struct.pack_into('<I',header,28,10)
                if kind != 'reflection':
                    struct.pack_into('<I',header,20,8192)
                level = np.frombuffer(regular,np.uint8,1024**2*4,128).reshape(1024,1024,4)
                expected = bytes(header) + level.repeat(2,0).repeat(2,1).tobytes() + regular[128:]
                with self.assertRaisesRegex(ValueError, 'Marr selection'):
                    one.publish_marr(prior,original,expected)
                with patch.dict(one.MARR_PINS,{member:(kind,sha(original),sha(expected))}):
                    row, payload = one.publish_marr(prior,original,expected)
                    self.assertEqual(one.assemble(original,payload,row), expected)
                    self.assertNotIn(row['profile'],one.KINDS)
                    self.assertEqual(row['target']['layout'][:3],[2048,2048,10])
                    for change in (dict(owner='Other.vpk'),dict(member='other.dds'),
                                   dict(object_sha256='0'*64),dict(profile=prior['profile'])):
                        with self.assertRaises(ValueError):
                            one.validate(dict(row,**change))
                    with self.assertRaises(ValueError):
                        one.assemble(original,payload[:-1],row)
                    with self.assertRaisesRegex(ValueError,'native levels'):
                        one.publish_marr(prior,original,expected[:-1]+b'x')

    def test_three_profiles_and_native_tails(self):
        for kind in one.PROFILES:
            with self.subTest(kind=kind):
                row,src,payload,result=sample(kind)
                self.assertEqual(one.assemble(src,payload,row),result)
                with self.assertRaises(ValueError):
                    one.assemble(src[:-1],payload,row)
                with self.assertRaises(ValueError):
                    one.assemble(src,payload[:-1],row)
                with self.assertRaises(ValueError):
                    one.assemble(src,payload,dict(row,object_sha256='0'*64))

    def test_normal_controls_and_reflection_direction_cannot_be_overridden(self):
        for kind,offset in [('normal',0),('reflection',2*1024*1024)]:
            row,src,payload,_=sample(kind)
            data=bytearray(payload)
            data[one.HEADER.size+offset]=200
            row['payload']['sha256']=sha(data)
            with self.assertRaisesRegex(ValueError,'controls|direction'):
                one.assemble(src,data,row)

    def test_selection_is_exact_and_order_independent(self):
        row,_,_,_=sample('gloss')
        rows=[[row['owner'],row['member'],row['source']['dds_sha256'],'gloss',512,row['object_sha256']]]
        with patch.object(one,'SELECTION',one.list_sha(rows)),patch.object(one,'ALIASES',one.list_sha([])):
            one.approve([row],[])
            for invalid in [[],[row,row],[dict(row,owner='Other.vpk')]]:
                with self.assertRaises(ValueError):
                    one.approve(invalid,[])
            with self.assertRaises(ValueError):
                one.approve([row],[['foreign']])
        for n in (0,4,13,1024,True):
            with self.assertRaises(ValueError):
                one.geometry('normal',n)

    def test_only_grouped_materials_can_share_a_new_download(self):
        name='channels-067-aaaaaaaaaaaa.zip'
        chunk=dict(bytes=123,objects=3,sha256='a'*64,name=name,
                   url=channels.REPOSITORY+'/releases/download/v1.3.5/'+name)
        source=dict(base=dict(texture_version='1.2.0',chunks=[]),texture_version='1.3.5',
                    minimum_app_version=one.MIN_APP,full_download_bytes=123,
                    inherited_chunks=[],chunks=[],material_chunks=[chunk],material_download_bytes=123)
        channels.delta.validate_descriptor(source)
        for change in [dict(minimum_app_version='1.13.29'),dict(material_download_bytes=100),
                       dict(chunks=[chunk]),dict(material_chunks=[dict(chunk,objects=513)]),
                       dict(material_chunks=[dict(chunk,url=chunk['url'].replace('1.3.5','1.3.6'))])]:
            with self.assertRaises(ValueError):
                channels.delta.validate_descriptor(dict(source,**change))
