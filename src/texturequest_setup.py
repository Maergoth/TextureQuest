"""Prepare replacements before the normal, guarded hook handoff."""
from texture_swapper import core
from texturequest_processes import ensure_closed
from texturequest_release import check_pause


def _saved_runtime_refresh(game, source, choices, store, state, in_use, pause):
    """Reuse a current channel preparation, never claim a fresh game census."""
    from texturequest_channels import validate_source, load_inventory
    from texturequest_dds_source import DDSStore, need, sha
    from texturequest_texture_map import HEADER, MAX_BYTES
    source = validate_source(source)
    game = core._plain(core.validate_game(game).parent)  # Directory/EXE admission only, no PAK census.
    with core._lock(state / 'operation.lock'), core._lock(state / 'sideload/helper-owner.lock'):
        ensure_closed(); check_pause(pause)
        if in_use():
            raise ValueError('Close EQ2 before refreshing its graphics runtime. The hook was kept.')
        pointer = core._plain(state / 'dds-prepared.json', state)
        if not pointer.exists(): return None
        # Read the base summary so valid legacy receipts retain normal preparation.
        saved = DDSStore.summary(store)
        repair = 'Saved texture preparation changed. Use Verify / Update textures to repair it.'
        need(saved is not None, repair)
        if saved.get('distribution') != 'generated-channels-only' or saved['texture_version'] != source['texture_version']:
            return None
        try:
            expected = dict(schema='texturequest-loose-dds-prepared-v1', distribution='generated-channels-only',
                texture_version=source['texture_version'], source_sha256=core._digest(source),
                index_sha256=source['index']['sha256'], choices_sha256=core._digest(choices),
                named_textures=source['named_texture_count'])
            need(all(saved.get(key) == value for key, value in expected.items()), repair)
            need(core._plain(saved['game']) == core._plain(game), repair)
            coverage = saved['coverage']
            native = coverage.get('native_groups', 0)
            if (any(type(coverage.get(key)) is not int for key in ('mapped_groups', 'selected_groups', 'pending_groups'))
                    or type(native) is not int or native not in (0, 1)
                    or coverage['selected_groups'] != source['selected_groups']
                    or not 0 < coverage['mapped_groups'] <= coverage['selected_groups'] - native
                    or coverage['pending_groups'] != coverage['selected_groups'] - coverage['mapped_groups'] - native): raise ValueError(repair)
            metadata = core._plain(store.base / 'metadata', store.base)
            index, _, _ = load_inventory(source, choices, metadata, pause=pause)
            targets = {}
            for recipe in index['recipes']:
                check_pause(pause)
                digest = recipe['object_sha256']
                target = dict(sha256=digest, entry='dds/' + digest + '.dds',
                              bytes=128 + recipe['target']['mip_bytes'] + recipe['target']['tail_bytes'])
                need(digest not in targets or targets[digest] == target, repair)
                targets[digest] = target
            rows = store.object_rows(saved)
            need(rows and len({row['sha256'] for row in rows}) == len(rows) and all(row == targets.get(row['sha256']) for row in rows), repair)
            map_path = core._plain(saved['map']['path'], store.base)
            with map_path.open('rb') as stream:
                need(HEADER.size <= saved['map']['bytes'] <= MAX_BYTES, repair)
                raw = stream.read(saved['map']['bytes'] + 1)
            need(len(raw) == saved['map']['bytes'] and sha(raw) == saved['map']['sha256'], repair)
            header = HEADER.unpack_from(raw)
            need(header[0] == b'TQMAP002' and header[1:4] == tuple(map(int, source['texture_version'].split('.'))) and header[4].hex() == expected['source_sha256'], repair)
            need(core._load(pointer) == saved, repair)
            return store.migrate_native_mask(saved, raw, index)
        except (OSError, ValueError, KeyError, TypeError) as error:
            raise ValueError(repair) from error


def prepare_graphics(game, source_fetch, choices, store, graphics, upgrade, *,
                     minimum, binding, in_use, auto_install=False, upgrading=False, components=None,
                     report=lambda _: None, overall=lambda *_: None, pause=None):
    ensure_closed()
    check_pause(pause)
    if graphics.status(game).get('installed_newer_app'):
        raise ValueError('This hook belongs to a newer TextureQuest app. It was left unchanged.')
    changed_components = False
    if components is not None:
        from texturequest_components import normalize
        components = normalize(components)
        current = graphics.status(game)
        changed_components = bool(current.get('installed') and normalize(current.get('components')) != components)
    migrate = upgrading or upgrade.needed(game) or changed_components
    snapshot = upgrade.snapshot(game) if migrate else None
    report('Checking the texture release. Your installed hook stays in place.')
    overall('Checking the texture release', 0, 0, 0, 0)
    source = source_fetch(pause=pause, minimum=minimum)
    report('Reading the texture list and checking saved progress.')
    overall('Reading catalog', 0, 0, 0, 0)
    prepared = _saved_runtime_refresh(game, source, choices, store, upgrade.state, in_use, pause) if upgrading else None
    # On first install write directly into the final format. An older reader
    # must be replaced before any of its verified cache files can be retired.
    def can_compact():
        return bool(source.get('material_chunks')) and graphics.compact_cache_ready() is True
    if prepared is None:
        options = {}
        if can_compact():
            options['compact_cache'] = True
        if options.get('compact_cache') and not upgrading:
            from texturequest_version import APP_VERSION
            from texturequest_latest import version_number
            status = graphics.status(game)
            # Only the compatible, installed reader can retire legacy DDS
            # copies of maps outside the compact index on an explicit repair.
            if (status.get('installed') and status.get('installed_app_version') == APP_VERSION
                    and version_number(APP_VERSION) >= version_number('1.13.31')
                    and not status.get('refresh_required') and not status.get('active_sessions')):
                options['compact_existing'] = True
        prepared = store.prepare(source, game, choices, pause=pause, progress=report,
                                 overall=overall, in_use=in_use, **options)
    else:
        report('Reusing saved texture matches for this app refresh; game coverage has not been rescanned. Use Verify / Update textures for a fresh match.')
    check_pause(pause)
    report('Checking saved texture preparation before changing the installed hook…')
    overall('Verifying replacement textures', 0, 0, 0, 0)
    with core._lock(upgrade.state / 'operation.lock'), core._lock(upgrade.state / 'sideload/helper-owner.lock'):
        ensure_closed()
        if in_use():
            raise ValueError('Close EQ2 and the old loader before preparing texture updates. The hook was kept.')
        store.verify_for_install(prepared)
        if prepared.get('distribution') != 'generated-channels-only' or core._load(upgrade.state / 'dds-prepared.json') != prepared:
            raise ValueError('Replacement preparation changed. The installed hook was kept.')
        check_pause(pause)
    # No pause checkpoint between retirement and the new installation: finish
    # this short normal handoff, then honor cancellation during optional cleanup.
    if components is not None and (components['dlss'] or components['effects']):
        # Optional payload/settings refusal must leave the existing hook intact.
        graphics.preflight_components(game, components)
    overall('Applying textures', 0, 0, 0, 0)
    if migrate:
        upgrade.before(game, report, snapshot=snapshot, pause=pause)
    else:
        if graphics.status(game).get('installed_newer_app'):
            raise ValueError('This hook belongs to a newer TextureQuest app. It was left unchanged.')
        check_pause(pause)
    if migrate or (auto_install and not graphics.status(game).get('installed')):
        # install performs its own activation under its normal ownership locks.
        # Always enter that admission after retirement: a concurrent installation
        # must refuse there, not be silently adopted or have its map redirected.
        graphics.install(game, prepared, progress=report, shortcut=binding,
                         **({} if components is None else dict(components=components)))
        upgrade.complete(game, prepared, report, pause=pause)
    else:
        graphics.activate_prepared(game, prepared)
    # The map and its source digests are identical for both representations.
    # Mixed files stay readable if the player pauses after the hook handoff.
    if prepared.get('compact_cache') != 1 and can_compact():
        prepared = store.compact_saved(prepared, in_use=in_use, pause=pause,
                                       overall=overall, progress=report)
    return source, prepared
