"""Eight-second animated painting. All drawing happens off the Tk thread."""
from math import cos, sin, tau

import cv2
import numpy as np
from PIL import Image

from texturequest_hair import Hair
from texturequest_moon import Moon
from texturequest_sky import Sky
from texturequest_water import Water


class Shoulders:
    """Project the shallow rib cage and shoulder around a fixed spine.

    The joint is behind the armour. A tiny lift and roll on inspiration
    moves the nearer pauldron more than the collar or the base of the cape.
    """
    def __init__(self, box, outline, pivot, facing):
        self.box = box
        self.facing = facing
        x, y, r, b = box
        rows, cols = np.indices((b-y, r-x), dtype=np.float32)
        mask = np.zeros(rows.shape, np.uint8)
        cv2.fillPoly(mask, [np.int32(outline) - [x, y]], 255)
        weight = cv2.GaussianBlur(mask, (23, 23), 5).astype(np.float32) / 255
        u, v = x + cols - pivot[0], y + rows - pivot[1]
        depth = 68 + 120 * np.sqrt(np.maximum(0, 1 - (u/360)**2 - (v/355)**2))
        # Pin the neck, the distant silhouette and the bottom seam of the painting.
        weight *= np.clip((y+rows-(290 if facing > 0 else 365))/120, 0, 1)
        weight *= np.clip((b-y-rows)/105, 0, 1)
        self.u, self.v = u * weight, v * weight
        self.z = depth * weight
        self.cols, self.rows = cols, rows

    def paint(self, image, angle):
        t = angle*2 + (0.0 if self.facing > 0 else 1.7)
        breath = .81*sin(t + .12*cos(angle)) - .19*cos(2*t)
        pitch, roll = .016*breath, self.facing*.0025*breath
        # Inverse orthographic projection of the weighted pitch and roll.
        dy = cv2.addWeighted(self.z, sin(pitch), self.u, -sin(roll), 0)
        mx = cv2.addWeighted(self.cols, 1., self.v, sin(roll), 0)
        my = cv2.addWeighted(self.rows, 1., dy, 1., 0)
        rgb = np.asarray(image.crop(self.box))
        projected = cv2.remap(rgb, mx, my, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT_101)
        image.paste(Image.fromarray(projected), self.box)


class Portraits:
    def __init__(self, image):
        self.lucan = Shoulders((0, 285, 588, 724),
            [(0,359),(56,341),(148,339),(167,313),(338,350),(384,416),
             (451,460),(519,519),(563,632),(572,683),(576,724),(0,724)], (296, 537), 1)
        self.antonia = Shoulders((1732, 355, 2172, 724),
            [(1758,631),(1781,580),(1856,491),(1918,462),(2009,411),(2112,403),
             (2172,407),(2172,724),(1746,724)], (1935, 567), -1)
        self.eye_box = (246, 114, 383, 171)
        y, x = np.mgrid[114:171,246:383]
        glow = np.zeros(x.shape)
        for cx, cy, w in [(281,140,15),(361,148,9)]:
            d = ((x-cx)/w)**2 + ((y-cy)/5.2)**2
            glow += np.exp(-d)*.8 + .24*np.exp(-d*.21)
        self.eyes = np.asarray(image.crop(self.eye_box), dtype=np.float32)
        self.glow = np.float32(glow[..., None]*[64,84,111])

    @staticmethod
    def eyelids(image, closure):
        # Arc samples from inner to outer canthus. The upper lid crosses
        # most of the eye and the lower lid rises slightly to meet it.
        for box, upper, lower, light in (
            ((1926,145,1972,175), [27,14,9,8,9,11,13], [27,21,21,20,18,15,13], (166,104,66)),
            ((1873,171,1899,197), [15,11,9,8,8,10,13], [20,21,21,20,18,16,13], (114,70,45))):
            skin = np.asarray(image.crop(box), dtype=np.float32)
            h, w = skin.shape[:2]
            y, x = np.mgrid[:h,:w]
            u = np.linspace(0, 1, w)
            grid = np.linspace(0, 1, len(upper))
            top, bottom = np.interp(u,grid,upper), np.interp(u,grid,lower)
            lid = top + (bottom-top)*closure
            edge = np.minimum(x, w-1-x)
            mask = (np.clip(y-top+3,0,1)*np.clip(lid+1-y,0,1)*
                    np.clip(edge/5,0,1)*min(1,closure*4))[...,None]
            shade = .52+.48*np.sin(np.pi*u)
            lashes = np.clip(np.abs(lid-y)*.68,0,1)[...,None]
            pigment = lashes*shade[None,:,None]*light + (1-lashes)*[34,19,17]
            image.paste(Image.fromarray(np.uint8(skin+(pigment-skin)*mask)), box)

    def paint(self, image, phase):
        angle = phase * tau
        self.lucan.paint(image, angle)
        self.antonia.paint(image, angle)
        glow = (.5+.5*sin(3*angle+.45*sin(angle)))**2
        image.paste(Image.fromarray(np.uint8(np.minimum(255,self.eyes+self.glow*glow))),self.eye_box)
        for seconds in (2.26, 6.88):
            dt = phase*8 - seconds
            if -.09 < dt < .16:
                self.eyelids(image, .5+.5*cos(3.14159265*dt/(.09 if dt<0 else .16)))


class Painting:
    def __init__(self, original):
        if original.size != (2172,724):
            raise ValueError("This illustration has no registered motion layers")
        self.original = original
        self.layers = (Water(original), Moon(original))
        self.groups = (Sky(original), Hair(original))
        self.portraits = Portraits(original)

    def frame(self, phase, size=None):
        phase %= 1.
        image = self.original.copy()
        for layer in self.layers:
            x, y, patch = layer.frame(phase)
            image.paste(patch,(x,y))
        for group in self.groups:
            for x, y, patch in group.frame(phase):
                image.paste(patch,(x,y))
        self.portraits.paint(image, phase)
        if size is not None and image.size != size:
            image = image.resize(size, Image.Resampling.BILINEAR)
        return image

