"""Offline conversion, interruption, and recovery against actual cache and file custody."""
from contextlib import ExitStack
from pathlib import Path
import copy
import hashlib
import sys
import tempfile
import unittest
from unittest.mock import patch

APP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP/'src'))
import texturequest_channels as channels
import texturequest_compact as codec
import texturequest_compact_store as storage
import texturequest_map_cache as legacy
from texturequest_dds_source import DDSStore
from texturequest_release import Paused
from texture_swapper import core
from test_channels import fixture
from test_compact_codec import color, obj
from test_material_1k import sample


class Storage(unittest.TestCase):
    def setUp(self):
        (APP/'build').mkdir(exist_ok=True)
        tmp = tempfile.TemporaryDirectory(dir=APP/'build')
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.store = channels.ChannelStore(self.root/'data')
        self.folder = self.store.objects/'dds'
        self.pointer = self.store.state_dir/'dds-prepared.json'
        self.guard = ExitStack()
        self.addCleanup(self.guard.close)
        self.guard.enter_context(patch('texturequest_processes.ensure_closed'))

    def setup_channels(self):
        self.game,self.source,_,examples,self.choices,self.opener,self.requests = fixture(self.root, (4,4,4))
        self.samples = {hashlib.sha256(e[1]).hexdigest():e[1] for e in examples}
        self.eligible = set(list(self.samples)[:2])

        # Tiny channel fixtures have no public catalog entry. Substitute their
        # codec only. Test native storage separately with a genuine encoded frame.
        def encode(raw, row):
            if raw!=self.samples[row['sha256']]:
                raise ValueError('unexpected DDS')
            return codec.MAGIC+b'\x02'+hashlib.sha256(raw).digest()

        def decode(frame, row):
            raw = self.samples[row['sha256']]
            if frame!=encode(raw,row):
                raise ValueError('bad frame')
            return raw
        self.guard.enter_context(patch.object(codec,'eligible',lambda r:r['sha256'] in self.eligible))
        self.guard.enter_context(patch.object(codec,'encode',encode))
        self.guard.enter_context(patch.object(codec,'decode',decode))

    def prepare(self, **kwargs):
        return self.store.prepare(self.source,self.game,self.choices,opener=self.opener,**kwargs)

    def assert_repaired(self, saved):
        repaired=self.prepare(compact_cache=True)
        self.store.verify(repaired,full=True)
        self.assertEqual(core._load(self.pointer),repaired)
        for field in set(saved) - {'record_sha256','updated_at'}:
            self.assertEqual(repaired[field],saved[field])

    def test_fresh_compacts_before_download_retirement_and_reuses_without_conversion(self):
        self.setup_channels()
        saved = self.prepare(compact_cache=True)
        self.assertEqual(saved['compact_cache'],1)
        self.assertEqual(saved['compact_count'],2)
        self.assertEqual(saved['packed_count'],2)
        self.assertEqual(saved['stored_bytes'],sum(p.stat().st_size for p in self.folder.iterdir()))
        self.assertEqual({r['sha256'] for r in self.store.object_rows(saved)},set(self.samples))
        self.assertEqual(len(list(self.folder.glob('*.tqc'))),2)
        self.assertEqual(len(list(self.folder.glob('*.dds'))),1)
        self.assertEqual(sum(url.endswith('.zip') for url in self.requests),1)
        self.requests.clear()
        with patch.object(codec,'encode',side_effect=AssertionError('repeated encoding')), \
             patch.object(codec,'decode',side_effect=AssertionError('repeated decoding')):
            same = self.prepare()
            self.assertEqual(same['compact_count'],2)
            self.assertEqual(saved['stored_bytes'],same['stored_bytes'])
        self.assertFalse(self.requests)
        DDSStore(self.store.state_dir).verify(same)
        self.assertEqual(saved['objects'],same['objects'])
        self.assertEqual(saved['map'],same['map'])

    def test_migration_does_not_enumerate_stock_or_change_map_and_fast_refresh_is_bounded(self):
        self.setup_channels()
        original = self.prepare()
        with patch.object(channels,'read_sources',side_effect=AssertionError('source census')), \
             patch.object(channels.loose_map,'build',side_effect=AssertionError('map rebuild')):
            after = self.store.compact_saved(original)
            self.assertEqual(self.store.compact_saved(after),after)
        self.assertEqual(after['map'],original['map'])
        self.assertEqual(after['objects'],original['objects'])
        self.assertEqual(after['coverage'],original['coverage'])
        self.assertEqual(core._load(self.pointer),after)
        self.assertEqual(self.store.saved(),after)
        base = DDSStore(self.store.state_dir)
        with patch.object(storage,'verify',side_effect=AssertionError('per-object I/O')), \
             patch.object(codec,'decode',side_effect=AssertionError('per-object decode')):
            base.verify_for_install(after)
        damaged=copy.deepcopy(after)
        damaged['stored_bytes']+=1
        core._save(self.pointer,damaged)
        with self.assertRaises(ValueError):
            base.verify_for_install(damaged)

    def test_resume_after_pointer_commit_failure(self):
        self.setup_channels()
        original = self.prepare()
        prior=self.pointer.read_bytes()
        with patch.object(self.store,'_commit',side_effect=OSError('disk full')), self.assertRaises(OSError):
            self.store.compact_saved(original)
        self.assertEqual(self.pointer.read_bytes(),prior)
        self.assertEqual(len(list(self.folder.glob('*.tqc'))),2)
        self.store.verify(original)
        self.requests.clear()
        with patch.object(codec,'encode',side_effect=AssertionError('repeated work')):
            after=self.store.compact_saved(original)
        self.assertEqual(after['compact_count'],2)
        self.assertFalse(self.requests)

    def test_corrupt_compact_never_retires_good_source(self):
        self.setup_channels()
        original=self.prepare()
        key=next(iter(self.eligible))
        old=self.folder/(key+'.dds')
        new=old.with_suffix('.tqc')
        new.write_bytes(codec.MAGIC+b'invalid frame')
        with self.assertRaises(ValueError):
            self.store.compact_saved(original)
        with self.assertRaisesRegex(ValueError, key + r'\.tqc aside'):
            self.prepare(compact_cache=True)
        self.assertEqual(new.read_bytes(), codec.MAGIC+b'invalid frame')
        self.assertFalse(list(self.folder.glob('*.damaged')))
        self.assertEqual(old.read_bytes(),self.samples[key])
        self.assertEqual(core._load(self.pointer),original)
        self.assertFalse(list(self.folder.glob('*.tmp')))

    def test_interrupted_both_files_and_missing_object_repair(self):
        self.setup_channels()
        original=self.prepare()
        key=next(iter(self.eligible))
        old=self.folder/(key+'.dds')
        new=old.with_suffix('.tqc')
        new.write_bytes(codec.encode(old.read_bytes(), {'sha256':key}))
        self.prepare()
        self.assertTrue(old.exists())
        updated=self.prepare(compact_cache=True)
        self.assertEqual(updated['map'],original['map'])
        self.assertFalse(old.exists())
        frame=new.read_bytes()
        new.write_bytes(frame[:-1]+bytes([frame[-1]^1]))
        with self.assertRaises(ValueError):
            self.store.verify(updated,full=True)
        new.unlink()
        self.requests.clear()
        repaired=self.prepare(compact_cache=True)
        self.assertEqual(sum(url.endswith('.zip') for url in self.requests),1)
        self.assertEqual(frame,new.read_bytes())
        self.assertEqual(repaired['stored_bytes'],updated['stored_bytes'])

    def test_repair_owned_frame_from_channels_or_verified_legacy(self):
        self.setup_channels()
        saved=self.prepare(compact_cache=True)
        key=next(iter(self.eligible))
        target=self.folder/(key+'.tqc')
        expected=target.read_bytes()
        damaged=expected[:-1]+bytes([expected[-1]^1])
        target.write_bytes(damaged)
        self.requests.clear()
        with self.assertRaises(ValueError):
            self.store.verify(saved,full=True)
        self.assert_repaired(saved)
        self.assertEqual(sum(url.endswith('.zip') for url in self.requests),1)
        self.assertEqual(target.read_bytes(),expected)
        self.assertEqual([f.read_bytes() for f in self.folder.glob('*.damaged')],[damaged])

        old=target.with_suffix('.dds')
        old.write_bytes(self.samples[key])
        target.write_bytes(b'')
        self.requests.clear()
        self.assert_repaired(saved)
        self.assertFalse(self.requests)
        self.assertFalse(old.exists())
        self.assertEqual(target.read_bytes(),expected)
        self.assertCountEqual([f.read_bytes() for f in self.folder.glob('*.damaged')],[damaged,b''])
        self.store.verify(saved,full=True)

    def test_repair_rechecks_identity_and_pause_can_resume_after_preservation(self):
        self.setup_channels()
        saved=self.prepare(compact_cache=True)
        key=next(iter(self.eligible))
        target=self.folder/(key+'.tqc')
        expected=target.read_bytes()
        target.write_bytes(b'damaged')
        preserve=storage.preserve_damaged
        def swap(*args):
            different=self.folder/'different'
            different.write_bytes(b'unknown')
            different.replace(target)
            return preserve(*args)
        with patch.object(storage,'preserve_damaged',side_effect=swap), self.assertRaises(ValueError):
            self.prepare(compact_cache=True)
        self.assertEqual(target.read_bytes(),b'unknown')
        self.assertFalse(list(self.folder.glob('*.damaged')))
        target.write_bytes(b'damaged')
        with self.assertRaises(Paused):
            self.prepare(compact_cache=True,pause=lambda:any(self.folder.glob('*.damaged')))
        self.assertFalse(target.exists())
        self.assertEqual(core._load(self.pointer),saved)
        self.assertEqual([f.read_bytes() for f in self.folder.glob('*.damaged')],[b'damaged'])
        self.assert_repaired(saved)
        self.assertEqual(target.read_bytes(),expected)

    def test_broken_inventory_cannot_authorize_recovery(self):
        self.setup_channels()
        saved=self.prepare(compact_cache=True)
        target=self.folder/(next(iter(self.eligible))+'.tqc')
        target.write_bytes(b'unknown')
        saved['stored_bytes']+=1
        core._save(self.pointer,saved)
        self.requests.clear()
        with self.assertRaises(ValueError):
            self.prepare(compact_cache=True)
        self.assertFalse(self.requests)
        self.assertFalse(list(self.folder.glob('*.damaged')))
        self.assertEqual(target.read_bytes(),b'unknown')

    def test_pause_before_retirement_and_in_use_lockout(self):
        self.setup_channels()
        original=self.prepare()
        with self.assertRaises(ValueError):
            self.store.compact_saved(original,in_use=lambda:True)
        self.assertFalse(list(self.folder.glob('*.tqc')))
        with self.assertRaises(Paused):
            self.store.compact_saved(original,pause=lambda:any(self.folder.glob('*.tqc')))
        self.assertEqual(len(list(self.folder.glob('*.dds'))),3)
        self.assertEqual(core._load(self.pointer),original)
        self.assertEqual(self.store.compact_saved(original)['compact_count'],2)

    def test_real_zstd_readback_then_retire(self):
        self.folder.mkdir(parents=True)
        raw,entry=color(3)
        row=obj(entry)
        path=self.folder/(row['sha256']+'.dds')
        path.write_bytes(raw)
        pins={}
        with patch.object(codec,'_lookup',return_value=entry):
            with storage.Workers(self.folder,{},pins,None) as worker:
                worker.submit(path,row)
            self.assertFalse(path.exists())
            target=path.with_suffix('.tqc')
            self.assertEqual(codec.decode(target.read_bytes(),row),raw)
            self.assertEqual(pins[row['sha256']]['bytes'],target.stat().st_size)
            storage.verify(target,row,full=True,known=pins[row['sha256']])

    def test_legacy_tqz_with_or_without_raw_copy(self):
        self.folder.mkdir(parents=True)
        for kind in ('normal','gloss'):
            recipe,_,_,raw=sample(kind)
            key=recipe['object_sha256']
            row=dict(sha256=key,bytes=len(raw))
            path=self.folder/(key+'.dds')
            if kind=='normal':
                path.write_bytes(raw)
            old=path.with_suffix('.tqz')
            old.write_bytes(legacy.encode(raw,kind=='gloss'))
            pins={}
            with patch.object(codec,'encode',return_value=codec.MAGIC+b'fixture') as encode, \
                 patch.object(codec,'decode',return_value=raw):
                with storage.Workers(self.folder,{},pins,None) as worker:
                    worker.submit(path,row)
                encode.assert_called_once_with(raw,row)
            self.assertFalse(path.exists())
            self.assertFalse(old.exists())
            self.assertTrue(path.with_suffix('.tqc').is_file())
            self.assertEqual(pins[key]['format'],'tqc')
