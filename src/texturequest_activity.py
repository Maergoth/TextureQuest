"""Small, display-only snapshot shared by launcher windows during texture setup."""
import math
import os
import threading
import time
import uuid

import psutil
from texture_swapper import core

NAME = 'texture-setup-progress.json'
STAGES = ('Release', 'Texture files', 'Match EQ2', 'Finish')
# Stage, display text, work unit. A single transfer never sets the main bar.
TASKS = {
    'Checking the texture release': (0, 'Checking GitHub for texture updates', ''),
    'Reading catalog': (0, 'Checking the texture catalog', ''),
    'Checking saved textures': (1, 'Checking saved files', 'textures'),
    'Compressing saved material maps': (1, 'Compressing saved maps', 'textures'),
    'Building local textures': (1, 'Building textures', 'textures'),
    'Downloading custom channels': (1, 'Downloading missing files', 'textures'),
    'Matching game textures': (2, 'Matching game files', 'archives'),
    'Checking final files': (3, 'Verifying the saved files', 'files'),
    'Verifying replacement textures': (3, 'Checking the new texture list', ''),
    'Applying textures': (3, 'Activating textures', ''),
    'Compressing saved textures': (3, 'Compressing saved textures', 'textures'),
}


def clock(seconds):
    minutes, seconds = divmod(max(0, int(seconds)), 60)
    return f'{minutes}:{seconds:02d}'


def render(doc):
    stage, title, unit = TASKS[doc['task']]
    done, total = doc['done'], doc['total']
    percent = (100 * done / total) if total else None
    if total:
        title += f'   {done:,} / {total:,} {unit}   ·   {percent:.1f}%'
    title += '   ·   ' + clock(time.monotonic() - doc['started']) + ' elapsed'
    return stage, title, percent, doc['note']


def read(state):
    """Ignore stale, malformed, or orphaned snapshots. Never use one to authorize any work."""
    try:
        path = core._plain(state / NAME, state)
        if not path.is_file() or path.stat().st_size > 8192:
            return None
        doc = core._json(path.read_bytes())
        if (not isinstance(doc, dict) or doc['task'] not in TASKS or
                type(doc['done']) is not int or type(doc['total']) is not int or
                not 0 <= doc['done'] <= doc['total'] <= 10**9 or
                not isinstance(doc['note'], str) or len(doc['note']) > 512 or
                not isinstance(doc['id'], str) or type(doc['pid']) is not int or
                not math.isfinite(doc['started']) or not 0 <= doc['started'] <= time.monotonic() or
                psutil.Process(doc['pid']).create_time() != doc['birth']):
            return None
        return doc
    except (OSError, ValueError, KeyError, TypeError, OverflowError, psutil.Error):
        return None


class Session:
    """The caller owns upgrade.lock throughout, including snapshot removal."""
    def __init__(self, state, notify):
        self.state, self.notify = state, notify
        self.lock = threading.Lock()
        self.last_write = self.last_ui = -10
        self.doc = dict(task='Checking the texture release', note='Your installed textures remain available.',
                        started=time.monotonic(), done=0, total=0, id=uuid.uuid4().hex,
                        pid=os.getpid(), birth=psutil.Process().create_time())

    def __enter__(self):
        self.emit(True)
        return self

    def __exit__(self, *_):
        try:
            if (read(self.state) or {}).get('id') == self.doc['id']:
                core._plain(self.state / NAME, self.state).unlink()
        except (OSError, ValueError):
            pass

    def emit(self, force=False):
        now = time.monotonic()
        if force or now - self.last_ui >= .12:
            self.notify(dict(self.doc))
            self.last_ui = now
        if force or now - self.last_write >= 1:
            self.last_write = now
            try:
                core._atomic(core._plain(self.state / NAME, self.state), self.doc)
            except (OSError, ValueError):
                pass  # The in-window progress and actual installation still work.

    def note(self, text):
        with self.lock:
            self.doc['note'] = str(text)[:512]
            self.emit()

    def overall(self, message, done, total, completed, files):
        if message not in TASKS:
            self.note(message)
            return
        with self.lock:
            step = TASKS[message][0]
            prior = TASKS[self.doc['task']][0]
            if step == 1:
                # Transfer and scanning overlap. Show bytes separately so
                # each new ZIP cannot reset the texture counter.
                if message == 'Downloading custom channels' and total > 1:
                    self.doc['note'] = (f'Current download   {done / 1e6:.1f} of {total / 1e6:.1f} MB'
                                        f'   ·   {100 * done / total:.1f}%')
                elif message == 'Checking saved textures':
                    self.doc['note'] = 'Checking files on this PC. Only missing updates will download.'
                elif message == 'Compressing saved material maps':
                    self.doc['note'] = 'Saving space on this PC. Each compressed map is checked before replacing the larger file.'
                elif message == 'Building local textures':
                    self.doc['note'] = 'Combining downloaded detail with original data from your game.'
                done, total = completed, files
            elif message == 'Checking final files':
                self.doc['note'] = 'Checking the new cache before switching over.'
            elif message == 'Compressing saved textures':
                self.doc['note'] = 'Saving space on this PC. Each file is checked before the older copy is removed. You can pause and resume.'
            if step == prior and total and total == self.doc['total']:
                done = max(done, self.doc['done'])
            self.doc.update(task=message, done=done, total=total)
            self.emit(step != prior or (total and done == total))
