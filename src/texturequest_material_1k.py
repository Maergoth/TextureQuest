"""Approved 1K material pass. Only added levels cross the network.

TextureQuest derives the palette, special codes, fourth channels, native
levels, header and exporter trailer from the local, hash-matched source.
"""
import hashlib
import json
import struct

import numpy as np

import texturequest_graphics_catalog as catalog
from texturequest_materials import BGRA, need, sha, upload

MIN_APP = '1.13.30'
PROFILES = {'normal': 'PF64_NORMAL_1K_V1', 'gloss': 'PF64_GLOSS_1K_V1',
            'reflection': 'QWVU_REFLECTION_1K_V1'}
KINDS = {value: name for name, value in PROFILES.items()}
# Pin the complete reviewed selection and all same-source named aliases.
# This is deliberately separate from the two previously published PF64 repairs.
SELECTION = 'e9ae5ec4f75ba15e547b39bee9de73b0c91fae5d8302cc174d8d23d52c4fb9fc'
ALIASES = '790f9fd430bd25f52b6fcde867cc8d35103e47c58e59af6c86b4ceab8774a303'
HEADER = struct.Struct('<8sBBHI')


def list_sha(rows):
    return hashlib.sha256(json.dumps(sorted(rows), separators=(',', ':'), ensure_ascii=True).encode()).hexdigest()


def approve(rows, aliases):
    ids = [[r['owner'], r['member'], r['source']['dds_sha256'], KINDS[r['profile']],
            r['source']['layout'][0], r['object_sha256']] for r in rows]
    need(list_sha(ids) == SELECTION and list_sha(aliases) == ALIASES, 'reviewed 1K set')


def identifier(owner, member):
    return sha((owner.lower()+'\0'+member).encode())


def spec(owner, member, kind):
    generated, local = {
        'normal': (['B','G','R'], ['control_alpha','control_codes']),
        'gloss': (['gloss'], ['scalar_expansion']),
        'reflection': (['U','V','W'], ['signed_padding']),
    }[kind]
    return dict(owner=owner, member=member, id=identifier(owner, member), profile=PROFILES[kind],
                category='material', generated_channels=generated, local_game_channels=['original_mips', *local])


def geometry(kind, n):
    need(type(n) is int and n in (8,16,32,64,128,256,512), '1K dimensions')
    signed = kind == 'reflection'
    channels = 1 if kind == 'gloss' else 3
    count = (1024**2-n*n)*4//3 * channels
    head = HEADER.pack(b'TQ1KDEL1', ('normal','gloss','reflection').index(kind), channels, n, count)
    return (n,n,n.bit_length()-2,7 if signed else 6,1), (1024,1024,9,7 if signed else 4,1), head, count


def validate(row):
    kind = KINDS[row['profile']]
    src, dst, _, size = geometry(kind, row['source']['layout'][0])
    need(all(row.get(k) == v for k,v in spec(row['owner'], row['member'], kind).items()), '1K binding')
    need(row['source']['layout'] == list(src) and row['target']['layout'] == list(dst)
         and 'local_alpha_policy' not in row and row['payload']['bytes'] == HEADER.size+size, '1K profile')


def original_parts(original, row):
    kind = KINDS[row['profile']]
    layout, pixels, tail = catalog.decode_dds(original)
    n = layout[0]
    src, dst, tag, size = geometry(kind, n)
    need(layout == src and sha(original) == row['source']['dds_sha256'], '1K input')
    header = bytearray(original[:128])
    struct.pack_into('<II',header,12,1024,1024)
    struct.pack_into('<I',header,28,9)
    a = None
    if kind == 'reflection':
        data = np.frombuffer(pixels,np.int8).reshape(-1,4)
        need(original[84:88] == b'QWVU' and not data[:,3].any() and data[:n*n,2].min()>0, 'signed input')
        native = pixels
        if struct.unpack_from('<I',header,20)[0]:
            struct.pack_into('<I',header,20,4194304 if struct.unpack_from('<I',header,8)[0]&0x80000 else 4096)
    else:
        need(struct.unpack_from('<8I',original,76)==(32,64,0,8,0,0,0,0), 'PF64 input')
        codes = np.frombuffer(pixels,np.uint8)
        need((codes.max()<16)==(kind=='gloss'), 'palette role')
        a = codes[:n*n].reshape(n,n)
        struct.pack_into('<I',header,20,4096)
        struct.pack_into('<8I',header,76,32,65,0,32,0xff0000,0xff00,0xff,0xff000000)
        native = upload(layout,pixels)[1]
    return kind, n, tag, size, bytes(header), a, native+tail


def assemble(original, payload, row):
    validate(row)
    kind, n, tag, count, head, a, base = original_parts(original, row)
    need(len(payload)==HEADER.size+count and payload.startswith(tag)
         and sha(payload)==row['payload']['sha256'], '1K transport')
    # Each row stores horizontal differences for one channel at a time.
    result = bytearray(head)
    offset = HEADER.size
    side = 1024
    channels = 1 if kind=='gloss' else 3
    while side > n:
        length = channels*side*side
        block = np.frombuffer(payload,np.uint8,length,offset).reshape(channels,side,side)
        v = np.add.accumulate(block,axis=2,dtype=np.uint8).transpose(1,2,0)
        rgba = np.empty((side,side,4),np.uint8)
        if kind=='gloss':
            rgba[:] = v
        else:
            rgba[:,:,:3] = v
            if kind=='reflection':
                need(v[:,:,2].view(np.int8).min()>0, 'reflection direction')
                rgba[:,:,3] = 0
            else:
                rgba[:,:,3] = 255
                if a.min()<16:
                    codes = a.repeat(side//n,0).repeat(side//n,1)
                    mask = codes<16
                    need(not v[mask].any(), 'normal controls')
                    rgba[mask] = BGRA[codes[mask]]
        result.extend(rgba.tobytes())
        offset += length
        side //= 2
    result.extend(base)
    need(offset==len(payload) and sha(result)==row['object_sha256'], '1K output')
    return bytes(result)
