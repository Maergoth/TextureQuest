"""Animated air and brazier light, in original banner coordinates."""
from math import cos, sin, tau

import cv2
import numpy as np
from PIL import Image


def _air(width, height, paths):
    """Two overlapping wind speeds. Each wisp follows the sky's painted contour."""
    y, x = np.indices((height // 2, width // 2), dtype=np.float32) * 2
    layers = np.zeros((4, *x.shape), np.float32)
    for i, (points, spread, strength) in enumerate(paths):
        u, v = zip(*points)
        along = (x - u[0]) / (u[-1] - u[0])
        cross = y - np.interp(x, u, v).astype(np.float32)
        cross += 2.4 * np.sin(x * .055 + i * 3.2) + 1.1 * np.sin(x * .122 + y * .08)
        # The falloff vanishes before the buildings, lettering and moon.
        envelope = np.sin(np.clip(along, 0, 1) * np.pi) ** 2
        envelope *= np.exp(-.5 * (cross / spread) ** 2) * strength
        for j, wavelength in enumerate((133, 74)):
            a = tau * (x / wavelength + i * .37) + cross * (.078 + .034 * j)
            a += .72 * np.sin(x * .075 + .12 * cross + j * 3.1)
            layers[2*j] += np.sin(a) * envelope * (1 if j == 0 else .53)
            layers[2*j+1] += np.cos(a) * envelope * (1 if j == 0 else .53)
    border = np.minimum(np.minimum(x, width - 2 - x), np.minimum(y, height - 2 - y))
    layers *= np.clip(border / 18, 0, 1)
    return layers


class _Brazier:
    """Flicker in the fire bowl and rising tongues above it, with a drifting ember."""
    def __init__(self, art, x, y, size, seed):
        self.x, self.y, self.size, self.seed = x, y, size, seed
        w, h = round(31 * size), round(55 * size)
        self.box = np.s_[y-h:y+1, x-w:x+w]
        ground = art[self.box]
        # Mask the dark crenellations and horns in front of the fires.
        r, _, b = cv2.split(ground)
        lit = np.clip((r.astype(np.float32) - 74) / 90, 0, 1)
        lit *= np.clip((r.astype(np.float32) - b - 25) / 65, 0, 1)
        rows, cols = np.indices(ground.shape[:2], dtype=np.float32)
        z, side = (h - rows) / size, (cols - w) / size
        side += z * .43
        border = np.minimum(rows, np.minimum(cols, ground.shape[1] - 1 - cols))
        self.mask = lit * np.minimum(1, z / 4) * np.minimum(1, border / 7)
        self.side, self.z = side, z
        self.halo = 24 * np.exp(-.5 * ((side / 15)**2 + (z / 25)**2))
        self.tint = np.array([[.86], [1.0], [.39]], np.float32)

    def paint(self, image, phase):
        f = phase * tau
        a = self.seed * 2.6
        wave = .58 * sin(f * 11 + a) + .29 * sin(f * 19 + 4*a) + .13 * cos(f * 29 - a)
        v = f * 9 - self.z * .21 + a
        axis = self.side - (1.5 + .09 * self.z) * np.sin(v)
        height = 30 + 6 * wave + 5 * sin(f * 7 - a)
        taper = np.clip(1 - self.z / height, 0, 1)
        flame = np.exp(-.5 * (axis / (1.6 + 6.8 * taper))**2) * np.sqrt(taper)
        side_flame = np.exp(-.5 * ((self.side - 6 - 3*np.sin(v * 2)) / 2.2)**2) * taper
        gain = (self.halo * (1.4 * wave - .72) + (94 + 48 * wave) * flame + 69 * side_flame) * self.mask
        region = image[self.box]
        cv2.add(region, cv2.transform(gain, self.tint), region, dtype=cv2.CV_8U)
        # Travel upward and to the left in the same wind as the smoke.
        for i in range(2):
            t = ((phase * 3 + .41 * i + .31 * a) % 1) * 1.55
            if t >= 1:
                continue
            sx = self.x + self.size * (i * 9 - 8 - 25 * t + 3 * sin(tau * t + a))
            sy = self.y - self.size * (17 + 48 * t)
            strength = sin(tau * .5 * t)**2
            left, top = int(sx) - 4, int(sy) - 4
            fleck = image[top:top+9, left:left+9]
            if fleck.shape[:2] != (9, 9):
                continue
            iy, ix = np.ogrid[:9, :9]
            hot = np.exp(-.5 * (((ix + left - sx) / .92)**2 + ((iy + top - sy) / 1.36)**2))
            cv2.add(fleck, (hot * strength)[:, :, None] * (215, 120, 43), fleck, dtype=cv2.CV_8U)


class Sky:
    """Render only the local regions touched by air and fire."""
    def __init__(self, image):
        self.parts = []
        def region(bounds, paths=(), color=(1., .58, .28), fires=()):
            x, y, right, bottom = bounds
            raw = np.asarray(image.crop(bounds).convert("RGB"))
            air = _air(right-x, bottom-y, paths) if paths else None
            bowls = [_Brazier(raw, u-x, v-y, scale, u) for u,v,scale in fires]
            self.parts.append((x, y, raw, air, np.array(color, np.float32)[:,None], bowls))

        region((414, 12, 880, 232), (
            ([(136, 36), (180, 68), (219, 95), (286, 163), (316, 180), (378, 166), (465, 202)], 12, 12),
            ([(124, 40), (208, 40), (276, 54), (320, 48), (388, 8)], 10, 8),
            ([(197, 143), (256, 176), (342, 202), (451, 207)], 9, 9),
            ([(104, 101), (126, 79), (159, 83), (208, 103)], 9, 7),
        ), fires=((502, 117, 1.), (553, 141, .75)))
        region((1390, 14, 1584, 242), (
            ([(0, 207), (57, 199), (104, 184), (151, 155), (194, 115)], 13, 13),
            ([(0, 142), (43, 123), (87, 95), (113, 84), (166, 10)], 12, 10),
            ([(0, 197), (69, 183), (121, 173), (190, 144)], 7, 7),
        ), color=(.94, 1., .87))
        region((435, 265, 564, 381), fires=((486, 336, .86), (542, 380, .59)))
        region((745, 408, 976, 497), fires=((807, 474, .78), (938, 495, .58)))

    def frame(self, phase):
        phase %= 1
        a = phase * tau
        result = []
        for x, y, raw, air, color, flames in self.parts:
            if air is not None:
                drift = cv2.addWeighted(air[0], cos(a), air[1], sin(a), 0)
                whorl = cv2.addWeighted(air[2], cos(2*a), air[3], sin(2*a), 0)
                light = cv2.transform(cv2.add(drift, whorl), color)
                patch = cv2.add(raw, cv2.resize(light, (raw.shape[1], raw.shape[0])), dtype=cv2.CV_8U)
            else:
                patch = raw.copy()
            for fire in flames:
                fire.paint(patch, phase)
            result.append((x, y, Image.fromarray(patch)))
        return result

