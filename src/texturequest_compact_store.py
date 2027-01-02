"""Local .tqc siblings. The release identity and active TQMAP002 never change."""
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
import hashlib
import os
import threading
import uuid

from texture_swapper import core
from texturequest_direct import DirectoryCustody, FileCustody
from texturequest_release import check_pause
import texturequest_graphics_catalog as catalog
import texturequest_compact as compact
import texturequest_map_cache as legacy


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


class Damaged(ValueError):
    """A specific existing file failed validation while held read-only."""
    def __init__(self, path, stamp):
        super().__init__(f'Invalid compact texture. Move {path} aside and run Repair textures.')
        self.stamp = stamp


def preserve_damaged(path, obj, known, stamp, pause):
    """Only called for a committed compact pin under the operation and helper locks."""
    target = core._plain(path.with_suffix('.tqc'), path.parent)
    require(known and known.get('format') == 'tqc' and target.stem == obj['sha256'],
            f'Unrecognized file. Move {target} aside and run Repair textures.')
    with DirectoryCustody(target.parent) as directories, FileCustody(target) as held:
        info = os.fstat(held.stream.fileno())
        require(catalog.stat5(info)[:4] == stamp[:4], 'Damaged texture changed during repair.')
        try:
            read_pin(held.stream, info.st_size, obj, known=known)
        except ValueError:
            check_pause(pause)
            # Keep the exact file for recovery, never overwrite a sibling.
            held.rename_new(target.with_suffix('.' + uuid.uuid4().hex + '.damaged'), directories)
            return held.path
        raise ValueError('Damaged texture changed during repair.')


def read_pin(stream, size, obj, *, fast=False, known=None):
    """Read a held compact object. A committed encoded hash can skip the decoder."""
    require(9 < size < obj['bytes'] and os.fstat(stream.fileno()).st_nlink == 1 and
            stream.read(8) == compact.MAGIC, 'Invalid compact texture file')
    if fast and known is not None:
        require(known.get('format') == 'tqc' and size == known['bytes'], 'Compact texture length changed')
        return known
    stream.seek(0)
    frame = stream.read(size + 1)
    require(len(frame) == size, 'Short compact texture read')
    pin = dict(format='tqc', bytes=size, sha256=hashlib.sha256(frame).hexdigest())
    if pin != known:
        compact.decode(frame, obj)  # Includes the reviewed decoded hash and layout.
    return pin


def verify(path, obj, *, full, known=None):
    with catalog.held(path) as (stream, identity):
        actual = read_pin(stream, identity[2], obj, fast=not full, known=None if full else known)
        if known is not None:
            require(actual == known, 'Compact texture checksum changed')


def save(path, obj, known, pause, *, convert, raw=None):
    """Caller holds directory custody during conversion. Never remove an unknown source."""
    from texturequest_dds_source import _write_new
    target = core._plain(path.with_suffix('.tqc'), path.parent)
    check_pause(pause)
    with ExitStack() as stack:
        retire = []
        if convert:
            # A pause or crash can leave a valid new file and either legacy copy.
            # Hold and check all surviving originals before retiring any of them.
            if path.exists():
                original = stack.enter_context(FileCustody(path))
                require(os.fstat(original.stream.fileno()).st_size == obj['bytes'], 'DDS length changed')
                raw = original.stream.read(obj['bytes'] + 1)
                require(len(raw)==obj['bytes'] and hashlib.sha256(raw).hexdigest()==obj['sha256'],
                        'Original DDS checksum changed')
                retire.append(original)
            if legacy.eligible(obj['bytes']):
                old = core._plain(path.with_suffix('.tqz'), path.parent)
                if old.exists():
                    packed = stack.enter_context(FileCustody(old))
                    raw = legacy.read(packed.stream, os.fstat(packed.stream.fileno()).st_size, obj)
                    retire.append(packed)
        existed = target.exists()
        if not existed:
            require(convert and raw is not None, 'Missing saved texture. Run Repair textures to rebuild it.')
            frame = compact.encode(raw, obj)
            check_pause(pause)
            _write_new(target, frame)
            known = None
        with catalog.held(target) as (stream, identity):
            # Always decode the bytes on disk before discarding a previous representation.
            try:
                pin = read_pin(stream, identity[2], obj, known=None if retire else known)
            except ValueError as error:
                if existed:
                    raise Damaged(target, identity) from error
                raise
            check_pause(pause)
            for source in retire:
                source.remove()
            return pin


class Workers:
    """A small bounded queue shares one directory lease. Only the caller updates receipts."""
    def __init__(self, folder, known, pins, pause):
        self.folder, self.known, self.pins, self.pause = folder, known, pins, pause
        self.stop = threading.Event()
        self.pending = deque()
        self.active = set()
        self.damaged = {}
        self.stack = ExitStack()

    def __enter__(self):
        self.stack.enter_context(DirectoryCustody(self.folder))
        try:
            self.pool = self.stack.enter_context(ThreadPoolExecutor(max_workers=4))
            return self
        except BaseException:
            self.stack.close()
            raise

    def __exit__(self, kind, *_):
        try:
            if kind is None:
                self.finish()
        finally:
            self.stop.set()
            for _, task, _ in self.pending:
                task.cancel()
            self.stack.close()  # Wait for in-flight writes before releasing custody and operation locks.

    def cancelled(self):
        return self.stop.is_set() or bool(self.pause and self.pause())

    def complete_one(self):
        key, task, repair = self.pending.popleft()
        try:
            self.pins[key] = task.result()
        except Damaged as error:
            if not repair:
                raise
            self.damaged[key] = error.stamp
        self.active.remove(key)

    def submit(self, path, obj, *, raw=None, repair=False):
        key = obj['sha256']
        # Bound peak memory even when the next four files are large textures.
        while len(self.pending) >= 4 or key in self.active:
            self.complete_one()
        check_pause(self.pause)
        task = self.pool.submit(save, path, obj, self.known.get(key), self.cancelled, convert=True, raw=raw)
        self.active.add(key)
        self.pending.append((key, task, repair))

    def finish(self):
        while self.pending:
            self.complete_one()
