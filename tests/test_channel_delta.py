"""Exercise real local reconstruction and track every URL for sparse texture updates."""
import copy
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from urllib.request import Request
import zipfile

from test_channels import APP, fixture
from test_direct import Response
from texture_swapper import core
import texturequest_channels as channels
import texturequest_channel_codec as codec
import texturequest_graphics_catalog as catalog
import texturequest_setup as setup


def tagged(version, name):
    return f'{channels.REPOSITORY}/releases/download/v{version}/{name}'


class TextureDelta(unittest.TestCase):
    def setUp(self):
        (APP / 'build').mkdir(exist_ok=True)
        temp = tempfile.TemporaryDirectory(dir=APP / 'build')
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.game, self.base, self.original, self.samples, self.choices, base_opener, _ = fixture(self.root, (4, 4, 4))
        self.store = channels.ChannelStore(self.root / 'data')
        self.requests = []
        self.network = {p['url']: base_opener(Request(p['url'])).getvalue()
                        for p in [self.base['index'], *self.base['chunks']]}
        self.anchor = patch.dict(channels.delta.KNOWN_BASES, {'1.3.0': core._digest(self.base)})
        self.anchor.start()
        self.addCleanup(self.anchor.stop)
        self.a = self.repair(0, '1.3.1')
        self.b = self.repair(1, '1.3.2')

    def repair(self, ordinal, version):
        _, original_target, _, _, old = self.samples[ordinal]
        row = copy.deepcopy(old)
        layout, pixels, tail = catalog.decode_dds(original_target)
        new_pixels = bytearray(pixels)
        new_pixels[::4] = bytes(value ^ 7 for value in new_pixels[::4])
        pixels = bytes(new_pixels)
        target = original_target[:128] + pixels + tail
        row['object_sha256'] = codec.sha(target)
        row['target'].update(fingerprint=catalog.fingerprint(layout, pixels), mip_sha256=codec.sha(pixels))
        payload = codec.extract(layout, pixels)
        ph = codec.sha(payload)
        entry = 'channels/' + ph + '.tqc'
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, 'w') as archive:
            info = zipfile.ZipInfo(entry)
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            archive.writestr(info, payload)
        raw = buffer.getvalue()
        name = f'channels-{ordinal + 2:03d}-{codec.sha(raw)[:12]}.zip'
        pin = dict(name=name, bytes=len(raw), sha256=codec.sha(raw), url=tagged(version, name), objects=1)
        self.network[pin['url']] = raw
        row['payload'] = dict(chunk=name, entry=entry, bytes=len(payload), sha256=ph)
        return dict(previous_object_sha256=old['object_sha256'], recipe=row), pin, target

    def release(self, version, *repairs):
        current, inherited = [], []
        for _, chunk, _ in repairs:
            (current if chunk['url'] == tagged(version, chunk['name']) else inherited).append(chunk)
        doc = dict(schema='texturequest-generated-channels-delta-index-v1', texture_version=version,
                   base_index_sha256=self.base['index']['sha256'], overrides=[r[0] for r in repairs])
        raw = json.dumps(doc).encode()
        pin = dict(name='channel-index.json', sha256=codec.sha(raw), bytes=len(raw), url=tagged(version, 'channel-index.json'))
        self.network[pin['url']] = raw
        full = self.base['compressed_download_bytes'] + sum(r[1]['bytes'] for r in repairs)
        return dict(self.base, format=channels.delta.FORMAT, texture_version=version,
                    index=pin, chunks=current, inherited_chunks=inherited, base=self.base,
                    full_download_bytes=full, compressed_download_bytes=sum(p['bytes'] for p in current))

    def opener(self, req, **kwargs):
        self.requests.append(req.full_url)
        raw = self.network[req.full_url]
        offset = int(req.headers.get('Range', 'bytes=0-').split('=')[1].split('-')[0])
        return Response(raw, start=offset, status=206 if offset else 200)

    def prepare(self, source):
        self.requests.clear()
        return self.store.prepare(source, self.game, self.choices, opener=self.opener)

    def test_warm_partial_cache_and_skipped_release(self):
        self.prepare(self.base)
        source = self.release('1.3.2', self.a, self.b)
        ready = self.prepare(source)
        self.assertCountEqual(self.requests, [source['index']['url'], self.a[1]['url'], self.b[1]['url']])
        self.assertEqual(ready['coverage']['mapped_groups'], 3)
        self.store.verify(ready)
        for descriptor, _, target in (self.a, self.b):
            self.assertEqual((self.store.objects / 'dds' / (descriptor['recipe']['object_sha256'] + '.dds')).read_bytes(), target)
        (self.store.objects / 'dds' / (self.b[0]['recipe']['object_sha256'] + '.dds')).unlink()
        self.prepare(source)
        self.assertEqual(self.requests, [self.b[1]['url']])
        ready = self.prepare(source)
        self.assertEqual(self.requests, [])
        with patch.object(setup, 'ensure_closed'):
            self.assertEqual(setup._saved_runtime_refresh(self.game, source, self.choices, self.store, self.store.state_dir,
                                                          lambda: False, None), ready)

    def test_cold_and_upgrading_from_a_previous_patch(self):
        v1 = self.release('1.3.1', self.a)
        self.prepare(v1)
        self.assertCountEqual(self.requests, [v1['index']['url'], self.base['index']['url'],
                                             self.base['chunks'][0]['url'], self.a[1]['url']])
        # Original ZIP still includes a superseded member. Its full exact
        # membership verifies, and only the two live base recipes are built.
        obsolete = self.store.objects / 'dds' / (self.a[0]['previous_object_sha256'] + '.dds')
        self.assertFalse(obsolete.exists())
        v2 = self.release('1.3.2', self.a, self.b)
        self.prepare(v2)
        self.assertCountEqual(self.requests, [v2['index']['url'], self.b[1]['url']])
        self.prepare(self.release('1.3.3', self.b))
        self.assertIn(self.base['chunks'][0]['url'], self.requests)
        self.assertTrue(obsolete.exists())
        self.assertNotIn(self.b[1]['url'], self.requests)

    def test_bad_override_leaves_previous_preparation_intact(self):
        self.prepare(self.base)
        pointer = self.store.state_dir / 'dds-prepared.json'
        old = pointer.read_bytes()
        for modify in (lambda r: r.update(previous_object_sha256='0' * 64),
                       lambda r: r['recipe'].update(wrap=[False, False])):
            bad = copy.deepcopy(self.a)
            modify(bad[0])
            source = self.release('1.3.2', bad)
            with self.assertRaises(ValueError):
                self.prepare(source)
            self.assertEqual(pointer.read_bytes(), old)
            self.assertFalse(any(url.endswith('.zip') for url in self.requests))
        good = self.release('1.3.2', self.a, self.b)
        changed = self.network[self.b[1]['url']]
        self.network[self.b[1]['url']] = changed[:-1] + bytes([changed[-1] ^ 1])
        with self.assertRaises(ValueError):
            self.prepare(good)
        self.assertEqual(pointer.read_bytes(), old)
        self.network[self.b[1]['url']] = changed
        self.assertEqual(self.prepare(good)['coverage']['mapped_groups'], 3)
        self.assertEqual(self.requests, [self.b[1]['url']])

    def test_anchor_and_inherited_urls_admitted_before_download(self):
        bad = copy.deepcopy(self.release('1.3.2', self.a, self.b))
        bad['base']['index']['sha256'] = '3' * 64
        with self.assertRaisesRegex(ValueError, 'base release identity'):
            self.prepare(bad)
        bad = copy.deepcopy(self.release('1.3.2', self.a, self.b))
        bad['inherited_chunks'][0]['url'] = tagged('1.3.3', self.a[1]['name'])
        with self.assertRaisesRegex(ValueError, 'inherited channel release'):
            self.prepare(bad)
        self.assertFalse(self.requests)

    def test_alias_keeps_its_original_binding_and_uses_corrected_result(self):
        original = copy.deepcopy(self.original)
        named = original['named_textures'][0]
        peer = copy.deepcopy(named)
        binding = peer['released_binding']
        binding['member'] = 'test/shared.dds'
        binding['id'] = codec.sha(('test.vpk\0' + binding['member']).encode())
        original['named_textures'].append(peer)
        original['aliases']['aliases'].append(dict(id=binding['id'], original=binding['object_sha256'],
                                                  selected=binding['object_sha256']))
        source = self.release('1.3.2', self.a)
        source['named_texture_count'] += 1
        delta = json.loads(self.network[source['index']['url']])
        choices = dict(self.choices, protected_ids=[named['recipe_id']], correction_priority={named['recipe_id']: 1})
        effective, _, _ = channels.delta.materialize(source, delta, original, choices, channels.validate_index)
        updated = effective['named_textures'][-1]
        self.assertEqual(updated['released_binding']['object_sha256'], named['runtime_target_sha256'])
        self.assertEqual(updated['runtime_target_sha256'], self.a[0]['recipe']['object_sha256'])
        wrong_choice = dict(choices, protected_ids=[binding['id']], correction_priority={binding['id']: 2})
        with self.assertRaisesRegex(ValueError, 'shared selection'):
            channels.delta.materialize(source, delta, original, wrong_choice, channels.validate_index)


if __name__ == '__main__':
    unittest.main()
