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
MARR_MIN_APP = '1.13.32'
MARR = {value.replace('_1K_', '_MARR_2K_'): kind for value, kind in KINDS.items()}
ALL_KINDS = {**KINDS, **MARR}
MARR_PREFIX = 'cooked/characters/accessories/clothingtextures/guardian/uncommon/arcane/guardian_uncommon_arcane_'
# Only these three reviewed replacements may supersede a grouped 1K recipe.
# Pin both ends, including the original game input and the assembled DDS.
MARR_PINS = {
    MARR_PREFIX+'bump.dds': ('normal', 'fa851491aefa228241524ba6d409c8ffacd60969644ec9b0a18453ace43741a2',
                             '060b82d68168fe8894c595aeb3f946e769546b326888e2ac2813530538554108'),
    MARR_PREFIX+'spec.dds': ('gloss', 'c4782a27f8142f3ca4319a117f34d56bb5c08f02081abfb8ec7607a45155f910',
                             '99ef6eebae1c975e05aeca39dfeb446e9ffe893577afa32fbc0d7a1c92dd192b'),
    MARR_PREFIX+'bump_env.dds': ('reflection', '852d28618d5b7dd16c387565af7529ac756e543f70360684fb0a6d3c2a85df98',
                                 '24a758ee1ebc7856e9b0f0d17b41699d68a2102d9e41b89e0cb230b28b7ffaf0'),
}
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


def geometry(kind, n, side=1024):
    need(type(n) is int and n in (8,16,32,64,128,256,512), '1K dimensions')
    need(side == 1024 or (side == 2048 and n == 512), 'material dimensions')
    signed = kind == 'reflection'
    channels = 1 if kind == 'gloss' else 3
    count = (side**2-n*n)*4//3 * channels
    magic = b'TQ1KDEL1' if side == 1024 else b'TQMARR01'
    head = HEADER.pack(magic, ('normal','gloss','reflection').index(kind), channels, n, count)
    return (n,n,n.bit_length()-2,7 if signed else 6,1), (side,side,side.bit_length()-2,7 if signed else 4,1), head, count


def validate(row):
    kind = ALL_KINDS[row['profile']]
    fields = spec(row['owner'], row['member'], kind)
    custom = row['profile'] in MARR
    if custom:
        need(row['owner']=='Char_B2.vpk' and MARR_PINS.get(row['member']) ==
             (kind, row['source']['dds_sha256'], row['object_sha256']), 'Marr selection')
        fields['profile'] = row['profile']
    src, dst, _, size = geometry(kind, row['source']['layout'][0], 2048 if custom else 1024)
    need(all(row.get(k) == v for k,v in fields.items()), 'material binding')
    need(row['source']['layout'] == list(src) and row['target']['layout'] == list(dst)
         and 'local_alpha_policy' not in row and row['payload']['bytes'] == HEADER.size+size, '1K profile')


def original_parts(original, row):
    kind = ALL_KINDS[row['profile']]
    side = 2048 if row['profile'] in MARR else 1024
    layout, pixels, tail = catalog.decode_dds(original)
    n = layout[0]
    src, dst, tag, size = geometry(kind, n, side)
    need(layout == src and sha(original) == row['source']['dds_sha256'], '1K input')
    header = bytearray(original[:128])
    struct.pack_into('<II',header,12,side,side)
    struct.pack_into('<I',header,28,dst[2])
    a = None
    if kind == 'reflection':
        data = np.frombuffer(pixels,np.int8).reshape(-1,4)
        need(original[84:88] == b'QWVU' and not data[:,3].any() and data[:n*n,2].min()>0, 'signed input')
        native = pixels
        if struct.unpack_from('<I',header,20)[0]:
            struct.pack_into('<I',header,20,side*side*4 if struct.unpack_from('<I',header,8)[0]&0x80000 else side*4)
    else:
        need(struct.unpack_from('<8I',original,76)==(32,64,0,8,0,0,0,0), 'PF64 input')
        codes = np.frombuffer(pixels,np.uint8)
        need((codes.max()<16)==(kind=='gloss'), 'palette role')
        a = codes[:n*n].reshape(n,n)
        struct.pack_into('<I',header,20,side*4)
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
    side = row['target']['layout'][0]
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


def publish_marr(previous, original, target):
    """Encode the two generated levels, retaining native pixels and controls locally."""
    validate(previous)
    kind = KINDS[previous['profile']]
    profile = next(key for key, value in MARR.items() if value == kind)
    row = dict(previous, profile=profile, object_sha256=sha(target))
    _, n, tag, size, header, a, base = original_parts(original, row)
    layout, pixels, tail = catalog.decode_dds(target)
    need(target.startswith(header) and target.endswith(base), 'Marr native levels or trailer')
    payload = bytearray(tag)
    offset = 0
    for side in (2048, 1024):
        level = np.frombuffer(pixels, np.uint8, side*side*4, offset).reshape(side,side,4)
        data = level[:, :, :1 if kind=='gloss' else 3].copy()
        if kind=='normal':
            data[(a < 16).repeat(side//n,0).repeat(side//n,1)] = 0
        data[:,1:] = data[:,1:] - data[:,:-1]
        payload.extend(data.transpose(2,0,1).tobytes())
        offset += side*side*4
    need(len(payload) == HEADER.size + size, 'Marr detail length')
    digest = sha(payload)
    row.update(payload=dict(entry='channels/'+digest+'.tqc', sha256=digest, bytes=len(payload)),
               target=dict(layout=list(layout), fingerprint=catalog.fingerprint(layout,pixels),
                           mip_sha256=sha(pixels), mip_bytes=len(pixels), tail_bytes=len(tail), tail_sha256=sha(tail)))
    need(assemble(original, payload, row) == target, 'Marr readback')
    return row, bytes(payload)
