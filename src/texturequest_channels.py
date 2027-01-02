"""Download generated channels; assemble DDS locally from the player's originals.

No stock channel, DDS or PAK download fallback is admitted. DDSStore below is
only the local immutable cache/receipt reader also used by the graphics manager.
"""
from collections import Counter, defaultdict
from contextlib import ExitStack
from concurrent.futures import ThreadPoolExecutor
from functools import partial
import hashlib
import json
from pathlib import Path
import re
import shutil
import stat
import threading
import zipfile
from urllib.request import urlopen

from texture_swapper import core
from texturequest_latest import _read, version_number
from texturequest_release import check_pause
from texturequest_direct import _download as download_archive
from texturequest_dds_source import DDSStore, pin_file, verify_dds, _write_new, validate_pin, MAX_INDEX, REPOSITORY, API, need, sha
from texturequest_shared_textures import group_key, resolve
import texturequest_loose_map as loose_map
import texturequest_graphics_catalog as catalog
import texturequest_graphics_vpk as vpk
import texturequest_channel_codec as codec
import texturequest_channel_delta as delta
import texturequest_materials as materials
import texturequest_material_1k as one
import texturequest_map_cache as map_cache
import texturequest_compact as compact
import texturequest_compact_store as compact_store

_download = partial(download_archive, retry_bad_transport=True)


def validate_source(source):
    need(source.get('schema') == 'texturequest-generated-channels-source-v1' and
         all(source.get(k) is False for k in ('contains_stock_channels','contains_full_dds','contains_game_archives')),
         'This installer requires generated-channel data; full DDS/PAK downloads are not supported.')
    version_number(source['texture_version'])
    overlay = source.get('format') == delta.FORMAT
    need('format' not in source or overlay, 'Unsupported generated-channel manifest format')
    validate_pin(source['index'], MAX_INDEX, r'channel-index\.json')
    chunks=source['chunks']
    need(isinstance(chunks,list) and len(chunks) <= (100000 if overlay else 4096)
         and (chunks or overlay), 'Invalid channel chunk inventory')
    prefix=REPOSITORY+'/releases/download/v'+source['texture_version']+'/'
    for pin in [source['index'],*chunks]:
        need(pin['url']==prefix+pin['name'], 'Channel release URL differs')
    for chunk in chunks:
        validate_pin(chunk,2*1024**3,r'channels-\d{3}-[a-f0-9]{12}\.zip')
        need(type(chunk['objects']) is int and 0<chunk['objects']<=100000,'Invalid channel chunk count')
    need(len({c['name'] for c in chunks})==len(chunks) and
         sum(c['bytes'] for c in chunks)==source['compressed_download_bytes'],'Channel byte accounting')
    if overlay:
        delta.validate_descriptor(source)
        validate_source(source['base'])
    return source


def fetch_source(opener=urlopen, pause=None, minimum='1.3.0'):
    metadata=core._json(_read(API,8*1024**2,opener,pause))
    tag=metadata.get('tag_name','')
    need(tag.startswith('v') and version_number(tag[1:])>=version_number(minimum) and
         metadata.get('draft') is False and metadata.get('prerelease') is False and metadata.get('published_at') and
         metadata.get('html_url')==REPOSITORY+'/releases/tag/'+tag,'Unexpected texture release')
    assets=[a for a in metadata['assets'] if a.get('name')=='channel-source.json']
    need(len(assets)==1,'Release has no unique channel-source.json; update the texture data source.')
    asset=assets[0]
    pin=dict(name=asset['name'],bytes=asset['size'],sha256=str(asset['digest']).removeprefix('sha256:'),url=asset['browser_download_url'])
    validate_pin(pin,4*1024**2,r'channel-source\.json')
    need(pin['url']==REPOSITORY+'/releases/download/'+tag+'/channel-source.json' and asset.get('state')=='uploaded','Unexpected channel source')
    raw=_read(pin['url'],pin['bytes'],opener,pause)
    need(len(raw)==pin['bytes'] and sha(raw)==pin['sha256'],'Channel source checksum')
    source=validate_source(core._json(raw))
    need(source['texture_version']==tag[1:],'Channel source version differs')
    from texturequest_version import APP_VERSION
    need(version_number(APP_VERSION)>=version_number(source.get('minimum_app_version','1.9.0')),'Update TextureQuest before using this texture release.')
    return source


def valid_sha(value):
    return isinstance(value,str) and re.fullmatch('[a-f0-9]{64}',value) is not None


def validate_index(index, source, choices):
    need(index.get('schema')=='texturequest-generated-channels-index-v1' and
         index.get('texture_version')==source['texture_version'],'Unsupported channel index')
    recipes=index['recipes'];objects=index['objects'];named=index['named_textures']
    need(isinstance(recipes,list) and 0<len(recipes)==source['selected_groups']==source['prepared_groups']<=100000 and
         source['pending_groups']==0 and not index['pending'],'Channel recipe cardinality')
    need(len(named)==source['named_texture_count']<=200000 and len(objects)==source['unique_payload_count']<=100000,'Channel index cardinality')
    by_id={r['id']:r for r in recipes}; pins={o['sha256']:o for o in objects}; chunks={c['name']:c for c in source['chunks']}
    need(len(by_id)==len(recipes) and len(pins)==len(objects),'Duplicate channel identity')
    for obj in objects:
        need(valid_sha(obj['sha256']) and obj['entry']=='channels/'+obj['sha256']+'.tqc' and obj['chunk'] in chunks and
             type(obj['bytes']) is int and 24<obj['bytes']<=catalog.MAX_DDS,'Invalid channel object')
    groups=set()
    for row in recipes:
        core._name(row['owner']);core._member(row['member'])
        need(row['id']==sha((row['owner'].lower()+'\0'+row['member']).encode()) and valid_sha(row['object_sha256']), 'Channel recipe identity')
        source_layout=row['source']['layout'];target_layout=row['target']['layout']
        bulk = row.get('profile') in one.ALL_KINDS
        detail = bulk or row.get('profile') in (materials.NORMAL, materials.GLOSS)
        if bulk:
            one.validate(row)
        elif detail:
            materials.validate(row)
        for layout in (source_layout,target_layout):
            need(type(layout) is list and len(layout)==5 and all(type(v) is int for v in layout) and
                 0<layout[0]<=4096 and 0<layout[1]<=4096 and 0<layout[2]<=13 and
                 (layout[3] in codec.PROFILES or (detail and layout[3]==6) or (bulk and layout[3]==7))
                 and layout[4]==1,'Unsupported channel geometry')
            catalog.mip_levels(tuple(layout))
        if not detail:
            need(source_layout[3:]==target_layout[3:] and row['profile']==codec.PROFILES[target_layout[3]] and
                 row['generated_channels']==['R','G','B'] and row['local_game_channels']==['A'],'Channel ownership/profile differs')
        need(row['payload']==pins.get(row['payload']['sha256']) and valid_sha(row['source']['dds_sha256']) and
             valid_sha(row['source']['fingerprint']),'Channel payload/source identity')
        need(type(row['wrap']) is list and len(row['wrap'])==2 and all(type(v) is bool for v in row['wrap']),'Invalid reconstruction wraps')
        need(row.get('local_alpha_policy','EXACT_LEGACY_V1') in ('EXACT_LEGACY_V1','SOURCE_REFERENCE_LANCZOS4_BOX_V1'),'Unsupported alpha policy')
        if row.get('local_alpha_policy')=='SOURCE_REFERENCE_LANCZOS4_BOX_V1':
            need(valid_sha(row.get('reference_dds_sha256')),'Missing prior output identity')
        target=row['target']; size=sum(v[4] for v in catalog.mip_levels(tuple(target_layout)))
        need(target['mip_bytes']==size and 0<=target['tail_bytes']<=4096 and
             all(valid_sha(target[k]) for k in ('fingerprint','mip_sha256','tail_sha256')),'Invalid target layout/mip/tail')
        key=group_key(row);need(key not in groups,'Duplicate source group');groups.add(key)
    need(set(pins)=={r['payload']['sha256'] for r in recipes},'Unreferenced payload')
    need(sum(o['bytes'] for o in objects)==source['generated_payload_bytes'],'Channel payload accounting')
    chunk_counts = Counter(o['chunk'] for o in objects)
    for name,chunk in chunks.items():need(chunk_counts[name]==chunk['objects'],'Chunk cardinality differs')
    bindings=[];ids=set()
    for named_row in named:
        before=named_row['released_binding'];recipe=by_id[named_row['recipe_id']]
        core._name(before['owner']);core._member(before['member'])
        need(before['id']==sha((before['owner'].lower()+'\0'+before['member']).encode()) and before['id'] not in ids,'Named identity differs')
        ids.add(before['id'])
        need(group_key(before)==group_key(recipe) and named_row['runtime_target_sha256']==recipe['object_sha256'],'Named recipe differs')
        bindings.append(before)
    # Independently retain the established correction-first shared selection.
    selected,aliases=resolve(dict(named_textures=bindings,texture_version=source['texture_version']),choices)
    need({r['id'] for r in selected}==set(by_id),'Published shared selection differs from correction policy')
    need(index['aliases']['pending']==[] and len(index['aliases']['aliases'])==len(bindings),'Alias cardinality')
    expected_aliases={r['id']:(by_id[n['recipe_id']]['object_sha256'],r['object_sha256']) for n,r in zip(named,bindings)}
    actual_aliases={r['id']:(r['selected'],r['original']) for r in index['aliases']['aliases']}
    need(len(actual_aliases)==len(bindings) and actual_aliases==expected_aliases,'Alias selection differs')
    return index


def _cached_index(metadata, pin, opener, pause):
    """Use the verified local copy, or fetch only this exact metadata file."""
    path = core._plain(metadata / (pin['sha256'] + '.json'), metadata)
    if not path.exists():
        need(opener is not None, 'Required local channel index is missing')
        raw = _read(pin['url'], pin['bytes'], opener, pause)
        need(len(raw) == pin['bytes'] and sha(raw) == pin['sha256'], 'Channel index checksum')
        _write_new(path, raw)
    with catalog.held(path) as (stream, identity):
        need(identity[2] == pin['bytes'], 'Channel index size differs')
        raw = stream.read()
    need(sha(raw) == pin['sha256'], 'Channel index checksum')
    return core._json(raw)


def load_inventory(source, choices, metadata, opener=None, pause=None):
    index = _cached_index(metadata, source['index'], opener, pause)
    if source.get('format') != delta.FORMAT:
        validate_index(index, source, choices)
        return index, source['chunks'], delta.zip_members(index['objects'])
    base = source['base']
    # For a future full baseline, compare its descriptor with the original
    # tagged release before trusting its index or file pins. A refresh without
    # an opener only reads a previously committed, exact-source preparation.
    if base['texture_version'] not in delta.KNOWN_BASES and opener is not None:
        url = REPOSITORY + '/releases/download/v' + base['texture_version'] + '/channel-source.json'
        published = core._json(_read(url, 4 * 1024**2, opener, pause))
        need(core._digest(published) == core._digest(base), 'Published full base release identity differs')
    original = _cached_index(metadata, base['index'], opener, pause)
    validate_index(original, base, choices)
    return delta.materialize(source, index, original, choices, validate_index)


def project(index, ready):
    by_id={r['id']:r for r in index['recipes']}
    objects={r['object_sha256']:dict(sha256=r['object_sha256'],entry='dds/'+r['object_sha256']+'.dds',
             bytes=128+r['target']['mip_bytes']+r['target']['tail_bytes']) for r in ready}
    rows=[dict(n['released_binding'],object_sha256=by_id[n['recipe_id']]['object_sha256'],target=by_id[n['recipe_id']]['target'])
          for n in index['named_textures']]
    return dict(texture_version=index['texture_version'],named_textures=rows,objects=list(objects.values()))


def read_sources(game, recipes, index, pause):
    """Read bounded originals with writes denied; close handles before decoding."""
    needed={r['id']:r for r in recipes}; candidates=defaultdict(list)
    for n in index['named_textures']:
        row=n['released_binding'];recipe=needed.get(n['recipe_id'])
        if recipe and row['source']['dds_sha256']==recipe['source']['dds_sha256']:
            candidates[row['owner']].append((recipe['id'],row['member']))
    found={}
    for owner,rows in sorted(candidates.items()):
        check_pause(pause)
        if all(key in found for key,_ in rows):continue
        path=core._plain(game/'paks'/core._name(owner),game)
        if not path.is_file():continue
        with catalog.held(path) as (stream,identity):
            entries={e.member:e for e in vpk.index(stream,identity[2]).entries}
            for key,member in rows:
                check_pause(pause)
                if key in found or member not in entries:continue
                raw=vpk.member_data(stream,entries[member])
                if sha(raw)==needed[key]['source']['dds_sha256']:found[key]=raw
    return found


class ChannelStore(DDSStore):
    def summary(self):
        value = super().summary()
        return value if value and value.get('distribution') == 'generated-channels-only' else None

    def saved(self):
        value = super().saved()
        return value if value and value.get('distribution') == 'generated-channels-only' else None

    def _save_map(self, raw):
        maps = core._plain(self.base / 'maps', self.base)
        maps.mkdir(exist_ok=True)
        digest = sha(raw)
        path = core._plain(maps / (digest + '.bin'), maps)
        if not path.exists():
            _write_new(path, raw)
        pin = dict(path=str(path), bytes=len(raw), sha256=digest)
        pin_file(path, pin)
        return pin

    def _commit(self, pointer, value):
        if pointer.exists():
            history = core._plain(self.base / 'receipts', self.base)
            history.mkdir(exist_ok=True)
            old = pointer.read_bytes()
            saved = history / (sha(old) + '.json')
            if not saved.exists():
                _write_new(saved, old)
        core._save(pointer, value)

    def migrate_native_mask(self, saved, raw, index):
        """Refresh an old, verified map without unpacking or scanning the other textures."""
        offset = loose_map.native_mask_row(raw)
        if offset is None:
            return saved
        need(any(group_key(row) == loose_map.VP_MASK_GROUP for row in index['recipes']),
             'Saved native mask does not match the selected release')
        summary = saved['coverage']
        need(not summary.get('native_groups'), 'Saved native mask policy differs')
        pin = summary['report']
        report_path = core._plain(pin['path'], self.base / 'metadata')
        pin_file(report_path, pin)
        report = core._json(report_path.read_bytes())
        header = list(loose_map.wire.HEADER.unpack_from(raw))
        need(header[-2] == report['mapped_groups'] == summary['mapped_groups'], 'Saved coverage differs from map')
        need(header[-2] > 1, 'No compatible replacement remains. Verify the other game sources before updating textures.')
        header[-2] -= 1
        updated = (loose_map.wire.HEADER.pack(*header) + raw[loose_map.wire.HEADER.size:offset]
                   + raw[offset + loose_map.wire.ROW.size:])
        need(loose_map.native_mask_row(updated) is None, 'Duplicate native mask key in saved map')
        report.update(mapped_groups=header[-2], native_groups=[loose_map.VP_MASK_GROUP])
        coverage = dict(summary, mapped_groups=header[-2], native_groups=1, report=self._metadata(report))
        value = dict(saved, map=self._save_map(updated), coverage=coverage)
        self._commit(core._plain(self.state_dir / 'dds-prepared.json', self.state_dir), value)
        return value

    def _storage(self, value, objects, pins, converted):
        for key in ('packed_maps', 'packed_count', 'stored_bytes', 'compact_count', 'compact_cache'):
            value.pop(key, None)
        count = sum(pin.get('format') == 'tqc' for pin in pins.values())
        if pins or converted:
            value.update(packed_maps=self._metadata(pins), packed_count=len(pins),
                         stored_bytes=sum(pins.get(o['sha256'],o)['bytes'] for o in objects))
        if count or converted:
            value['compact_count'] = count
        if converted:
            value['compact_cache'] = 1

    def compact_saved(self, saved, *, in_use=lambda:False, pause=None, overall=lambda *_:None, progress=lambda _:None):
        """Migrate an admitted, committed cache after a compatible hook is installed."""
        from texturequest_processes import ensure_closed

        def idle():
            check_pause(pause)
            ensure_closed()
            need(not in_use(), 'Close EQ2 and update all shared installations before compressing textures.')

        pointer = core._plain(self.state_dir/'dds-prepared.json', self.state_dir)
        with core._lock(self.state_dir/'operation.lock'), core._lock(self.state_dir/'sideload/helper-owner.lock'):
            idle()
            need(saved.get('distribution') == 'generated-channels-only' and core._load(pointer) == saved,
                 'Saved texture preparation changed before conversion')
            self.verify_for_install(saved)
            rows = self.object_rows(saved)
            known = self._packed_pins(saved)
            pins = {}
            title = 'Compressing saved textures'
            progress(title + '. Completed files are kept if paused.')
            overall(title, 0, len(rows), 0, len(rows))
            with compact_store.Workers(self.objects/'dds', known, pins, pause) as jobs:
                for i, obj in enumerate(rows):
                    check_pause(pause)
                    if i and not i % 64:
                        idle()
                        done = i-len(jobs.pending)
                        overall(title, done, len(rows), done, len(rows))
                    path = core._plain(self.objects/obj['entry'], self.objects)
                    if compact.eligible(obj):
                        jobs.submit(path, obj)
                    elif not path.exists() and map_cache.eligible(obj['bytes']):
                        pin = self._existing_material(path, obj, False, known, False, pause)
                        pins[obj['sha256']] = pin
                    else:
                        pin_file(path, obj)
            idle()
            overall(title, len(rows), len(rows), len(rows), len(rows))
            updated = dict(saved)
            self._storage(updated, rows, pins, True)
            self._compact_inventory(updated, rows)
            idle()
            need(core._load(pointer)==saved, 'Saved texture preparation changed during conversion')
            if updated != saved:
                self._commit(pointer, updated)
            return updated

    @staticmethod
    def _save_material(path, obj, raw, scalar, pause, retire=None):
        """Finish and read back the new representation before retiring any raw copy."""
        if not path.exists():
            packed = map_cache.encode(raw, scalar)
            check_pause(pause)
            _write_new(path, packed)
        with catalog.held(path) as (stream, identity):
            stored = identity[2]
            need(map_cache.read(stream, stored, obj) == raw, 'Material cache readback differs')
            pin = dict(bytes=stored, sha256=catalog.sha_file(stream))
            check_pause(pause)
            if retire is not None:
                retire.remove()
            return pin

    def _existing_material(self, path, obj, scalar, pins, compact, pause):
        from texturequest_direct import DirectoryCustody, FileCustody
        packed = core._plain(path.with_suffix('.tqz'), self.objects)
        if path.exists():
            if not compact:
                pin_file(path, obj)
                return None
            # Keep the exact source and directory held through the new file's
            # independent readback. An interruption can leave both files.
            with DirectoryCustody(path.parent), FileCustody(path) as original:
                original.checked(dict(obj, name=path.name), pause)
                original.stream.seek(0)
                raw = original.stream.read(obj['bytes'] + 1)
                return self._save_material(packed, obj, raw, scalar, pause, original)
        with catalog.held(packed) as (stream, identity):
            size = identity[2]
            need(136 < size < obj['bytes'] and packed.stat().st_nlink == 1, 'Invalid material cache file')
            pin = dict(bytes=size, sha256=catalog.sha_file(stream))
            if pins.get(obj['sha256']) != pin:
                stream.seek(0)
                map_cache.read(stream, size, obj)
            return pin

    def prepare(self,source,game,choices,*,opener=urlopen,pause=None,progress=lambda _:None,overall=lambda *_:None,in_use=lambda:False,
                compact_existing=False,compact_cache=False):
        source=validate_source(source);game=core._plain(core.validate_game(game).parent)
        self.base=core._plain(self.base,self.state_dir)
        self.objects=core._plain(self.objects,self.base)
        self.base.mkdir(parents=True,exist_ok=True)
        with core._lock(self.state_dir/'operation.lock'),core._lock(self.state_dir/'sideload/helper-owner.lock'), ExitStack() as stack:
            need(not in_use(),'Close EQ2 before preparing texture updates.')
            pointer=core._plain(self.state_dir/'dds-prepared.json',self.state_dir)
            previous=None
            if pointer.exists():
                previous=core._load(pointer)
                need(previous.get('schema')=='texturequest-loose-dds-prepared-v1','Unknown preparation is preserved')
                need(version_number(source['texture_version'])>=version_number(previous['texture_version']),'Texture downgrade refused')
                if source['texture_version']==previous['texture_version']:
                    need(previous['source_sha256']==core._digest(source),'Published source changed without a version change')
            metadata=core._plain(self.base/'metadata',self.base);metadata.mkdir(exist_ok=True)
            index, transports, zip_entries = load_inventory(source, choices, metadata, opener, pause)
            known_packed = self._packed_pins(previous)
            packed_maps = {}
            self.objects.mkdir(exist_ok=True);core._plain(self.objects/'dds',self.objects).mkdir(exist_ok=True)
            jobs = None
            repair_admitted = False
            if compact_cache:
                need(not in_use(),'Close EQ2 before compacting textures.')
                jobs = stack.enter_context(compact_store.Workers(self.objects/'dds', known_packed, packed_maps, pause))
            downloads=core._plain(self.base/'downloads',self.base);downloads.mkdir(exist_ok=True)
            scratch=core._plain(self.base/'scratch',self.base);scratch.mkdir(exist_ok=True)
            assembler=codec.LocalAssembler(None,scratch,catalog)
            recipes=index['recipes'];ready=[];pending=[]
            native_recipes = [r for r in recipes if group_key(r) == loose_map.VP_MASK_GROUP]
            native_ids = {r['id'] for r in native_recipes}
            total=len(recipes)
            chunks={c['name']:c for c in transports}
            chunk_rows=defaultdict(list)
            for row in recipes:
                if row['id'] not in native_ids:
                    chunk_rows[row['payload']['chunk']].append(row)
            cancelled=threading.Event()
            def stopped():
                return cancelled.is_set() or bool(pause and pause())
            def repair_compact(row, stamp):
                nonlocal repair_admitted
                key = row['object_sha256']
                path = core._plain(self.objects/'dds'/(key+'.dds'), self.objects)
                known = known_packed.get(key)
                need(previous and previous.get('compact_count') and isinstance(known,dict) and
                     known.get('format') == 'tqc',
                     f'Unrecognized file. Move {path.with_suffix(".tqc")} aside and run Repair textures.')
                if not repair_admitted:
                    # Authorize recovery from the committed roster and packed inventory,
                    # never from the hash-shaped filename alone.
                    self.verify_for_install(previous)
                    repair_admitted = True
                check_pause(pause)
                need(not in_use(),'Close EQ2 before repairing compact textures.')
                obj = dict(sha256=key,bytes=128+row['target']['mip_bytes']+row['target']['tail_bytes'])
                preserved = compact_store.preserve_damaged(path, obj, known, stamp, pause)
                progress('Damaged texture preserved as ' + preserved.name)
                if path.exists() or (row['profile'] in one.KINDS and path.with_suffix('.tqz').exists()):
                    packed_maps[key] = compact_store.save(path, obj, None, pause, convert=True)
                    return True
                return False  # Reuse the ordinary missing-channel download and local assembly.
            def open_transfer(request, **kwargs):
                check_pause(stopped)
                return opener(request, **kwargs)
            def transfer(chunk):
                check_pause(stopped)
                download=dict(chunk,entries=chunk['objects']);download.pop('objects')
                return _download(download,downloads,
                    notify=lambda m,done=0,total=1:overall('Downloading custom channels',done,total,len(ready),len(recipes)),
                    pause=stopped,opener=open_transfer)
            def finish_transfer(active):
                future,name,usable,originals=active
                path=future.result()
                check_pause(pause)
                need(not in_use(),'Close EQ2 before building texture updates.')
                expected=zip_entries[name]
                with catalog.held(path),zipfile.ZipFile(path) as archive:
                    infos=archive.infolist()
                    need(len(infos)==len(expected) and {i.filename for i in infos}==set(expected),'Channel ZIP membership differs')
                    for info in infos:
                        obj=expected[info.filename]
                        need(info.file_size==obj['bytes'] and not info.flag_bits&1 and stat.S_IFMT(info.external_attr>>16)==stat.S_IFREG,'Channel ZIP entry type/length differs')
                    for row in usable:
                        check_pause(pause)
                        payload=archive.read(row['payload']['entry'])
                        raw=assembler.assemble(originals.pop(row['id']),payload,row)
                        obj=dict(sha256=row['object_sha256'],bytes=len(raw))
                        verify_dds(raw,obj,[row['target']])
                        destination=core._plain(self.objects/'dds'/(row['object_sha256']+'.dds'),self.objects)
                        if jobs and compact.eligible(obj):
                            jobs.submit(destination, obj, raw=raw)
                        elif row['profile'] in one.KINDS:
                            packed = core._plain(destination.with_suffix('.tqz'), self.objects)
                            packed_maps[obj['sha256']] = self._save_material(
                                packed, obj, raw, one.KINDS[row['profile']]=='gloss', pause)
                        else:
                            _write_new(destination,raw)
                        ready.append(row)
                        overall('Building local textures',len(ready),total,len(ready),total)
                if jobs:
                    jobs.finish()  # Keep the transport until every new file is read back.
                path.unlink() # Only our verified transport ZIP; local DDS survive interruption.
            # One transport can run while the next chunk's local outputs are
            # checked. No whole-cache census precedes the first needed ZIP.
            # A failed scan cancels the owned worker before either lock exits.
            workers=ThreadPoolExecutor(max_workers=1)
            active=None;checked=len(native_ids)
            try:
                overall('Checking saved textures',checked,total,checked,total)
                for name,chunk in chunks.items():
                    check_pause(pause)
                    required=[]
                    checked_compact=[]
                    checked_use=False
                    for row in chunk_rows[name]:
                        check_pause(pause)
                        if active is not None and active[0].done():active[0].result()
                        path=core._plain(self.objects/'dds'/(row['object_sha256']+'.dds'),self.objects)
                        kind=one.KINDS.get(row['profile'])
                        obj=dict(sha256=row['object_sha256'],bytes=128+row['target']['mip_bytes']+row['target']['tail_bytes'])
                        has_compact = path.with_suffix('.tqc').exists() and compact.eligible(obj)
                        if has_compact or path.exists() or (kind and core._plain(path.with_suffix('.tqz'), self.objects).exists()):
                            if jobs and compact.eligible(obj):
                                if not checked_use:
                                    need(not in_use(),'Close EQ2 before compacting textures.')
                                    checked_use=True
                                jobs.submit(path, obj, repair=has_compact)
                            elif has_compact:
                                pin = compact_store.save(path, obj, known_packed.get(obj['sha256']), pause, convert=False)
                                packed_maps[obj['sha256']] = pin
                            elif kind:
                                if compact_existing and not checked_use:
                                    need(not in_use(),'Close EQ2 before compacting material maps.')
                                    checked_use=True
                                if compact_existing and path.exists():
                                    overall('Compressing saved material maps', checked, total, checked, total)
                                pin = self._existing_material(path, obj, kind=='gloss', known_packed, compact_existing, pause)
                                if pin:
                                    packed_maps[obj['sha256']]=pin
                            else:
                                pin_file(path,obj)
                            if jobs and has_compact:
                                checked_compact.append(row)
                            else:
                                ready.append(row)
                        else:required.append(row)
                        checked+=1
                        if checked % 32 == 0:
                            overall('Checking saved textures',checked,total,checked,total)
                    overall('Checking saved textures',checked,total,checked,total)
                    if checked_compact:
                        jobs.finish()
                        missing = set()
                        for candidate in checked_compact:
                            key = candidate['object_sha256']
                            stamp = jobs.damaged.pop(key, None)
                            if stamp is not None and not repair_compact(candidate, stamp):
                                missing.add(key)
                            # Distinct source recipes can share one target DDS.
                            (required if key in missing else ready).append(candidate)
                    if not required:continue
                    if active is not None:
                        finish_transfer(active)
                        active=None
                    progress('Reading local game channels for '+name+'; remaining differences are still being checked.')
                    originals=read_sources(game,required,index,pause)
                    usable=[r for r in required if r['id'] in originals]
                    pending.extend(dict(id=r['id'],owner=r['owner'],member=r['member'],reason='current-source-unmatched')
                                   for r in required if r['id'] not in originals)
                    if not usable:continue
                    check_pause(pause)
                    need(not in_use(),'Close EQ2 before building texture updates.')
                    output_bytes=sum(128+r['target']['mip_bytes']+r['target']['tail_bytes'] for r in usable)
                    need(shutil.disk_usage(self.base).free>=chunk['bytes']+output_bytes+64*core.CHUNK,'Not enough space for this download and local reconstruction.')
                    progress('Downloading missing custom channels: '+name)
                    active=(workers.submit(transfer,chunk),name,usable,originals)
                if active is not None:finish_transfer(active)
                if jobs:
                    jobs.finish()
            finally:
                cancelled.set()
                workers.shutdown(wait=True,cancel_futures=True)
            check_pause(pause);need(not in_use(),'Close EQ2 before activating texture updates.')
            need(ready,'No compatible local game sources were found. Patch EQ2 to stock, then try again.')
            overall('Matching game textures',0,0,0,0)
            local=project(index,ready)
            raw,coverage=loose_map.build(game,local,ready,index['aliases'],self.objects,core._digest(source),progress,pause,
                                        native_recipes=native_recipes, overall=overall)
            coverage['pending'].extend(pending)
            coverage['selected_groups']=len(recipes)
            native_count=len(coverage.get('native_groups', ()))
            coverage['pending_groups']=len(recipes)-coverage['mapped_groups']-native_count
            coverage['distribution']='generated-channels-only'
            objects=sorted(local['objects'],key=lambda o:o['sha256'])
            value=dict(schema='texturequest-loose-dds-prepared-v1',texture_version=source['texture_version'],source_sha256=core._digest(source),
                       index_sha256=source['index']['sha256'],choices_sha256=core._digest(choices),game=str(game),object_root=str(self.objects),
                       objects=self._metadata(objects),object_count=len(objects),object_bytes=sum(o['bytes'] for o in objects),
                       named_textures=source['named_texture_count'],distribution='generated-channels-only',
                       map=self._save_map(raw),
                       coverage=dict(mapped_groups=coverage['mapped_groups'],selected_groups=len(recipes),pending_groups=coverage['pending_groups'],report=self._metadata(coverage)))
            if native_count:
                value['coverage']['native_groups']=native_count
            self._storage(value, objects, packed_maps, compact_cache)
            self.verify(value,full=False,overall=overall,pause=pause)
            self._commit(pointer,value)
            progress('Textures ready.' if not coverage['pending_groups'] else str(coverage['pending_groups'])+' changed or missing source groups stay original; details saved in the coverage report.')
            return value
