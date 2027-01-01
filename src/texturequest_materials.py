"""Pack only added detail levels. Expand the game's original PF64 chain locally."""
import hashlib
import struct
import numpy as np
import texturequest_graphics_catalog as catalog

MIN_APP = '1.13.29'
NORMAL = 'PF64_NORMAL_DETAIL_V1'
GLOSS = 'PF64_GLOSS_DETAIL_V1'
HEADER = struct.Struct('<8s4I')
# These assets have a verified shader role and no fixed-size compositor dependency.
# Keep this opt-in. A zero-mask RAW8 header alone doesn't identify a material.
ROOT = 'cooked/characters/accessories/wearable_items_textures/exp03/mistmore_vanguard_01/mistmore_vanguard_01_'
APPROVED = {
    ('Char_exp03_global_02.vpk', ROOT+'bump.dds'):
        (NORMAL, 'da2ce19075f8b1b3421ad2607ba3c1b248623b776f7a747f381b6c3f5e791bf2', 512),
    ('Char_exp03_global_02.vpk', ROOT+'spec.dds'):
        (GLOSS, '9eae798ddddbae656dc563819129bf0e1eddac3b5186cb28beecebf52ffd3414', 256),
}


def need(ok, label):
    if not ok:
        raise ValueError('Invalid material ' + label)


def approval(owner, member):
    result = APPROVED.get((owner, member))
    need(result is not None, 'selection')
    return result


def sha(data):
    return hashlib.sha256(data).hexdigest()


def palette():
    # Packed order is B, G, R, A. The green axis points out of the surface.
    u = np.arange(15, dtype=np.float32) * np.float32(1/14) * 2 - 1
    v = np.arange(16, dtype=np.float32) * 2 * np.float32(1/15) - 1
    x, z = np.meshgrid(u*abs(u), v*abs(v), indexing='ij')
    y = np.float32(1)/np.sqrt(z*z+x*x+np.float32(1))
    table = np.full((256, 4), 255, dtype=np.uint8)
    table[:16] = np.arange(16, dtype=np.uint8)[:, None]*17
    vectors = np.stack((z*y, y, x*y), axis=-1)
    table[16:, :3] = ((vectors.reshape(-1, 3)+1)*np.float32(127.5)).astype(np.uint8)
    return table


BGRA = palette()


def upload(layout, pixels):
    return (*layout[:3], 4, 1), BGRA[np.frombuffer(pixels, np.uint8)].tobytes()


def spec(owner, member):
    profile, pin, side = approval(owner, member)
    normal = profile == NORMAL
    return dict(owner=owner, member=member, id=sha((owner.lower()+'\0'+member).encode()),
                profile=profile, category='material', wrap=[False, False],
                generated_channels=['R', 'G', 'B'] if normal else ['gloss'],
                local_game_channels=['original_mips', 'control_alpha'] if normal else ['original_mips'])


def validate(row):
    profile, pin, side = approval(row['owner'], row['member'])
    fields = spec(row['owner'], row['member'])
    need(all(row.get(k) == v for k,v in fields.items()), 'binding')
    mips = side.bit_length()-2
    need(row['source']['dds_sha256'] == pin and row['source']['layout'] == [side,side,mips,6,1]
         and row['target']['layout'] == [4*side,4*side,mips+2,4,1], 'layout')
    need(row['payload']['bytes'] == HEADER.size + side*side*20*(3 if profile == NORMAL else 1), 'length')
    need('local_alpha_policy' not in row, 'alpha policy')


def details(original, row):
    profile, pin, side = approval(row['owner'],row['member'])
    need(sha(original) == pin and struct.unpack_from('<8I',original,76) == (32,64,0,8,0,0,0,0), 'source')
    layout, raw, tail = catalog.decode_dds(original)
    need(layout == (side,side,side.bit_length()-2,6,1), 'original dimensions')
    codes = np.frombuffer(raw, np.uint8)
    normal = profile == NORMAL
    need((codes.max() >= 16) == normal, 'palette')
    header = bytearray(original[:128])
    struct.pack_into('<III',header,12,4*side,4*side,16*side)
    struct.pack_into('<I',header,28,layout[2]+2)
    struct.pack_into('<8I',header,76,32,65,0,32,0xff0000,0xff00,0xff,0xff000000)
    tag = HEADER.pack(b'TQPF6401', side, side, 2, 3 if normal else 1)
    return tag, bytes(header), codes[:side*side].reshape(side,side), upload(layout,raw)[1]+tail


def assemble(original, payload, row):
    validate(row)
    tag, header, a, base = details(original, row)
    need(payload[:HEADER.size] == tag and len(payload) == row['payload']['bytes']
         and sha(payload) == row['payload']['sha256'], 'payload')
    data = np.frombuffer(payload, np.uint8, offset=HEADER.size)
    if row['profile'] == GLOSS:
        pixels = data.repeat(4).tobytes()
    else:
        pixels = np.empty((data.size//3,4),np.uint8)
        pixels[:,:3] = data.reshape(-1,3)
        original_codes = np.concatenate([a.repeat(n,0).repeat(n,1).reshape(-1) for n in (4,2)])
        controls = original_codes < 16
        need(not np.any(pixels[controls,:3]), 'control data')
        pixels[:,3] = 255
        pixels[controls] = BGRA[original_codes[controls]]
        pixels = pixels.tobytes()
    result = header + pixels + base
    need(sha(result) == row['object_sha256'], 'reconstruction')
    return result


def publish(owner, member, original, target):
    row = spec(owner, member)
    tag, header, a, base = details(original, row)
    layout, src, _ = catalog.decode_dds(original)
    dst, pixels, tail = catalog.decode_dds(target)
    need(target.startswith(header) and target.endswith(base), 'original mip or trailer change')
    top = np.frombuffer(pixels,np.uint8,count=a.size*20*4).reshape(-1,4)
    if row['profile'] == NORMAL:
        rgb = top[:,:3].copy()
        controls = np.concatenate([(a<16).repeat(n,0).repeat(n,1).reshape(-1) for n in (4,2)])
        rgb[controls] = 0
        payload = tag + rgb.tobytes()
    else:
        need(np.all(top == top[:,:1]), 'gloss ramp')
        payload = tag + top[:,0].tobytes()
    row.update(source=dict(layout=list(layout), dds_sha256=sha(original), fingerprint=catalog.fingerprint(layout,src)),
               object_sha256=sha(target), payload=dict(entry='channels/'+sha(payload)+'.tqc',sha256=sha(payload),bytes=len(payload)),
               target=dict(layout=list(dst), fingerprint=catalog.fingerprint(dst,pixels), mip_sha256=sha(pixels),
                           mip_bytes=len(pixels), tail_bytes=len(tail), tail_sha256=sha(tail)))
    need(assemble(original, payload, row) == target, 'readback')
    return row, payload
