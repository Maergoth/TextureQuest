"""Bulk path for build_channel_delta. Never uploads stock levels, headers or trailer data."""
from concurrent.futures import ProcessPoolExecutor
from collections import defaultdict
import hashlib, json, os, struct, sys, zipfile, zlib
from pathlib import Path

import numpy as np
import texturequest_channel_codec as codec
import texturequest_material_1k as one
import texturequest_graphics_catalog as catalog
import texturequest_graphics_vpk as vpk
from texturequest_dds_source import REPOSITORY, need, sha
from texture_swapper import core


def staged_payload(path, item, codes):
    src = path.read_bytes()
    need(sha(src) == item['payload'], 'Local object checksum differs')
    kind = item['kind']
    side = item['source_layout'][0]
    _, _, tag, size = one.geometry(kind,side)
    need(src[:one.HEADER.size] == b'TQ1KMAP1'+tag[8:], 'Unsupported working object')
    decoder = zlib.decompressobj()
    data = decoder.decompress(src[one.HEADER.size:], size+1)
    need(len(data)==size and decoder.eof and not decoder.unconsumed_tail and not decoder.unused_data,
         'Working object has an invalid stream')
    if kind=='normal' and codes.min()<16:
        # Palette controls are reconstructed exclusively from the local game.
        public = bytearray(data)
        offset, n = 0, 1024
        while n>side:
            planes = np.frombuffer(public,np.uint8,3*n*n,offset).reshape(3,n,n)
            np.add.accumulate(planes,axis=2,dtype=np.uint8,out=planes)
            mask = (codes<16).repeat(n//side,0).repeat(n//side,1)
            planes[:,mask] = 0
            planes[:,:,1:] -= planes[:,:,:-1]
            offset += planes.size
            n //= 2
        data = bytes(public)
    return tag+data


def process(assembler, root, item, raw):
    owner,member,kind = item['owner'],item['member'],item['kind']
    layout,px,_ = catalog.decode_dds(raw)
    source = dict(layout=list(layout),dds_sha256=sha(raw),fingerprint=catalog.fingerprint(layout,px))
    need(source['dds_sha256']==item['source'] and list(layout)==item['source_layout']
         and source['fingerprint']==item['fingerprint'],'Changed source '+member)
    row = dict(one.spec(owner,member,kind),source=source,wrap=item['wrap'] or [False,False],object_sha256=item['dds'])
    path = (root/item['path']).resolve()
    need(path.is_relative_to(root) and path.name==item['payload']+'.tqm','Invalid local material path')
    codes = np.frombuffer(px,np.uint8,layout[0]**2).reshape(layout[:2]) if kind=='normal' else None
    payload = staged_payload(path,item,codes)
    h = sha(payload)
    row['payload'] = dict(entry='channels/'+h+'.tqc',sha256=h,bytes=len(payload))
    row['target'] = dict(layout=list(one.geometry(kind,layout[0])[1]))
    result = assembler.assemble(raw, payload, row)
    need(sha(result)==item['dds'],'Generated channels failed readback '+member)
    dst,pixels,tail = catalog.decode_dds(result)
    need(list(dst)==row['target']['layout'],'Target changed')
    row['target'].update(fingerprint=catalog.fingerprint(dst,pixels),mip_sha256=sha(pixels),mip_bytes=len(pixels),
                         tail_sha256=sha(tail),tail_bytes=len(tail))
    return row,payload


def write_part(args):
    jobs,number,paks,root,workspace,version,code = args
    import psutil
    if os.name=='nt':psutil.Process().nice(psutil.BELOW_NORMAL_PRIORITY_CLASS)
    identity = sha(json.dumps([version,number,code,jobs],sort_keys=True).encode())
    receipt = workspace/(identity+'.json')
    if receipt.exists():
        prior = core._json(receipt.read_bytes())
        pin = prior['chunk']
        if sha((workspace/pin['name']).read_bytes())==pin['sha256']:
            return prior
    temp = workspace/(identity+'.partial')
    assembler = codec.LocalAssembler(None,workspace,catalog)
    grouped = defaultdict(list)
    for entry in jobs:grouped[entry['owner']].append(entry)
    rows,objects = [],{}
    with zipfile.ZipFile(temp,'w',allowZip64=False) as archive:
        for owner,items in grouped.items():
            with catalog.held(paks/core._name(owner)) as (stream,ident):
                entries = {e.member:e for e in vpk.index(stream,ident[2]).entries}
                for item in items:
                    member = item['member']
                    core._member(member)
                    raw = vpk.member_data(stream, entries[member])
                    row,data = process(assembler,root,item,raw)
                    rows.append(row)
                    obj = row['payload']
                    if obj['sha256'] in objects:continue
                    objects[obj['sha256']] = obj
                    info = zipfile.ZipInfo(obj['entry'])
                    info.create_system = 3
                    info.external_attr = 0o100644 << 16
                    archive.writestr(info,data,compress_type=zipfile.ZIP_DEFLATED,compresslevel=1)
    with temp.open('rb') as f:
        digest = hashlib.file_digest(f,'sha256').hexdigest()
    name = f'channels-{number:03d}-{digest[:12]}.zip'
    need(temp.stat().st_size<2*1024**3,'Material download too large')
    for row in rows:row['payload']['chunk']=name
    chunk=dict(name=name,objects=len(objects),bytes=temp.stat().st_size,sha256=digest,
               url=f'{REPOSITORY}/releases/download/v{version}/{name}')
    os.replace(temp,workspace/name)
    item=dict(chunk=chunk,rows=rows)
    tmp = receipt.with_suffix('.part')
    tmp.write_text(json.dumps(item,separators=(',',':')),encoding='utf8')
    os.replace(tmp,receipt)
    return item


def stage(args):
    root=args.material_root.resolve()
    workspace=args.material_staging.resolve()
    workspace.mkdir(exist_ok=True,parents=True)
    changes=core._json(args.changes.read_bytes())
    aliases=core._json(args.material_aliases.read_bytes())
    need(all(x['previous_object_sha256'] is None for x in changes),'Expected first material addition')
    need(one.list_sha([[r['owner'],r['member'],r['source'],r['kind'],r['source_layout'][0],r['dds']] for r in changes])==one.SELECTION
         and one.list_sha(aliases)==one.ALIASES,'Selection differs from reviewed batch')
    code=[sha(Path(m.__file__).read_bytes()) for m in (one,codec,catalog,vpk,sys.modules[__name__])]
    tasks=[]
    group=defaultdict(list)
    for row in changes:group[row['payload']].append(row)
    batch=[];size=0
    for group_rows in group.values():
        batch.extend(group_rows)
        size+=(root/group_rows[0]['path']).stat().st_size
        if size>240*1024**2 or len(batch)>=384:
            tasks.append(batch);batch=[];size=0
    if batch:tasks.append(batch)
    jobs=[(rows,n,args.paks,root,workspace,args.version,code) for n,rows in enumerate(tasks,67)]
    need(len(jobs)<900 and 1<=args.workers<=8,'Batch bounds')
    chunks=[];recipes=[]
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        for n,result in enumerate(pool.map(write_part,jobs),1):
            chunks.append(result['chunk'])
            recipes.extend(result['rows'])
            print(f"Verified part {n}/{len(jobs)}, {len(recipes)} material recipes",flush=True)
    one.approve(recipes, aliases)
    need(len({r['payload']['sha256'] for r in recipes})==sum(c['objects'] for c in chunks),
         'Identical generated payloads must be in the same part')
    return chunks,recipes,aliases
