"""Presentation helpers for the launcher. All assets are local, also in a frozen build."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import sys
import time
import tkinter as tk

from PIL import Image, ImageTk

BG, PANEL, INK, MUTED = "#101921", "#16232b", "#f1eadb", "#b3c2c6"
GREEN, DARK, GOLD, LINE = "#7fdfc4", "#092e2b", "#edc887", "#415059"
BUTTON, HOVER, ERROR = "#243741", "#34515c", "#ffac93"
BRASS = "#977245"


def motion_allowed():
    if sys.platform != "win32":
        return True
    import ctypes
    enabled = ctypes.c_int()
    # SPI_GETCLIENTAREAANIMATION honours Windows' Animation effects setting.
    return bool(ctypes.windll.user32.SystemParametersInfoW(
        0x1042, 0, ctypes.byref(enabled), 0) and enabled.value)


def paint_frame(scene, original, phase, size):
    # Never pass a widget or PhotoImage into the worker.
    if scene is None:
        from texturequest_painting import Painting
        scene = Painting(original)
    return scene, scene.frame(phase, size)


class Masthead(tk.Canvas):
    def __init__(self, parent):
        super().__init__(parent, height=1, width=1, bg=BG, highlightthickness=0, borderwidth=0)
        self.pending = None
        self.worker = self.future = self.scene = None
        self.game_active = False
        self.motion = motion_allowed()
        self.elapsed = 0.
        self.last_tick = None
        try:
            with Image.open(Path(__file__).parent / 'assets' / 'texturequest-banner.png') as image:
                self.original = image.convert("RGB")
        except OSError:
            self.original = None
        self.bind("<Configure>", self.schedule)
        self.bind("<Destroy>", self.cancel)

    def stop_timer(self):
        if self.pending:
            self.after_cancel(self.pending)
            self.pending = None

    def cancel(self, _event):
        self.stop_timer()
        self.motion = False
        if self.worker is not None:
            self.worker.shutdown(wait=False, cancel_futures=True)
        self.worker = self.future = self.scene = None

    def schedule(self, event):
        self.stop_timer()
        self.pending = self.after(35, self.render)

    def render(self):
        self.pending = None
        w, h = self.winfo_width(), self.winfo_height()
        self.delete("all")
        if self.original is None:
            self.create_text(w//2, h//2, text="TextureQuest", font=("Georgia", 26, "bold"), fill=GOLD)
            return
        # Keep both portraits, Luclin and the full wordmark on shorter screens.
        # Crop the water first, then add side margins without stretching the art.
        width = min(w, max(1, int(h*4.4)))
        height = max(1, round(width * self.original.height / self.original.width))
        self.size = width, height
        self.photo = ImageTk.PhotoImage(self.original.resize(self.size, Image.Resampling.LANCZOS), master=self)
        self.item = self.create_image(w//2, max(0, (h-height)//2), anchor="n", image=self.photo)
        if self.motion:
            self.pending = self.after(350, self.tick)

    def foreground(self):
        return self.winfo_viewable() and self.tk.call("focus", "-displayof", self._w)

    def tick(self):
        self.pending = None
        if self.game_active or not self.foreground():
            self.last_tick = None
            self.pending = self.after(500, self.tick)
            return
        # One job at a time. Slow frames never queue up behind a resize or a launch.
        if self.future is not None and not self.future.done():
            self.pending = self.after(12, self.tick)
            return
        try:
            if self.future is not None:
                self.scene, frame = self.future.result()
                self.future = None
                if frame.size == self.size:
                    photo = ImageTk.PhotoImage(frame, master=self)
                    self.itemconfigure(self.item, image=photo)
                    self.photo = photo
            if self.worker is None:
                self.worker = ThreadPoolExecutor(max_workers=1, thread_name_prefix="painting")
            now = time.monotonic()
            if self.last_tick is not None:
                self.elapsed = (self.elapsed + min(now - self.last_tick, .1)) % 8.
            self.last_tick = now
            self.future = self.worker.submit(paint_frame, self.scene, self.original, self.elapsed / 8., self.size)
        except Exception:
            # Graphics dependencies or a mismatched illustration must never block Play.
            self.cancel(None)
            self.render()
            return
        self.pending = self.after(48, self.tick)


def divider(parent, row):
    rule = tk.Canvas(parent, height=9, width=1, bg=BG, highlightthickness=0)
    rule.grid(row=row, column=0, sticky="ew")

    def redraw(event):
        rule.delete('all')
        x = event.width//2
        rule.create_line(0, 4, event.width, 4, fill=BRASS)
        for dx, r in ((-14, 2), (0, 4), (14, 2)):
            cx = x + dx
            rule.create_polygon(cx-r, 4, cx, 4-r, cx+r, 4, cx, 4+r, fill=GOLD, outline=BRASS)
    rule.bind('<Configure>', redraw)


def seal(parent, size):
    c = tk.Canvas(parent, width=size, height=size, bg=PANEL, highlightthickness=0)
    r = size/2
    for f, edge, fill in ((.98, BRASS, BG), (.84, GOLD, DARK)):
        c.create_polygon(r*(1-f),r, r,r*(1-f), r*(1+f),r, r,r*(1+f), outline=edge, fill=fill)
    f, g = .48, .11
    c.create_polygon(r,r*(1-f),r*(1+g),r*(1-g),r*(1+f),r,r*(1-g),r*(1+g),
                     r,r*(1+f),r*(1+g),r*(1+g),r*(1-f),r,r*(1-g),r*(1-g),fill=GOLD)
    return c


def primary(parent, command, scale):
    """A native button retains keyboard focus, invoke, and disabled behaviour."""
    rim = tk.Frame(parent, bg=BRASS, padx=1, pady=1)
    b = tk.Button(rim, command=command, fg="#fff6de", activeforeground="white",
                  bg=BG, activebackground="#663113", disabledforeground="#bbc7c7",
                  font=("Georgia", 13, "bold"), relief="flat", borderwidth=0, highlightthickness=1,
                  highlightbackground=BG, highlightcolor=GOLD, cursor="hand2",
                  compound="center", padx=0, pady=0)
    b.pack()
    b.quest_primary = True
    w, h = round(300*scale), round(58*scale)
    def plate(top, bottom, trim):
        image = tk.PhotoImage(master=b, width=w, height=h)
        for y in range(h):
            c = '#%02x%02x%02x' % tuple(round(a + (z-a)*y/h) for a,z in zip(top,bottom))
            image.put(c, to=(0, y, w, y+1))
        # Inset trim and two diamonds echo the divider beneath the painting.
        inset, radius = round(3*scale), round(4*scale)
        for y in (inset, h-inset-1):
            image.put(trim, to=(inset, y, w-inset, y+1))
        for x in (inset, w-inset-1):
            image.put(trim, to=(x, inset, x+1, h-inset))
        for x in (round(21*scale), w-round(21*scale)-1):
            for offset in range(-radius, radius+1):
                half, y = radius-abs(offset), h//2+offset
                image.put(trim, to=(x-half, y, x+half+1, y+1))
        return image
    b.normal = plate((196, 82, 14), (127, 42, 8), "#ffb853")
    b.hot = plate((222, 105, 24), (149, 52, 8), "#ffdb89")
    b.inactive = plate((44, 64, 72), (29, 44, 51), LINE)
    b.configure(image=b.normal)
    b.bind("<Enter>", lambda _: b.configure(image=b.hot) if b['state']=='normal' else None)
    b.bind("<Leave>", lambda _: b.configure(image=b.normal) if b['state']=='normal' else None)
    return rim, b

