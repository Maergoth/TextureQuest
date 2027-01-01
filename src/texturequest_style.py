"""Presentation helpers for the launcher. All assets are local, also in a frozen build."""
from pathlib import Path
import tkinter as tk

from PIL import Image, ImageTk

BG, PANEL, INK, MUTED = "#101921", "#16232b", "#f1eadb", "#b3c2c6"
GREEN, DARK, GOLD, LINE = "#7fdfc4", "#092e2b", "#edc887", "#415059"
BUTTON, HOVER, ERROR = "#243741", "#34515c", "#ffac93"
BRASS = "#977245"


class Masthead(tk.Canvas):
    def __init__(self, parent):
        super().__init__(parent, height=1, width=1, bg=BG, highlightthickness=0, borderwidth=0)
        self.pending = None
        try:
            with Image.open(Path(__file__).parent / 'assets' / 'texturequest-banner.png') as image:
                self.original = image.convert("RGB")
        except OSError:
            self.original = None
        self.bind("<Configure>", self.schedule)
        self.bind("<Destroy>", self.cancel)

    def cancel(self, _event):
        if self.pending:
            self.after_cancel(self.pending)
            self.pending = None

    def schedule(self, event):
        self.cancel(event)
        self.pending = self.after(35, self.render)

    def render(self):
        self.pending = None
        w, h = self.winfo_width(), self.winfo_height()
        self.delete("all")
        if self.original is None:
            self.create_text(w//2, h//2, text="TextureQuest", font=("Georgia", 26, "bold"), fill=GOLD)
            return
        # Keep the complete wordmark when the window is short, and avoid stretching
        # the painting. Let the side margins pick up the dark panel colour.
        width = min(w, max(1, int(h*5.8)))
        height = round(width * self.original.height / self.original.width)
        self.photo = ImageTk.PhotoImage(self.original.resize((width, height), Image.Resampling.LANCZOS), master=self)
        self.create_image(w//2, h//2, image=self.photo)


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
    b = tk.Button(rim, command=command, fg="#fff5d5", activeforeground="white",
                  bg=DARK, activebackground="#225d53", disabledforeground="#bbc7c7",
                  font=("Georgia", 13, "bold"), relief="flat", borderwidth=0, highlightthickness=1,
                  highlightbackground=DARK, highlightcolor=GOLD, cursor="hand2",
                  compound="center", padx=0, pady=0)
    b.pack()
    b.quest_primary = True
    w, h = round(252*scale), round(53*scale)
    def plate(top, bottom):
        image = tk.PhotoImage(master=b, width=w, height=h)
        for y in range(h):
            c = '#%02x%02x%02x' % tuple(round(a + (z-a)*y/h) for a,z in zip(top,bottom))
            image.put(c, to=(0, y, w, y+1))
        for x in (0,w-1):
            for y in (0,h-1):
                for k in range(10):
                    xx = k if x == 0 else w-k-1
                    yy = 9-k if y == 0 else h-10+k
                    image.put(GOLD, (xx, yy))
        return image
    b.normal = plate((31,112,92),(12,66,60))
    b.hot = plate((43,139,112),(16,83,73))
    b.inactive = plate((44,64,72),(29,44,51))
    b.configure(image=b.normal)
    b.bind("<Enter>", lambda _: b.configure(image=b.hot) if b['state']=='normal' else None)
    b.bind("<Leave>", lambda _: b.configure(image=b.normal) if b['state']=='normal' else None)
    return rim, b

