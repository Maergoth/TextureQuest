"""Moonlight and tumbling fragments for the painted launcher banner."""
from math import cos, sin, tau

import numpy as np
from PIL import Image, ImageFilter


class Moon:
    _box = (880, 0, 1390, 251)
    # Isolated loose rocks only. The large pieces of the moon stay fixed.
    # Each rectangle has a thin margin of clear sky for measuring the matte.
    _shards = (
        (1156, 80, 1179, 105), (1251, 33, 1269, 53), (1264, 109, 1292, 136),
        (1214, 147, 1233, 169), (1152, 182, 1171, 202), (1117, 202, 1137, 221),
        (1181, 101, 1194, 116), (1183, 137, 1199, 154), (1206, 123, 1220, 140),
        (1233, 129, 1248, 143), (1296, 94, 1314, 110), (1317, 80, 1332, 94),
        (1091, 214, 1106, 228),
    )

    def __init__(self, image):
        self._back = image.crop(self._box)
        self._rocks = []
        for i, (x, y, right, bottom) in enumerate(self._shards):
            rock = image.crop((x, y, right, bottom))
            rgb = np.asarray(rock, dtype=np.float32)
            sky = np.median(np.vstack((rgb[0], rgb[-1], rgb[:, 0], rgb[:, -1])), axis=0)
            # The rocks are warm against a blue sky. Unmix the sky colour
            # at the edges, then rotate in premultiplied alpha to avoid halos.
            alpha = np.clip((rgb[:, :, 0] - sky[0] - 15) / 21, 0, 1)
            alpha[[0, -1], :] = 0
            alpha[:, [0, -1]] = 0
            colour = np.clip(rgb - sky * (1 - alpha[:, :, None]), 0, 255 * alpha[:, :, None])
            data = np.dstack((colour, 255 * alpha)).astype(np.uint8)
            sprite = Image.frombytes("RGBa", rock.size, data.tobytes())
            origin = x - self._box[0], y - self._box[1]
            self._back.paste(tuple(map(int, sky)), origin, Image.fromarray((alpha > 0).astype(np.uint8) * 255))
            half = int(np.ceil(np.hypot(*rock.size) / 2))
            dest = origin[0] + round(rock.width / 2) - half, origin[1] + round(rock.height / 2) - half
            self._rocks.append((sprite, half, dest, .27 + .11 * (i % 4), 2.4 * i))

        # Trace only the hot fracture. The warm colour key excludes the cool
        # stone, and the two blur radii give the core a diffuse falloff.
        region = self._back.crop((26, 90, 225, 225))
        rgb = np.asarray(region, dtype=np.float32)
        x = np.arange(906, 1105)[None, :]
        y = np.arange(90, 225)[:, None]
        crack = np.interp(x, (916, 942, 980, 1006, 1027, 1051, 1071),
                             (216, 191, 176, 151, 141, 148, 172))
        distance = np.minimum(np.abs(y - crack), np.hypot(x - 1063, (y - 153) * .41))
        heat = np.clip((rgb[:, :, 0] - rgb[:, :, 2] - 45) / 108, 0, 1)
        heat *= np.clip(1 - distance / 27, 0, 1)
        heat *= np.clip((x - 915) / 10, 0, 1) * np.clip((1082 - x) / 10, 0, 1)
        seed = Image.fromarray((heat * 255).astype(np.uint8))
        narrow, wide = (np.asarray(seed.filter(ImageFilter.GaussianBlur(r)), dtype=np.float32)
                        for r in (3, 9))
        # Approximate gamma 2. Add radiance before returning to display values.
        emission = heat * 155 + narrow * .92 + wide * 1.65
        emission *= np.clip((rgb[:, :, 0] - 40) / 38, 0, 1)
        self._glow = emission[None, :, :] * np.array([155, 78, 22], dtype=np.float32)[:, None, None]
        self._linear = np.ascontiguousarray((rgb * rgb).transpose(2, 0, 1))

    def frame(self, phase):
        t = tau * (phase % 1.0)
        patch = self._back.copy()
        pulse = (.5 + .5 * sin(2 * t - .9 + .28 * sin(t))) ** 2
        rgb = self._linear + self._glow * (pulse * (.8 + .2 * cos(t)))
        np.sqrt(rgb, out=rgb)
        np.minimum(rgb, 255, out=rgb)
        patch.paste(Image.merge("RGB", tuple(Image.fromarray(c) for c in rgb.astype(np.uint8))), (26, 90))
        for index, (rock, half, dest, tilt, offset) in enumerate(self._rocks):
            # Orthographic projection of a tilted spinning face. The long
            # axis stays pinned to its own centre while the short axis recedes.
            spin = -t if index % 2 else t
            theta = spin + .36 * sin(offset + spin) + .15 * sin(offset + 2 * spin)
            scale = 1 - tilt * (.5 - .5 * cos(2 * spin + offset))
            a, b, c, d = cos(theta), sin(theta), -sin(theta) / scale, cos(theta) / scale
            transform = (a, b, rock.width / 2 - half * (a + b),
                         c, d, rock.height / 2 - half * (c + d))
            sprite = rock.transform((2 * half, 2 * half), Image.Transform.AFFINE, transform,
                                    resample=Image.Resampling.BILINEAR).convert("RGBA")
            patch.paste(sprite, dest, sprite)
        return self._box[0], self._box[1], patch
