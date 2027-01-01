"""Paint wind-blown strands on the 2172 by 724 launcher illustration."""
from math import tau

import numpy as np
from PIL import Image, ImageDraw


# Each lock follows a trace through the hair. The handles run from its fixed
# root towards the loose tip. Distances are in original painting pixels.
# Contours stop short of the tie, cloak, ear, circlet, face and shoulder.
_SILVER = ((83, 43, 27), (225, 164, 112), (255, 233, 187))
_COPPER = ((36, 13, 14), (159, 60, 25), (247, 134, 62))
_REGIONS = (
    (_SILVER,
     ((58, 335), (68, 311), (82, 292), (105, 274), (126, 262), (136, 275),
      (145, 284), (143, 332), (108, 331), (76, 333)),
     (((126, 264), (93, 278), (80, 305), (67, 339), 4, 6, 0.4),
      ((129, 269), (102, 286), (90, 306), (87, 338), 5, 8, 0.7),
      ((131, 275), (120, 287), (106, 313), (109, 338), 3, 6, 1.1))),
    (_SILVER,
     ((120, 171), (132, 125), (151, 95), (185, 69), (207, 63), (201, 141),
      (174, 166), (151, 171), (138, 186), (137, 208), (128, 218), (121, 200)),
     (((199, 76), (166, 94), (144, 122), (126, 164), 3, 2, 1.2),
      ((193, 111), (163, 138), (119, 151), (130, 207), 3, 3, 0.8))),
    (_COPPER,
     ((1948, 69), (1990, 40), (2040, 47), (2095, 74), (2141, 135), (2171, 211),
      (2171, 387), (2116, 392), (2052, 416), (2020, 410), (2059, 309),
      (2058, 254), (2032, 207), (1998, 172), (1973, 115), (1948, 91)),
     (((1978, 64), (2041, 59), (2112, 118), (2154, 200), 4, 6, 1.8),
      ((1967, 80), (2011, 84), (2089, 153), (2136, 209), 5, 8, 1.5),
      ((1969, 98), (2010, 181), (2073, 206), (2146, 259), 6, 9, 1.6),
      ((2064, 218), (2134, 231), (2156, 292), (2166, 357), 4, 6, 1.9),
      ((2101, 258), (2133, 336), (2098, 395), (2052, 408), 5, 7, 1.7),
      ((2080, 288), (2074, 329), (2031, 361), (2026, 399), 3, 5, 1.5))),
    (_COPPER,
     ((1868, 308), (1882, 303), (1906, 314), (1944, 322), (1958, 385),
      (1942, 427), (1915, 443), (1887, 431), (1862, 404), (1859, 357)),
     (((1882, 309), (1860, 358), (1865, 414), (1918, 434), 4, 6, 1.6),
      ((1890, 310), (1878, 372), (1888, 408), (1936, 425), 5, 6, 1.8))),
)


class Hair:
    """Small opaque patches for one periodic gust. The source never changes."""

    def __init__(self, image):
        self._regions = []
        if image.size != (2172, 724):
            return
        import cv2
        self._fill = cv2.fillPoly
        self._aa = cv2.LINE_AA
        t = np.linspace(0, 1, 40, dtype=np.float32)
        s = 1 - t
        basis = np.stack((s**3, 3*s*s*t, 3*s*t*t, t**3), axis=1)
        for palette, outline, locks in _REGIONS:
            xs, ys = zip(*outline)
            x, y = min(xs), min(ys)
            base = image.crop((x, y, max(xs)+1, max(ys)+1))
            mask = Image.new("L", base.size)
            ImageDraw.Draw(mask).polygon([(i-x, j-y) for i, j in outline], 112)
            # Blend the roots into the existing paint without a bright cap.
            yy, xx = np.ogrid[y:y+base.height, x:x+base.width]
            weight = np.asarray(mask, dtype=np.float32)
            for (rx, ry), *_ in locks:
                weight *= np.minimum(((xx-rx)**2+(yy-ry)**2)/144, 1)
            # Keep cool stone and sky visible through the queen's hair.
            if palette is _COPPER:
                red, _, blue = np.asarray(base).astype(np.int16).transpose(2, 0, 1)
                weight *= np.clip((red-blue)/32, 0, 1)
            mask = Image.fromarray(weight.astype(np.uint8))
            points, radii, amplitudes, phases = [], [], [], []
            for a, b, c, d, radius, swing, timing in locks:
                points.append(basis @ np.asarray((a, b, c, d), np.float32) - (x, y))
                radii.append(radius)
                amplitudes.append(swing)
                phases.append(timing)
            curve = np.asarray(points, np.float32)
            tangent = np.gradient(curve, axis=1)
            normal = np.stack((-tangent[..., 1], tangent[..., 0]), axis=2)
            normal /= np.maximum(np.linalg.norm(normal, axis=2, keepdims=True), 0.01)
            taper = np.asarray(radii, np.float32)[:, None] * (4*t*s)
            # Offset the shadow, body and glint across each tapered lock.
            ribbons = []
            for lo, hi in ((-.64, .56), (-.49, .26), (-.43, -.24), (.77, .88)):
                left = curve + normal * (lo*taper)[..., None]
                right = curve + normal * (hi*taper)[..., None]
                ribbons.append(np.concatenate((left, right[:, ::-1]), axis=1))
            motion = normal * (np.asarray(amplitudes, np.float32)[:, None]*t**1.5)[..., None]
            # The queen's straight, shoulder-length cut moves as one sheet.
            # Her strands follow the same small tilt, with no travelling wave.
            delay = 0.35 if palette is _COPPER else 3.9
            lag = np.asarray(phases, np.float32)[:, None] - delay*t
            self._regions.append((x, y, base, mask, palette, np.asarray(ribbons), motion, lag))

    def frame(self, phase):
        result = []
        angle = tau * (phase % 1.0)
        for x, y, base, mask, palette, ribbons, motion, lag in self._regions:
            # A travelling bend and a smaller gust at twice its frequency.
            wind = .72*np.sin(angle + lag) + .28*np.sin(2*angle + 1.7*lag)
            delta = motion * wind[..., None]
            outlines = ribbons + np.concatenate((delta, delta[:, ::-1]), axis=1)
            paths = np.rint(outlines * 16).astype(np.int32)
            pixels = np.array(base)
            for layer, colour in zip(paths, (*palette, palette[1])):
                for polygon in layer:
                    self._fill(pixels, [polygon], colour, self._aa, 4)
            result.append((x, y, Image.composite(Image.fromarray(pixels), base, mask)))
        return result
