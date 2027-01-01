"""Wind-driven locks for the 2172 by 724 painting, rendered during video export."""
from math import tau

import cv2
import numpy as np
from PIL import Image


# Root, two handles, tip, half-width, bend (radians), response lag, pigment.
# The outer locks are seen against the sky. Inner ones cast shadows on the
# underlying hair. Draw back to front, leaving the face and crown untouched.
_LUCAN = (
    ((133, 260), (88, 277), (66, 301), (44, 372), 11, .27, .5, "warm"),
    ((129, 263), (78, 285), (69, 309), (38, 364), .95, .355, .7, "lit"),
    ((132, 263), (77, 289), (68, 326), (52, 379), 17, .32, .6, "warm"),
    ((134, 265), (83, 297), (101, 309), (62, 370), 14, .30, .4, "ash"),
    ((131, 265), (81, 289), (77, 313), (53, 365), 5, .31, .8, "lit"),
    ((138, 268), (103, 296), (110, 317), (82, 370), 12, .27, .7, "ash"),
    ((134, 269), (96, 298), (103, 314), (66, 370), 6, .29, .5, "warm"),
    ((144, 272), (123, 298), (125, 321), (102, 349), 9, .29, .3, "ash"),
    ((148, 273), (134, 293), (139, 336), (120, 354), 5, .27, .5, "ash"),
    ((212, 33), (148, 58), (118, 137), (110, 202), .75, .086, .1, "lit"),
    ((154, 95), (123, 152), (108, 169), (128, 230), 2.2, .158, .5, "warm"),
    ((145, 124), (116, 163), (114, 188), (124, 231), .9, .17, .6, "lit"),
)
_ANTONIA = (
    ((1878, 92), (1829, 133), (1811, 189), (1835, 251), 1.2, .115, 1., "rim"),
    ((1872, 113), (1833, 177), (1815, 221), (1854, 294), 4, .143, .8, "copper"),
    ((1865, 140), (1817, 212), (1872, 272), (1818, 334), 1.4, .17, .6, "rim"),
    ((1853, 181), (1847, 249), (1864, 296), (1827, 359), 1.3, .185, .9, "copper"),
    ((1859, 220), (1878, 308), (1816, 314), (1837, 387), 3, .18, .8, "copper"),
    ((1862, 240), (1884, 306), (1812, 345), (1865, 417), 9, .22, .7, "chestnut"),
    ((1866, 249), (1891, 308), (1826, 361), (1872, 423), 8, .22, .5, "copper"),
    ((1872, 256), (1887, 329), (1830, 374), (1892, 435), 5, .18, .9, "rim"),
    ((1886, 293), (1864, 372), (1873, 422), (1928, 436), 11, .17, .6, "copper"),
    ((1894, 305), (1890, 353), (1885, 406), (1934, 428), 8, .16, .7, "chestnut"),
    ((1956, 51), (2040, 20), (2136, 85), (2183, 213), 1.3, .056, .6, "chestnut"),
    ((1992, 71), (2076, 98), (2158, 183), (2182, 271), 8, .13, .5, "copper"),
    ((1969, 91), (2030, 169), (2132, 162), (2175, 296), 13, .14, .6, "chestnut"),
    ((1968, 104), (2025, 181), (2129, 186), (2164, 309), 5, .13, .8, "copper"),
    ((2038, 184), (2156, 234), (2172, 329), (2144, 387), 8, .17, .6, "chestnut"),
    ((2076, 226), (2145, 288), (2127, 371), (2081, 396), 9, .18, .8, "chestnut"),
    ((2067, 243), (2102, 333), (2066, 373), (2020, 409), 8, .13, .7, "copper"),
    ((2063, 236), (2090, 318), (2047, 348), (2026, 390), 3, .115, .6, "rim"),
)

# Deep shade, body, glancing highlight. Warm light falls from the left.
_PALETTE = {
    "ash": ((37, 26, 26), (93, 81, 76), (207, 165, 126)),
    "warm": ((66, 38, 30), (155, 100, 65), (255, 215, 163)),
    "lit": ((90, 52, 37), (217, 147, 90), (255, 238, 195)),
    "chestnut": ((26, 13, 14), (56, 24, 21), (147, 59, 30)),
    "copper": ((34, 13, 15), (102, 39, 24), (213, 95, 43)),
    "rim": ((56, 23, 18), (152, 60, 26), (250, 151, 73)),
}


class _Locks:
    """Fixed-length links joined at the root with progressively softer tips."""

    def __init__(self, image, box, locks, outline):
        x, y, r, b = box
        self.origin = x, y
        self.base = np.asarray(image.crop(box))
        mask = np.zeros((b-y, r-x), np.uint8)
        cv2.fillPoly(mask, [np.int32(outline) - [x,y]], 255)
        # Keep the underlying brush texture. Where a lock parts from
        # the silhouette it has to occlude the sky and the stone beyond.
        yy, xx = np.ogrid[y:b, x:r]
        if x == 0:
            edge = np.interp(yy, [31, 72, 135, 188, 258, 267, 289, 316, 340],
                             [218, 160, 125, 116, 145, 120, 90, 67, 53])
            coverage = .54 + .34*np.clip((edge-xx)/10, 0, 1)
        else:
            edge = np.interp(yy, [34, 80, 155, 222, 284, 344, 385, 422],
                             [1976, 1875, 1840, 1831, 1855, 1851, 1853, 1878])
            coverage = .44 + .46*np.clip((edge-xx)/10, 0, 1)
        self.mask = Image.fromarray(np.uint8(cv2.GaussianBlur(mask, (5, 5), 1.1)*coverage))
        self.art = Image.fromarray(self.base)

        t = np.linspace(0, 1, 57, dtype=np.float32)
        s = 1 - t
        basis = np.stack((s**3, 3*s*s*t, 3*s*t*t, t**3), axis=1)
        guides = np.array([lock[:4] for lock in locks], np.float32) - np.float32([x, y])
        spine = basis @ guides
        self.anchor = spine[:, :1]
        links = np.diff(spine, axis=1)
        self.dx, self.dy = links.transpose(2, 0, 1)
        bend, delay = np.float32([lock[5:7] for lock in locks]).T[:, :, None]
        # Straight hair bends from the root as a unit, with more give at
        # the ends. The short ponytail reacts faster than the heavier bob.
        u = t[1:]
        self.flex = bend * (1 - np.exp(-3.2*u))
        self.lag = delay + (1.10 if x == 0 else .78)*u
        self.width = np.float32([lock[4] for lock in locks])[:, None] * (4*t*s)**1.12
        self.palettes = np.float32([_PALETTE[lock[-1]] for lock in locks])
        # Cross sections of the lock, then a few detached finer strands.
        bands = (
                (-1., 1., 0.), (-1., .77, .36), (-.92, .54, .74),
                (-.9, .17, 1.), (-.84, -.36, 1.30), (-.75, -.54, 1.77),
                (-.44, -.32, 1.53), (-.18, -.07, .66), (.03, .16, 1.33),
                (.44, .56, .95), (.79, .87, .64), (-1.21, -1.14, 1.69),
                (1.17, 1.26, .92))
        self.profile = np.float32([band[:2] for band in bands])
        self.light = np.float32([band[2] for band in bands])[None, :]
        self.fibres = np.sin(t*4 + np.arange(len(locks), dtype=np.float32)[:, None])
        # Let the ends disappear gracefully instead of producing a blunt
        # one-pixel cap when the projected cross section falls below a pixel.
        v, u = np.ogrid[-26:27,-26:27]
        self.taper = np.uint8(np.clip(1 - np.hypot(u,v)/26, 0, 1)**1.6 * 255)
        self.taper = cv2.merge([self.taper]*3)

    def paint(self, angle):
        # Two dominant gusts per loop. Smaller oscillations are delayed
        # along each lock, preserving both the root and the length of each link.
        a = 2*angle - self.lag
        gust = (.68*np.sin(a) + .29*np.sin(3*angle - 1.4*self.lag + .32)
                + .19*np.sin(5*angle - 1.8*self.lag + .7)
                + .08*np.sin(8*angle - 2.6*self.lag))
        bend = self.flex * gust
        c, s = np.cos(bend), np.sin(bend)
        links = np.stack((self.dx*c - self.dy*s, self.dx*s + self.dy*c), axis=2)
        spine = np.concatenate((self.anchor, links), axis=1).cumsum(axis=1)
        tangent = np.gradient(spine, axis=1)
        normal = np.stack((-tangent[..., 1], tangent[..., 0]), axis=2)
        normal /= np.maximum(np.linalg.norm(normal, axis=2, keepdims=True), .01)
        offset = self.profile[None, :, :, None] * self.width[:, None, None, :]
        # Fine flyaways lag the main locks, separating against the sky.
        split = self.fibres * np.sin(5*angle - self.lag[:, -1:] - .4)
        offset[:, -2:] += (self.width * .27 * split)[:, None, None, :]
        strips = spine[:, None, None] + normal[:, None, None] * offset[..., None]
        paths = np.concatenate((strips[:, :, 0], strips[:, :, 1, ::-1]), axis=2)
        paths = np.rint(paths * 16).astype(np.int32)

        dark, body, tip = self.palettes.transpose(1,0,2)[:, :, None, :]
        light = self.light * (1 + gust[:, -1:] * .082)
        rgb = (dark + (body - dark)*np.minimum(light, 1)[..., None]
               + (tip - body)*np.maximum(light-1, 0)[..., None])
        target = self.base.copy()
        tips = np.rint(spine[:, -1]).astype(np.int32)
        h, w = target.shape[:2]
        for bands, colors, (tx, ty) in zip(paths, np.rint(rgb).astype(np.uint8).tolist(), tips):
            x0, x1 = max(0, tx-26), min(w, tx+27)
            y0, y1 = max(0, ty-26), min(h, ty+27)
            visible = x1 > x0 and y1 > y0
            if visible:
                cap = target[y0:y1, x0:x1]
                under = cap.copy()
            for path, color in zip(bands, colors):
                cv2.fillPoly(target, [path], color, cv2.LINE_AA, 4)
            if visible:
                fade = self.taper[y0-ty+26:y1-ty+26, x0-tx+26:x1-tx+26]
                cv2.add(cap, cv2.multiply(cv2.subtract(under, cap, dtype=cv2.CV_16S),
                                         fade, scale=1/255, dtype=cv2.CV_16S),
                        dst=cap, dtype=cv2.CV_8U)
        # Feather just the new strokes, never the untouched painting.
        ink = cv2.subtract(target, self.base, dtype=cv2.CV_16S)
        ink = cv2.GaussianBlur(ink, (5, 5), .79)
        result = cv2.add(self.base, ink, dtype=cv2.CV_8U)
        return (*self.origin, Image.composite(Image.fromarray(result), self.art, self.mask))


class Hair:
    """Opaque patches for the portrait painter. No changes to the artwork."""

    def __init__(self, image):
        self._regions = ()
        if image.size == (2172, 724):
            self._regions = (
                _Locks(image, (0, 20, 220, 360), _LUCAN, (
                    (0, 30), (210, 30), (156, 111), (137, 183), (138, 240),
                    (117, 259), (125, 268), (145, 280), (148, 334), (88, 332),
                    (56, 337), (22, 347), (0, 357))),
                _Locks(image, (1760, 0, 2172, 460), _ANTONIA, (
                    (1761, 0), (2172, 0), (2172, 394), (2113, 392), (2065, 411),
                    (2014, 417), (2029, 350), (2050, 308), (2047, 237),
                    (1985, 155), (1961, 111), (1936, 91), (1937, 59),
                    (1880, 97), (1860, 158), (1871, 228), (1884, 275),
                    (1904, 310), (1957, 327), (1956, 417), (1912, 445), (1761, 427))),
            )

    def frame(self, phase):
        angle = tau * (phase % 1.)
        return [region.paint(angle) for region in self._regions]
