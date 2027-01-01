"""Resolve a cumulative texture-file manifest over a verified full release."""
from collections import Counter, defaultdict
from texture_swapper import core
from texturequest_latest import version_number
import texturequest_materials as materials
import texturequest_material_1k as one
from texturequest_dds_source import REPOSITORY, need, validate_pin

FORMAT = 'texturequest-generated-channels-overlay-v1'
# Canonical JSON digest of the public, checksum-verified 1.3.0 source descriptor.
# New full base releases can be verified against their official tagged source.
KNOWN_BASES = {'1.3.0': '72b12cdd08c7453f635446d9d3baa649e5d572590aedae075176bfcdbbf94ba6'}


def validate_descriptor(source):
    base = source['base']
    base_version = version_number(base['texture_version'])
    version = version_number(source['texture_version'])
    need(base_version < version and 'format' not in base, 'Expected an earlier full base release')
    known = KNOWN_BASES.get(base['texture_version'])
    need(known is None or core._digest(base) == known, 'Full base release identity differs')
    inherited = source['inherited_chunks']
    need(isinstance(inherited, list) and len(inherited) <= 100000, 'Invalid inherited channel inventory')
    for chunk in [*source['chunks'], *inherited]:
        validate_pin(chunk, 2 * 1024**3, r'channels-\d{3}-[a-f0-9]{12}\.zip')
        need(chunk['name'].endswith('-' + chunk['sha256'][:12] + '.zip') and
             type(chunk['objects']) is int and chunk['objects'] == 1,
             'A repair file must identify one content-addressed payload')
    for chunk in inherited:
        tag = chunk['url'].rsplit('/', 2)[-2][1:]
        need(base_version < version_number(tag) < version, 'Invalid inherited channel release')
    grouped = source.get('material_chunks', [])
    need(isinstance(grouped, list) and len(grouped) <= 900, 'Invalid material inventory')
    if grouped:
        need(version_number(source['minimum_app_version']) >= version_number(one.MIN_APP),
             'The material release requires a newer launcher')
    for chunk in grouped:
        validate_pin(chunk, 2 * 1024**3, r'channels-\d{3}-[a-f0-9]{12}\.zip')
        tag = chunk['url'].rsplit('/', 2)[-2][1:]
        need(base_version < version_number(tag) <= version and
             chunk['name'].endswith('-' + chunk['sha256'][:12] + '.zip') and
             type(chunk['objects']) is int and 0 < chunk['objects'] <= 512, 'Invalid material part')
    need(sum(p['bytes'] for p in grouped)==source.get('material_download_bytes',0),'Material download bytes differ')
    chunks = [*base['chunks'], *inherited, *source['chunks'], *grouped]
    need(len({c['name'] for c in chunks}) == len(chunks), 'Duplicate transport filename')
    need(type(source['full_download_bytes']) is int and source['full_download_bytes'] > 0,
         'Invalid full download size')


def zip_members(objects):
    entries = defaultdict(dict)
    for obj in objects:
        entries[obj['chunk']][obj['entry']] = obj
    return entries


def materialize(source, delta, base, choices, validate_index):
    """Keep immutable ZIP membership separate from the currently selected files."""
    need(delta.get('schema') == 'texturequest-generated-channels-delta-index-v1'
         and delta['texture_version'] == source['texture_version']
         and delta['base_index_sha256'] == source['base']['index']['sha256'],
         'Delta index does not identify the declared full base')
    overrides = delta['overrides']
    need(isinstance(overrides, list) and len(overrides) <= len(base['recipes']), 'Invalid recipe override count')
    recipes = {r['id']: r for r in base['recipes']}
    physical = zip_members(base['objects'])
    known_files = {o['sha256']: o for o in base['objects']}
    changed = {}
    additions = []
    existing_ids = {n['released_binding']['id'] for n in base['named_textures']}
    patch_chunks = {c['name']: c for c in [*source['inherited_chunks'], *source['chunks']]}
    bulk = delta.get('materials', [])
    need(isinstance(bulk, list), 'Invalid material rows')
    grouped_recipes = {r['id']: r for r in bulk}
    for item in overrides:
        row = item['recipe']
        key = row['id']
        old = recipes.get(key)
        need(key not in changed, 'Duplicate override')
        if key in grouped_recipes:
            # A repair can change the selected DDS without rewriting the
            # original ZIP, whose full membership is still checked below.
            prior = grouped_recipes[key]
            need(old is None and key not in existing_ids and row['profile'] in one.MARR and
                 version_number(source['minimum_app_version']) >= version_number(one.MARR_MIN_APP) and
                 prior['object_sha256'] == item['previous_object_sha256'], 'Invalid grouped repair')
            one.validate(row)
            mutable = {'profile', 'target', 'payload', 'object_sha256'}
            need({k:v for k,v in row.items() if k not in mutable} ==
                 {k:v for k,v in prior.items() if k not in mutable}, 'Changed grouped source')
        elif old is None:
            need(key not in existing_ids and item['previous_object_sha256'] is None and
                 version_number(source['minimum_app_version']) >= version_number(materials.MIN_APP),
                 'Unsupported new binding')
            materials.validate(row)
            additions.append(row)
        else:
            need(old['object_sha256'] == item['previous_object_sha256'], 'Override does not match a unique base recipe')
            fields = {'target', 'payload', 'object_sha256'}
            need({k: v for k, v in row.items() if k not in fields} ==
                 {k: v for k, v in old.items() if k not in fields}, 'Override changed a source or reconstruction setting')
            need(row['target']['layout'] == old['target']['layout'], 'Override target geometry changed')
        payload = row['payload']
        previous_file = known_files.get(payload['sha256'])
        if previous_file is not None:
            need(payload == previous_file, 'Conflicting content-addressed payload')
        else:
            need(payload['chunk'] in patch_chunks, 'New generated payload lacks a patch transport')
            known_files[payload['sha256']] = payload
            physical[payload['chunk']][payload['entry']] = payload
        if key not in grouped_recipes:
            recipes[key] = row
        changed[key] = row
    for chunk in patch_chunks:
        need(len(physical[chunk]) == 1, 'Repair ZIP membership differs')

    grouped = source.get('material_chunks', [])
    shared = delta.get('material_aliases', [])
    need(isinstance(bulk, list) and isinstance(shared, list) and bool(bulk)==bool(grouped)==bool(shared),
         'Material inventory differs')
    if grouped:
        one.approve(bulk, shared)
        names = {chunk['name'] for chunk in grouped}
        for row in bulk:
            one.validate(row)
            key = row['id']
            need(key not in recipes and key not in existing_ids, 'Duplicate material binding')
            payload = row['payload']
            need(payload['chunk'] in names and known_files.setdefault(payload['sha256'],payload)==payload,
                 'Unexpected or conflicting material object')
            physical[payload['chunk']][payload['entry']] = payload
            recipes[key] = changed.get(key, row)
            additions.append(recipes[key])
        for chunk in grouped:
            need(len(physical[chunk['name']])==chunk['objects'], 'Material ZIP membership differs')
    named = []
    aliases = {a['id']: a for a in base['aliases']['aliases']}
    for n in base['named_textures']:
        replacement = changed.get(n['recipe_id'])
        if replacement is not None:
            binding = n['released_binding']
            if binding['id'] == n['recipe_id']:
                binding = dict(binding, object_sha256=replacement['object_sha256'], target=replacement['target'])
            n = dict(n, released_binding=binding, runtime_target_sha256=replacement['object_sha256'])
            aliases[binding['id']] = dict(aliases[binding['id']], original=binding['object_sha256'],
                                          selected=replacement['object_sha256'])
        named.append(n)
    for row in additions:
        named.append(dict(recipe_id=row['id'], released_binding=row, runtime_target_sha256=row['object_sha256']))
        aliases[row['id']] = dict(id=row['id'], original=row['object_sha256'], selected=row['object_sha256'])
    for owner, member, primary_owner, primary_member in shared:
        primary = recipes[one.identifier(primary_owner, primary_member)]
        key = one.identifier(owner, member)
        binding = dict(primary, id=key, owner=owner, member=member)
        target = primary['object_sha256']
        named.append(dict(recipe_id=primary['id'], released_binding=binding, runtime_target_sha256=target))
        aliases[key] = dict(id=key, original=target, selected=target)
    objects = {r['payload']['sha256']: r['payload'] for r in recipes.values()}
    counts = Counter(o['chunk'] for o in objects.values())
    all_chunks = [*patch_chunks.values(), *grouped, *source['base']['chunks']]
    live_chunks = [c for c in all_chunks if counts[c['name']]]
    need(sum(c['bytes'] for c in live_chunks) == source['full_download_bytes'], 'Full transport bytes differ')
    logical = dict(base, texture_version=source['texture_version'], recipes=list(recipes.values()),
                   objects=list(objects.values()), named_textures=named,
                   aliases=dict(base['aliases'], aliases=list(aliases.values())))
    inventory = dict(source, chunks=[dict(c, objects=counts[c['name']]) for c in live_chunks])
    validate_index(logical, inventory, choices)
    return logical, live_chunks, physical
