"""Build a sparse texture release offline. Only generated channels leave the workspace."""
import argparse
import copy
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile
import uuid
import zipfile

SRC = Path(__file__).resolve().parents[1] / 'src'
sys.path.insert(0, str(SRC))
from texture_swapper import core
import texturequest_channel_codec as codec
import texturequest_channels as channels
import texturequest_materials as materials
import texturequest_material_1k as one
import texturequest_graphics_catalog as catalog
import texturequest_graphics_vpk as vpk
from texturequest_latest import version_number

FORMAT = 'texturequest-generated-channels-overlay-v1'
DELTA = 'texturequest-generated-channels-delta-index-v1'
MIN_APP = '1.13.27'


def need(ok, message):
    if not ok:
        raise ValueError(message)


def pin(path):
    with path.open('rb') as stream:
        return dict(name=path.name, bytes=path.stat().st_size, sha256=hashlib.file_digest(stream, 'sha256').hexdigest())


def pinned_json(path, digest, size=None):
    raw = path.read_bytes()
    need(codec.sha(raw) == digest and (size is None or size == len(raw)), f'Checksum or byte count differs: {path}')
    return core._json(raw)


def save(path, obj):
    path.write_bytes(json.dumps(obj, sort_keys=True, separators=(',', ':'), ensure_ascii=False).encode() + b'\n')


def stock_bytes(recipe, paks):
    path = paks / core._name(recipe['owner'])
    with catalog.held(path) as (stream, identity):
        entry = next((e for e in vpk.index(stream, identity[2]).entries if e.member == recipe['member']), None)
        need(entry is not None, 'Missing original: ' + recipe['member'])
        original = vpk.member_data(stream, entry)
    need(codec.sha(original) == recipe['source']['dds_sha256'], 'Original DDS differs: ' + recipe['member'])
    return original


def make_target(base, target, original, assembler):
    layout, pixels, tail = catalog.decode_dds(target)
    need(list(layout) == base['target']['layout'], 'Dimensions, format, mip count or representation differs')
    need(codec.sha(tail) == base['target']['tail_sha256'], 'Exporter tail differs')
    payload = codec.extract(layout, pixels)
    digest = codec.sha(payload)
    row = dict(base, object_sha256=codec.sha(target), payload=dict(sha256=digest, bytes=len(payload),
               entry='channels/'+digest+'.tqc'), target=dict(layout=list(layout), fingerprint=catalog.fingerprint(layout,pixels),
               mip_bytes=len(pixels), mip_sha256=codec.sha(pixels), tail_bytes=len(tail), tail_sha256=codec.sha(tail)))
    need(assembler.assemble(original, payload, row) == target, 'Target cannot be reproduced from local game channels')
    return row, payload


def package_file(folder, number, name, data, prefix):
    temporary = folder / 'channel.partial'
    with zipfile.ZipFile(temporary, 'x') as archive:
        info = zipfile.ZipInfo(name)
        info.create_system = 3
        info.external_attr = 0o100644 << 16
        archive.writestr(info, data, compress_type=zipfile.ZIP_DEFLATED, compresslevel=1)
    identity = pin(temporary)
    name = f"channels-{(number-1)%999+1:03d}-{identity['sha256'][:12]}.zip"
    temporary.rename(folder / name)
    return dict(identity, name=name, objects=1, url=prefix+name)


def write_release(args, folder, scratch):
    source = pinned_json(args.source, args.source_sha256)
    channels.validate_source(source)
    need(version_number(args.version) > version_number(source['texture_version']), 'Version must increase')
    need(version_number(args.minimum_app) >= max(version_number(MIN_APP),version_number(source['minimum_app_version'])),
         'Minimum application version cannot decrease')
    base = source.get('base', source)
    need(base.get('format') is None, 'Expected a complete, immutable base release')
    index = pinned_json(args.base_index, base['index']['sha256'], base['index']['bytes'])
    choices = core._json((SRC / 'shared-texture-choices.json').read_bytes())
    channels.validate_index(index, base, choices)
    current = {}
    inherited = {}
    bulk_parts = source.get('material_chunks', [])
    bulk_rows, bulk_aliases = [], []
    if source.get('format') == FORMAT:
        need(args.previous_delta is not None, 'The previous sparse release requires its delta index')
        delta = pinned_json(args.previous_delta, source['index']['sha256'], source['index']['bytes'])
        verify_delta(source, index, delta, choices)
        current = {e['recipe']['id']:e for e in delta['overrides']}
        inherited = {p['name']:p for p in [*source['inherited_chunks'],*source['chunks']]}
        bulk_rows = delta.get('materials', [])
        bulk_aliases = delta.get('material_aliases', [])
    else:
        need(args.previous_delta is None and 'base' not in source, 'Unexpected predecessor format or delta index')

    recipes = {r['id']:r for r in index['recipes']}
    by_name = {(r['owner'],r['member']):r for r in recipes.values()}
    extra = {(r['recipe']['owner'],r['recipe']['member']):r['recipe']
             for r in current.values() if r['recipe']['id'] not in recipes}
    grouped = getattr(args, 'material_root', None) is not None
    if grouped:
        need(not bulk_parts and source['texture_version']=='1.3.4' and
             version_number(args.minimum_app) >= version_number(one.MIN_APP),
             'Expected first approved material pass over 1.3.4')
        need(args.material_staging and args.material_aliases, 'Missing staging directory or material aliases')
        from regular_materials import stage
        bulk_parts, bulk_rows, bulk_aliases = stage(args)
        for part in bulk_parts:
            name = part['name']
            need(len(core._member(name)) == 1 and name.endswith('.zip'), 'Invalid part name')
            os.link(args.material_staging / name, folder / name)
        edits = []
    else:
        edits = core._json(args.changes.read_bytes())
        need(isinstance(edits,list) and edits, 'Provide at least one texture change')
    grouped_ids = {r['id'] for r in bulk_rows}
    by_name.update({(r['owner'],r['member']):r for r in bulk_rows if r['member'] in one.MARR_PINS})
    old_overrides = copy.deepcopy(current)
    carried_payloads = {o['sha256']:o for o in index['objects']}
    carried_payloads.update({e['recipe']['payload']['sha256']:e['recipe']['payload'] for e in current.values()})
    # A correction can be reintroduced after a revert. Its old immutable ZIP
    # can still serve new clients if its release and base are verified.
    for source_path, source_hash, delta_path in args.reuse_release:
        historical = pinned_json(Path(source_path), source_hash)
        need(historical.get('format') == FORMAT and historical['base'] == base and
             version_number(historical['texture_version']) < version_number(source['texture_version']),
             'Historical patch has a different base or is not older than the predecessor')
        delta = pinned_json(Path(delta_path), historical['index']['sha256'], historical['index']['bytes'])
        verify_delta(historical,index,delta,choices)
        for item in [*historical['inherited_chunks'],*historical['chunks']]:
            if item['name'] in inherited:
                existing = inherited[item['name']]
                need(all(existing[k] == item[k] for k in ('sha256','bytes','objects')), 'Historical chunk identity conflict')
            else:
                inherited[item['name']] = item
        for e in delta['overrides']:
            obj = e['recipe']['payload']
            carried_payloads.setdefault(obj['sha256'],obj)
    files = []
    prefix = channels.REPOSITORY + '/releases/download/v' + args.version + '/'
    used = set(inherited) | {p['name'] for p in [*base['chunks'], *bulk_parts]}
    number = max(int(n.split('-')[1]) for n in used)
    seen = set()
    assembler = codec.LocalAssembler(None,scratch,catalog)
    for edit in sorted(edits,key=lambda e:(e['owner'],e['member'])):
        key = edit['owner'],edit['member']
        need(key not in seen, 'Duplicate texture: ' + str(key))
        seen.add(key)
        original_recipe = by_name.get(key)
        if original_recipe is None:
            need(key in materials.APPROVED, 'Unknown, unselected, or duplicate texture: ' + str(key))
            active = extra.get(key)
            rid = materials.spec(*key)['id']
        else:
            rid = original_recipe['id']
            active = current[rid]['recipe'] if rid in current else original_recipe
        need(edit['previous_object_sha256'] == (active['object_sha256'] if active else None), 'Predecessor differs: ' + str(key))
        if edit.get('revert_to_base') is True:
            need('dds_path' not in edit and 'dds_sha256' not in edit, 'Revert cannot also provide a replacement')
            current.pop(rid, None)
            continue
        path = args.changes.parent / edit['dds_path']
        target = path.read_bytes()
        digest = codec.sha(target)
        need(digest == edit['dds_sha256'], 'Approved DDS differs: ' + str(path))
        if active and digest == active['object_sha256']:
            continue
        if original_recipe and digest == original_recipe['object_sha256']:
            current.pop(rid, None)
            continue
        if rid in grouped_ids:
            need(version_number(args.minimum_app) >= version_number(one.MARR_MIN_APP), 'Marr needs a newer launcher')
            local = stock_bytes(original_recipe,args.paks)
            row, data = one.publish_marr(original_recipe,local,target)
            need(assembler.assemble(local,data,row) == target, 'Grouped repair readback differs')
        elif original_recipe:
            row, data = make_target(original_recipe,target,stock_bytes(original_recipe,args.paks),assembler)
        else:
            spec = dict(owner=key[0], member=key[1], source={'dds_sha256':materials.approval(*key)[1]})
            local = stock_bytes(spec,args.paks)
            row, data = materials.publish(*key,local,target)
            need(assembler.assemble(local,data,row) == target, 'Added material readback differs')
        obj = row['payload']
        if obj['sha256'] in carried_payloads:
            row['payload'] = carried_payloads[obj['sha256']]
        else:
            number += 1
            chunk = package_file(folder,number,obj['entry'],data,prefix)
            obj['chunk'] = chunk['name']
            carried_payloads[obj['sha256']] = obj
            files.append(chunk)
        current[rid] = dict(previous_object_sha256=original_recipe['object_sha256'] if original_recipe else None,recipe=row)
    need(grouped or current != old_overrides, 'No texture changes to publish')
    effective = [current[r['id']]['recipe'] if r['id'] in current else r for r in recipes.values()]
    additions = [e['recipe'] for k,e in current.items() if k not in recipes and k not in grouped_ids]
    effective.extend(additions)
    effective.extend(current[r['id']]['recipe'] if r['id'] in current else r for r in bulk_rows)
    live = {r['payload']['chunk'] for r in effective}
    objects = {r['payload']['sha256']:r['payload'] for r in effective}
    targets = {r['object_sha256']:r['target'] for r in effective}
    transport = [p for p in [*base['chunks'],*inherited.values(),*files,*bulk_parts] if p['name'] in live]
    overrides = sorted(current.values(), key=lambda e:(e['recipe']['owner'],e['recipe']['member']))
    delta = dict(schema=DELTA,texture_version=args.version,base_index_sha256=base['index']['sha256'],overrides=overrides)
    if bulk_parts:
        delta.update(materials=bulk_rows, material_aliases=bulk_aliases)
    index_path = folder / 'channel-index.json'
    save(index_path,delta)
    new_source = dict(base,format=FORMAT,minimum_app_version=args.minimum_app,texture_version=args.version,base=base,
                      index=dict(pin(index_path),url=prefix+index_path.name),chunks=files,
                      inherited_chunks=[p for p in inherited.values() if p['name'] in live],
                      named_texture_count=base['named_texture_count']+len(additions)+len(bulk_rows)+len(bulk_aliases),
                      selected_groups=len(effective),prepared_groups=len(effective),
                      unique_payload_count=len(objects),generated_payload_bytes=sum(o['bytes'] for o in objects.values()),
                      reconstructed_local_bytes=sum(128+t['mip_bytes']+t['tail_bytes'] for t in targets.values()),
                      compressed_download_bytes=sum(p['bytes'] for p in files),
                      full_download_bytes=sum(p['bytes'] for p in transport))
    if bulk_parts:
        new_source.update(material_chunks=bulk_parts, material_download_bytes=sum(p['bytes'] for p in bulk_parts))
    verify_delta(new_source,index,delta,choices)
    source_path = folder / 'channel-source.json'
    save(source_path,new_source)
    created = files + (bulk_parts if grouped else [])
    pins = [pin(p) for p in [source_path,index_path,*[folder/c['name'] for c in created]]]
    need(all(all(c[k]==p[k] for k in p) for c,p in zip(created,pins[2:])), 'Transport bytes changed')
    (folder/'SHA256SUMS.txt').write_bytes(''.join(p['sha256']+'  '+p['name']+'\n' for p in pins).encode())
    return dict(version=args.version, new_texture_files=len(created), inherited_patch_files=len(new_source['inherited_chunks']),
                current_overrides=len(overrides), new_texture_bytes=sum(c['bytes'] for c in created))


def verify_delta(source, base_index, delta, choices):
    """Validate with the consumer before committing any publication files."""
    channels.validate_source(source)
    channels.delta.materialize(source,delta,base_index,choices,channels.validate_index)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source',type=Path,required=True,help='Verified preceding channel-source.json')
    parser.add_argument('--source-sha256',required=True,help='Preceding source digest from public release metadata')
    parser.add_argument('--base-index',type=Path,required=True,help='Full source release index')
    parser.add_argument('--previous-delta',type=Path,help='Previous channel-index.json for a sparse predecessor')
    parser.add_argument('--reuse-release',nargs=3,action='append',default=[],metavar=('SOURCE','SHA256','DELTA'),
                        help='Reuse immutable files from an older sparse release, including corrections since reverted')
    parser.add_argument('--changes',type=Path,required=True,help='JSON list of approved changed texture identities')
    parser.add_argument('--paks',type=Path,required=True,help='Read-only local original game archives')
    parser.add_argument('--version',required=True)
    parser.add_argument('--material-root',type=Path,help='Reviewed material pass directory')
    parser.add_argument('--material-staging',type=Path,help='Private working area on output volume')
    parser.add_argument('--material-aliases',type=Path,help='Reviewed shared material names')
    parser.add_argument('--workers',type=int,default=4)
    parser.add_argument('--minimum-app',default=MIN_APP)
    parser.add_argument('--output',type=Path,required=True,help='New directory for the release assets')
    args = parser.parse_args()
    need(not args.output.exists(),'Output already exists')
    args.output.parent.mkdir(parents=True,exist_ok=True)
    # Stage public files directly beneath the intended output parent so they
    # inherit its sharing ACL on Windows; codec scratch remains private.
    folder = args.output.parent / ('.channel-build-' + uuid.uuid4().hex)
    folder.mkdir()
    try:
        with tempfile.TemporaryDirectory(dir=args.output.parent,prefix='codec-') as temporary:
            result = write_release(args,folder,Path(temporary))
        folder.rename(args.output)
    finally:
        if folder.exists():
            for file in folder.iterdir():
                file.unlink()
            folder.rmdir()
    print(json.dumps(result))


if __name__ == '__main__':
    main()
