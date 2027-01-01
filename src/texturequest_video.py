"""Local silent launcher loop. Decode and present independently of Tk and setup."""
from collections import deque
from pathlib import Path
import struct
import threading
import time

MOVIE = Path(__file__).parent / "assets" / "texturequest-banner.mp4"
FPS = 60
FRAME_COUNT = 8 * FPS
SIZE = (2172, 724)


class Video:
    """Use the copy of FFmpeg already shipped with OpenCV for texture setup."""
    def __init__(self, path=MOVIE):
        import cv2
        self.cv = cv2
        reader = cv2.VideoCapture(str(path), cv2.CAP_FFMPEG, [cv2.CAP_PROP_N_THREADS, 2])
        if (not reader.isOpened() or reader.get(cv2.CAP_PROP_FPS) != FPS
                or reader.get(cv2.CAP_PROP_FRAME_COUNT) != FRAME_COUNT
                or (reader.get(cv2.CAP_PROP_FRAME_WIDTH), reader.get(cv2.CAP_PROP_FRAME_HEIGHT)) != SIZE):
            reader.release()
            raise ValueError("Invalid launcher video")
        self.reader = reader
        self.index = 0

    def next(self):
        if self.index == FRAME_COUNT:
            if not self.reader.set(self.cv.CAP_PROP_POS_FRAMES, 0):
                raise ValueError("Video rewind failed")
            self.index = 0
        valid, frame = self.reader.read()
        if not valid:
            raise ValueError("Frame decode failed")
        self.index += 1
        return frame

    def pixels(self, width, height):
        frame = self.next()
        # Top-down 32-bit scan lines avoid padding or a vertical memory copy.
        if (width, height) != SIZE:
            frame = self.cv.resize(frame, (width, height), interpolation=self.cv.INTER_LINEAR)
        return self.cv.cvtColor(frame, self.cv.COLOR_BGR2BGRA)

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.reader.release()


class CanvasOutput:
    """Draw only in the banner's own client area, never in a screen DC."""
    def __init__(self):
        import ctypes as c
        from ctypes import wintypes as w
        user, gdi = c.WinDLL("user32"), c.WinDLL("gdi32")
        self.acquire = user.GetDC
        self.acquire.argtypes = (w.HWND,)
        self.acquire.restype = w.HDC
        self.release = user.ReleaseDC
        self.release.argtypes = (w.HWND, w.HDC)
        self.blit = gdi.SetDIBitsToDevice
        self.blit.argtypes = (w.HDC, c.c_int, c.c_int, w.DWORD, w.DWORD, c.c_int, c.c_int,
                              w.UINT, w.UINT, c.c_void_p, c.c_char_p, w.UINT)

    def __call__(self, target, pixels):
        hwnd, x, y, width, height = target
        if not hwnd or pixels.shape != (height, width, 4) or not pixels.flags.c_contiguous:
            raise ValueError("Invalid playback surface")
        info = struct.pack("<IiiHHIIiiII", 40, width, -height, 1, 32, 0, pixels.nbytes, 0, 0, 0, 0)
        dc = self.acquire(hwnd)
        if not dc:
            raise OSError("Banner is unavailable")
        try:
            self.blit(dc, x, y, width, height, 0, 0, 0, height, pixels.ctypes.data, info, 0)
        finally:
            self.release(hwnd, dc)


class Player:
    """A bounded decode buffer hides keyframe seek time. Neither thread touches Tk."""
    def __init__(self, output=CanvasOutput):
        self.output = output
        self.condition = threading.Condition()
        self.closed = False
        self.target = None
        self.error = None
        self.presented = 0
        self.ready = deque()
        self.decoder = threading.Thread(target=self._decode, name="launcher-decode", daemon=True)
        self.thread = threading.Thread(target=self._play, name="launcher-video", daemon=True)
        self.decoder.start()
        self.thread.start()

    def show(self, target):
        with self.condition:
            if not self.closed and target != self.target:
                if target is not None and self.ready and self.ready[0].shape[:2] != (target[-1], target[-2]):
                    self.ready.clear()
                self.target = target
                self.condition.notify_all()

    def close(self):
        # Holding this lock through each blit prevents drawing into a destroyed
        # or reused handle. No lock is held during video decoding or sleeping.
        with self.condition:
            self.closed = True
            self.target = None
            self.ready.clear()
            self.condition.notify_all()
        self.thread.join(timeout=1)
        self.decoder.join(timeout=1)

    def _failed(self, exc):
        with self.condition:
            self.error = str(exc) or type(exc).__name__
            self.closed = True
            self.condition.notify_all()

    def _decode(self):
        try:
            with Video() as video:
                while True:
                    with self.condition:
                        while not self.closed and (not self.target or len(self.ready) >= 5):
                            self.condition.wait()
                        if self.closed:
                            return
                        target = self.target
                    pixels = video.pixels(*target[-2:])
                    with self.condition:
                        if self.target is target and not self.closed:
                            self.ready.append(pixels)
                            self.condition.notify_all()
        except Exception as exc:
            self._failed(exc)

    def _play(self):
        try:
            output = self.output()
            deadline = None
            while True:
                with self.condition:
                    while not self.closed and (not self.target or not self.ready):
                        if not self.target:
                            deadline = None
                        self.condition.wait()
                    if self.closed:
                        return
                    target = self.target
                    pixels = self.ready.popleft()
                    self.condition.notify_all()
                now = time.perf_counter()
                if deadline is None or now - deadline > 1 / FPS:
                    deadline = now
                if deadline > now:
                    time.sleep(deadline - now)
                with self.condition:
                    if self.target is target and not self.closed:
                        output(target, pixels)
                        self.presented += 1
                deadline += 1 / FPS
        except Exception as exc:
            self._failed(exc)

