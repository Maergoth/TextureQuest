"""Travelling glints on the painted harbour. All coordinates are banner pixels."""
import math

import numpy as np
from PIL import Image, ImageFilter


class Water:
    """Animate reflected light without translating the painted surface or its shoreline."""

    _box = (590, 620, 1740, 724)

    def __init__(self, image):
        patch = image.crop(self._box)
        base = np.asarray(patch, dtype=np.float32)
        left, top, right, bottom = self._box
        x = np.arange(left, right, dtype=np.float32)[None, :]
        y = np.arange(top, bottom, dtype=np.float32)[:, None]

        # Follow the quays on either side of the distant channel. Feather the
        # banks and the two silhouettes so no light reaches masonry or cloth.
        coast = np.interp(x, (590, 777, 785, 1016, 1049, 1052, 1150, 1289, 1294, 1476, 1480, 1740),
                             (650, 650, 637, 631, 631, 622, 624, 634, 639, 639, 649, 649))
        shore = np.clip((y - coast) / 14, 0, 1).astype(np.float32)
        shore *= np.clip((x - 590 - .65 * (y - 641)) / 40, 0, 1)
        shore *= np.clip((1734 - x - np.maximum(0, y - 662) * 1.6) / 32, 0, 1)
        # Local colour carries the firelight and cool sky into the wave crests.
        # Preserve the fine brushwork, including individual flecks of gold.
        glow = np.asarray(patch.filter(ImageFilter.GaussianBlur(5)), dtype=np.float32)
        light = (glow * .34 + base * .11) * shore[:, :, None]
        # Contiguous colour planes let each channel reuse the single wave field.
        self._light = np.ascontiguousarray(light.transpose(2, 0, 1))
        self._base = np.ascontiguousarray(base.transpose(2, 0, 1))
        self._base += .5  # Round to the nearest byte after adding the reflections.

        # Perspective compresses the wavelengths at the far end of the harbour.
        # Shorter waves oscillate faster. Integer cycles close the eight-second
        # loop exactly. Cache the spatial terms of sin(k·p - wt) once.
        distance = y - top
        depth = distance / (1 + distance / 118)
        cross = x - 1080
        bend = 1.3 * np.sin(cross * .027 + depth * .22) + .55 * np.sin(cross * .073 - depth * .31)
        self._waves = []
        for cycles, strength, wavelength, slope in ((3, .46, 9.8, .024),
                                                     (4, .35, 5.6, -.046),
                                                     (5, .26, 3.6, .067)):
            angle = (math.tau / wavelength) * (depth + bend) + slope * cross
            self._waves.append((cycles, strength * np.sin(angle), strength * np.cos(angle)))

    def frame(self, phase):
        time = math.tau * (phase % 1.0)
        wave = np.zeros(self._base.shape[1:], dtype=np.float32)
        for cycles, sine, cosine in self._waves:
            wave += sine * math.cos(cycles * time)
            wave -= cosine * math.sin(cycles * time)
        # Sunlit facets flash a little brighter than the troughs dim.
        wave *= 1 + .42 * wave
        rgb = self._light * wave
        rgb += self._base
        np.clip(rgb, 0, 255, out=rgb)
        planes = tuple(Image.fromarray(channel) for channel in rgb.astype(np.uint8))
        return self._box[0], self._box[1], Image.merge("RGB", planes)
