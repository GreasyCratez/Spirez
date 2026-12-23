#!/usr/bin/env python3
"""The Spirez face print: the flat artwork that tools/render_pedal.py lays on the 3D box, and the 2D drawing
primitives tools/make_skin.py shares with it. Writes tools/chassis/face.png (the printed top: teal sparkle paint,
one cream screen ink), face_mask.png (where the ink is) and cap_spun.png (the knobs' spun-aluminium top).

The layout follows the pedal this is modelled on (a teal box, one cream print: a cloud field under the knobs,
blackletter labels, a castle between the lower knobs). The drawing itself is ours, made here from code with fixed
seeds: our own cloud, our own city of spires and gate keep, our "Spirez" lettering and the Greasy.wtf mark. No maker
name, logo, product name or copied artwork. Positions are face_geom.py's face px.

Usage:  python tools/face_paint.py
"""
import math
import os
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import face_geom as G  # noqa: E402
import gc_mark  # noqa: E402  the Greasy.wtf mark
from face_geom import SC, PS, FACE_W, FACE_H  # noqa: E402

FONT_MED = os.path.join(HERE, "fonts", "BarlowSemiCondensed-Medium.ttf")     # OFL (Barlow)
FONT_SEMI = os.path.join(HERE, "fonts", "BarlowSemiCondensed-SemiBold.ttf")  # OFL (Barlow): the panel print
FONT_HEAVY = os.path.join(HERE, "fonts", "ArchivoBlack-Regular.ttf")         # OFL (Archivo)
FONT_BLK = os.path.join(HERE, "fonts", "PirataOne-Regular.ttf")              # OFL (Pirata One): the face's blackletter labels

PAINT = (17, 112, 142)          # the teal sparkle paint
INK = (234, 237, 214)           # the cream print
CHASSIS = os.path.join(HERE, "chassis")


def T(px, py):
    return G.face_xy(px, py)


def S(v):
    return v * SC


def font(path, size, var=None):
    f = ImageFont.truetype(path, int(round(size)))
    if var:
        f.set_variation_by_name(var)
    return f


def rgba(rgb, a=255):
    return tuple(int(v) for v in rgb) + (int(a),)


def argb(rgb, a=255):
    return "%02x%02x%02x%02x" % (a, rgb[0], rgb[1], rgb[2])


def tracked(d, xy, text, fnt, fill, track=1.0, anchor="mm"):
    """Text with letter spacing. anchor 'mm' = centred on xy, 'lm' = left, 'rm' = right."""
    widths = [d.textlength(ch, font=fnt) for ch in text]
    total = sum(widths) + track * (len(text) - 1)
    x = xy[0] - total / 2 if anchor[0] == "m" else (xy[0] - total if anchor[0] == "r" else xy[0])
    asc, desc = fnt.getmetrics()
    y = xy[1] - (asc + desc) / 2 + desc * 0.35
    for ch, w_ in zip(text, widths):
        d.text((x, y), ch, font=fnt, fill=fill)
        x += w_ + track
    return total


def down(im, w, h):
    return im.resize((w, h), Image.LANCZOS)


def smooth(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def grid(w, h):
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    return xx + 0.5, yy + 0.5


def to_img(rgb, alpha=None):
    a = np.clip(rgb, 0, 255).astype(np.uint8)
    if alpha is None:
        return Image.fromarray(a, "RGB")
    return Image.fromarray(np.dstack([a, (np.clip(alpha, 0, 1) * 255).astype(np.uint8)]), "RGBA")


def soft_blob(size, cx, cy, rx, ry, alpha, blur, colour=(0, 0, 0)):
    im = Image.new("RGBA", (size, size), rgba(colour, 0))
    ImageDraw.Draw(im).ellipse([cx - rx, cy - ry, cx + rx, cy + ry], fill=rgba(colour, alpha))
    return im.filter(ImageFilter.GaussianBlur(blur))


# ------------------------------------------------------------------------------------------------------------------
# Light: one studio set-up for every piece of hardware (key light top left)
# ------------------------------------------------------------------------------------------------------------------
def normals(hm):
    gy, gx = np.gradient(hm.astype(np.float32))
    inv = 1.0 / np.sqrt(gx * gx + gy * gy + 1.0)
    return -gx * inv, -gy * inv, inv


_ENV_X = [-1.0, -0.72, -0.45, -0.2, 0.0, 0.16, 0.30, 0.42, 0.52, 0.66, 0.82, 1.0]
_ENV_Y = [44.0, 70.0, 52.0, 118.0, 176.0, 232.0, 250.0, 120.0, 58.0, 226.0, 255.0, 150.0]
ENV_FLAT = 176.0


def env(hm):
    """What a mirror with height map hm shows of the studio (luminance 0..255; a flat mirror gives ENV_FLAT)."""
    nx, ny, nz = normals(hm)
    rx, ry = 2.0 * nz * nx, 2.0 * nz * ny
    d = -(0.47 * rx + 0.88 * ry)
    return np.interp(d, _ENV_X, _ENV_Y).astype(np.float32)


def diffuse(hm, amb=0.5):
    nx, ny, nz = normals(hm)
    lx, ly, lz = -0.42, -0.60, 0.68
    dif = np.clip(nx * lx + ny * ly + nz * lz, 0.0, None)
    return (amb + (1.0 - amb) * dif) / (amb + (1.0 - amb) * lz)


def sdf_round_box(xx, yy, x0, y0, x1, y1, r):
    cx, cy, hx, hy = (x0 + x1) / 2, (y0 + y1) / 2, (x1 - x0) / 2 - r, (y1 - y0) / 2 - r
    qx, qy = np.abs(xx - cx) - hx, np.abs(yy - cy) - hy
    return np.hypot(np.clip(qx, 0, None), np.clip(qy, 0, None)) + np.minimum(np.maximum(qx, qy), 0) - r


def sdf_hex(dx, dy, apothem, rot_deg):
    d = None
    for k in range(3):
        a = math.radians(rot_deg + 60 * k)
        v = np.abs(dx * math.cos(a) + dy * math.sin(a)) - apothem
        d = v if d is None else np.maximum(d, v)
    return d


def blur_f(a, sigma):
    rad = max(1, int(math.ceil(sigma * 3)))
    ker = np.exp(-0.5 * (np.arange(-rad, rad + 1) / sigma) ** 2).astype(np.float32)
    ker /= ker.sum()
    out = a.astype(np.float32)
    for axis in (0, 1):
        pad = [(0, 0), (0, 0)]
        pad[axis] = (rad, rad)
        src = np.pad(out, pad, mode="edge")
        acc = np.zeros_like(out)
        n = out.shape[axis]
        for i, kv in enumerate(ker):
            acc += kv * (src[i:i + n, :] if axis == 0 else src[:, i:i + n])
        out = acc
    return out


def value_noise(w, h, cell, rng):
    small = rng.random((h // cell + 3, w // cell + 3)).astype(np.float32)
    im = Image.fromarray((small * 255).astype(np.uint8), "L").resize((w + 2 * cell, h + 2 * cell), Image.BICUBIC)
    return np.asarray(im.crop((cell, cell, cell + w, cell + h)), np.float32) / 255.0


def chrome_rgb(lum):
    t = np.clip(lum / 255.0, 0, 1)[..., None]
    lo = np.array([16.0, 17.0, 22.0], np.float32)
    hi = np.array([255.0, 255.0, 255.0], np.float32)
    return lo + (hi - lo) * t ** 0.9


class Mask:
    """A 1-bit-ish print mask at PS x (255 = white ink, 0 = bare black paint), addressed in screen pixels."""

    def __init__(self, w=FACE_W, h=FACE_H):
        self.im = Image.new("L", (w * PS, h * PS), 0)
        self.d = ImageDraw.Draw(self.im)

    def text(self, xy, s, size, ink=255, track=0.6, anchor="mm", path=FONT_SEMI, var=None):
        return tracked(self.d, (xy[0] * PS, xy[1] * PS), s, font(path, size * PS, var), ink, track * PS, anchor) / PS

    def ftext(self, xy, s, size, ink=255, anchor="mm", sx=0.80, width=None, track=0.2, path=FONT_SEMI):
        """The pedal's print: a condensed gothic, drawn at size and squeezed sideways to sx (or to `width` screen
        pixels). Anchor as text(); returns the width drawn."""
        f = font(path, size * PS)
        nat = self.tlen(s, size, track, path)
        pad = int(size * PS)
        tmp = Image.new("L", (int(nat * PS) + 2 * pad, int(size * PS * 2.0)), 0)
        tracked(ImageDraw.Draw(tmp), (pad, tmp.height / 2), s, f, 255, track * PS, "lm")
        tmp = tmp.crop((pad - 2, 0, pad + int(math.ceil(nat * PS)) + 2, tmp.height))
        w = width if width else nat * sx
        tmp = tmp.resize((max(1, int(round(w * PS + 4 * w / max(nat, 1)))), tmp.height), Image.LANCZOS)
        x = xy[0] - w / 2 if anchor[0] == "m" else (xy[0] - w if anchor[0] == "r" else xy[0])
        self.paste(tmp, (x, xy[1] - tmp.height / PS / 2), ink)
        return w

    def tlen(self, s, size, track=0.6, path=FONT_SEMI, var=None):
        f = font(path, size * PS, var)
        return (sum(self.d.textlength(ch, font=f) for ch in s) + track * PS * (len(s) - 1)) / PS

    def poly(self, pts, ink=255):
        self.d.polygon([(x * PS, y * PS) for x, y in pts], fill=ink)

    def line(self, pts, width=1.5, ink=255):
        self.d.line([(x * PS, y * PS) for x, y in pts], fill=ink, width=max(1, int(round(width * PS))), joint="curve")

    def rrect(self, box, r, ink=255):
        self.d.rounded_rectangle([v * PS for v in box], radius=r * PS, fill=ink)

    def ellipse(self, box, ink=255, outline=None, width=1.0):
        if outline is None:
            self.d.ellipse([v * PS for v in box], fill=ink)
        else:
            self.d.ellipse([v * PS for v in box], outline=outline, width=max(1, int(round(width * PS))))

    def dashes(self, x0, x1, y, dash=3.2, gap=2.4, width=1.6, ink=255):
        x = x0
        while x < x1:
            self.line([(x, y), (min(x + dash, x1), y)], width, ink)
            x += dash + gap

    def vdashes(self, x, y0, y1, dash=3.2, gap=2.4, width=1.6, ink=255):
        y = y0
        while y < y1:
            self.line([(x, y), (x, min(y + dash, y1))], width, ink)
            y += dash + gap

    def paste(self, sub, xy, ink=255):
        """sub: an 'L' coverage image already at PS scale, placed at screen xy (its top left)."""
        self.im.paste(ink, (int(round(xy[0] * PS)), int(round(xy[1] * PS))), sub)


# ------------------------------------------------------------------------------------------------------------------
# Lettering
# ------------------------------------------------------------------------------------------------------------------
def squeezed(text, size, sx=0.80, path=FONT_HEAVY, track=0.0):
    """A heavy word drawn wide and squeezed sideways (the pedal's ROOT is a condensed black letter). 'L' at PS."""
    f = font(path, size * PS)
    tmp = Image.new("L", (int(len(text) * size * PS * 1.2) + 20, int(size * PS * 1.6)), 0)
    d = ImageDraw.Draw(tmp)
    tracked(d, (6, tmp.height / 2), text, f, 255, track * PS, "lm")
    bb = tmp.getbbox()
    tmp = tmp.crop(bb)
    return tmp.resize((max(1, int(tmp.width * sx)), tmp.height), Image.LANCZOS)


def rotated_word(text, size, path=FONT_SEMI, track=0.8):
    f = font(path, size * PS)
    tmp = Image.new("L", (int(len(text) * size * PS) + 20, int(size * PS * 1.6)), 0)
    d = ImageDraw.Draw(tmp)
    tracked(d, (6, tmp.height / 2), text, f, 255, track * PS, "lm")
    tmp = tmp.crop(tmp.getbbox())
    return tmp.rotate(90, expand=True)


# Our wordmark: "Spirez" in a thin hand-cut calligraphic letter (a broad nib at 32 degrees, drawn stroke by
# stroke), in the same spirit as the pedal's name and drawn from scratch. Units: x-height 1, baseline 0, y up.
def _arc(cx, cy, rx, ry, a0, a1, n=48):
    return [(cx + rx * math.cos(math.radians(a0 + (a1 - a0) * i / (n - 1))),
             cy + ry * math.sin(math.radians(a0 + (a1 - a0) * i / (n - 1)))) for i in range(n)]


def _seg(p, q, n=16):
    return [(p[0] + (q[0] - p[0]) * i / (n - 1), p[1] + (q[1] - p[1]) * i / (n - 1)) for i in range(n)]


GLYPHS = {
    # C: a tall open bowl, a ball at the top terminal, a hairline swash under the next letters
    "C": (1.30, [_arc(0.78, 0.72, 0.70, 0.76, 52, 318, 80),
                 _arc(1.12, 1.18, 0.10, 0.10, 0, 360, 24),
                 _arc(1.04, 1.27, 0.07, 0.07, 0, 360, 18),
                 _seg((1.30, 0.03), (2.6, -0.06), 30)]),
    "o": (0.92, [_arc(0.44, 0.50, 0.36, 0.50, 0, 360, 64)]),
    "r": (0.70, [_seg((0.10, 1.00), (0.10, 0.0)), _seg((-0.02, 0.94), (0.12, 1.02), 8),
                 _arc(0.40, 0.66, 0.30, 0.34, 190, 70, 30), _arc(0.52, 0.88, 0.08, 0.08, 0, 360, 16),
                 _seg((-0.04, 0.0), (0.26, 0.0), 10)]),
    "u": (0.92, [_seg((0.10, 1.0), (0.10, 0.32)), _arc(0.38, 0.32, 0.28, 0.32, 180, 360, 30),
                 _seg((0.66, 1.0), (0.66, 0.02)), _seg((0.66, 0.02), (0.80, 0.06), 6), _seg((-0.02, 0.98), (0.12, 1.02), 6)]),
    "p": (0.92, [_seg((0.10, 1.0), (0.10, -0.62)), _seg((-0.04, -0.62), (0.26, -0.62), 10),
                 _arc(0.44, 0.50, 0.34, 0.50, -150, 150, 56), _seg((-0.02, 0.94), (0.12, 1.02), 6)]),
    "t": (0.64, [_seg((0.24, 1.36), (0.24, 0.16)), _arc(0.44, 0.18, 0.20, 0.18, 180, 330, 20),
                 _seg((0.0, 0.98), (0.52, 0.98), 12)]),
    "S": (1.06, [_arc(0.50, 1.02, 0.36, 0.34, 35, 270, 60), _arc(0.50, 0.34, 0.40, 0.34, 90, -150, 64),
                 _arc(0.86, 1.16, 0.07, 0.07, 0, 360, 16), _arc(0.13, 0.20, 0.07, 0.07, 0, 360, 16)]),
    "i": (0.44, [_seg((0.12, 1.00), (0.12, 0.0)), _seg((0.0, 0.94), (0.14, 1.02), 8), _seg((-0.02, 0.0), (0.28, 0.0), 10),
                 _arc(0.13, 1.34, 0.06, 0.06, 0, 360, 16)]),
    "e": (0.90, [_seg((0.10, 0.54), (0.78, 0.54), 16), _arc(0.44, 0.50, 0.36, 0.50, 5, 318, 64)]),
    "z": (0.86, [_seg((0.06, 1.0), (0.70, 1.0), 12), _seg((0.70, 1.0), (0.06, 0.0), 20),
                 _seg((0.06, 0.0), (0.66, 0.0), 12), _arc(0.66, -0.18, 0.18, 0.18, 90, -200, 24),
                 _seg((0.0, 0.92), (0.06, 1.0), 6)]),
}


def wordmark(text, xh, nib=0.13, angle=32.0):
    """Draws text with GLYPHS at x-height xh (PS pixels). Returns an 'L' image cropped to the ink."""
    pad = xh * 1.2
    width = sum(GLYPHS[c][0] for c in text) * xh + 2 * pad + xh * 1.4
    im = Image.new("L", (int(width), int(xh * 3.4)), 0)
    d = ImageDraw.Draw(im)
    base = xh * 2.1
    a = math.radians(angle)
    major, minor = nib * xh * 0.5, nib * xh * 0.11
    ox = pad
    for c in text:
        adv, strokes = GLYPHS[c]
        for st in strokes:
            for (u, v) in st:
                x, y = ox + u * xh, base - v * xh
                # the nib: a thin ellipse at a fixed angle, stamped along the path
                pts = []
                for k in range(10):
                    t = 2 * math.pi * k / 10
                    ex, ey = major * math.cos(t), minor * math.sin(t)
                    pts.append((x + ex * math.cos(a) - ey * math.sin(a), y - ex * math.sin(a) - ey * math.cos(a)))
                d.polygon(pts, fill=255)
            # densify between samples so fast strokes stay solid
            for (u0, v0), (u1, v1) in zip(st, st[1:]):
                dist = math.hypot((u1 - u0) * xh, (v1 - v0) * xh)
                for j in range(1, int(dist / (minor * 1.2)) + 1):
                    f = j / (int(dist / (minor * 1.2)) + 1)
                    x, y = ox + (u0 + (u1 - u0) * f) * xh, base - (v0 + (v1 - v0) * f) * xh
                    d.line([(x - major * math.cos(a), y + major * math.sin(a)), (x + major * math.cos(a), y - major * math.sin(a))],
                           fill=255, width=max(1, int(round(minor * 2))))
        ox += adv * xh
    return im.crop(im.getbbox())


# ------------------------------------------------------------------------------------------------------------------
# Our art: a cloud field, and a city of spires round a gate keep
# ------------------------------------------------------------------------------------------------------------------
def TT(pts):
    return [T(x, y) for x, y in pts]


def outline(m, pts, width=4.2, closed=True):
    q = TT(pts)
    m.line(q + ([q[0], q[1]] if closed else []), S(width), 0)


def solid(m, pts, width=4.2):
    """A cream shape with a teal outline (the print's one ink, and the paint showing through as the line)."""
    m.poly(TT(pts), 255)
    outline(m, pts, width)


def cloud_path():
    """Points round the cloud field, clockwise from the top left, with the spacing of its puffs."""
    x0, y0, x1, y1, r = 64, 128, 786, 642, 92
    pts = []

    def arc(cx, cy, a0, a1, n):
        for i in range(n):
            a = math.radians(a0 + (a1 - a0) * i / n)
            pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))

    def run(xa, ya, xb, yb, n):
        for i in range(n):
            pts.append((xa + (xb - xa) * i / n, ya + (yb - ya) * i / n))

    run(x0 + r, y0, x1 - r, y0, 9)
    arc(x1 - r, y0 + r, -90, 0, 3)
    run(x1, y0 + r, x1, y1 - r, 6)
    arc(x1 - r, y1 - r, 0, 90, 3)
    run(x1 - r, y1, x0 + r, y1, 9)
    arc(x0 + r, y1 - r, 90, 180, 3)
    run(x0, y1 - r, x0, y0 + r, 6)
    arc(x0 + r, y0 + r, 180, 270, 3)
    return pts


def cloud(m, rng):
    """The cream field: a rounded body with puffs all round it, and a curl of teal line inside some of the puffs."""
    m.rrect((*T(84, 146), *T(766, 622)), S(84), 255)
    path = cloud_path()
    cx, cy = 425.0, 369.0
    curls = []
    for i, (x, y) in enumerate(path):
        rr = 40.0 + 20.0 * rng.random()
        x += (rng.random() - 0.5) * 14.0
        y += (rng.random() - 0.5) * 14.0
        a, b = T(x - rr, y - rr), T(x + rr, y + rr)
        m.ellipse((a[0], a[1], b[0], b[1]), 255)
        if i % 2 == 0:
            curls.append((x, y, rr))
    for x, y, rr in curls:                               # a curl: an arc just inside the puff's outer edge
        out = math.degrees(math.atan2(y - cy, x - cx))
        span = 70.0 + 50.0 * rng.random()
        r2 = rr - 13.0
        pts = [(x + r2 * math.cos(math.radians(out - span / 2 + span * k / 14)),
                y + r2 * math.sin(math.radians(out - span / 2 + span * k / 14))) for k in range(15)]
        outline(m, pts, 3.4, closed=False)
    # a few loose curls further in, where the field is empty
    for x, y, rr, out in ((86, 330, 28, 175), (764, 330, 28, 5),
                          (96, 560, 26, 150), (754, 560, 26, 30), (424, 300, 24, -90), (250, 330, 20, -120),
                          (600, 330, 20, -60)):
        pts = [(x + rr * math.cos(math.radians(out - 55 + 110 * k / 12)), y + rr * math.sin(math.radians(out - 55 + 110 * k / 12)))
               for k in range(13)]
        outline(m, pts, 3.2, closed=False)


def pennant(m, x, y, s=1.0, d=1):
    """A pole and a swallow-tailed flag streaming to one side."""
    m.line(TT([(x, y), (x, y - 44 * s)]), S(3.6), 0)
    w = 46 * s * d
    flag = [(x, y - 44 * s), (x + w * 0.5, y - 50 * s), (x + w, y - 40 * s), (x + w * 0.62, y - 33 * s),
            (x + w * 0.96, y - 22 * s), (x + w * 0.45, y - 27 * s), (x, y - 20 * s)]
    m.poly(TT(flag), 0)


def spire(m, cx, apex, eave, foot, w, flag=1, windows=2, hatch=7):
    """One tower: a slender cone (teal, with cream ribs), an overhanging eave, a body with slit windows."""
    rw = w * 0.80                                         # the roof's half width at the eave
    body = [(cx - w / 2, eave + 10), (cx + w / 2, eave + 10), (cx + w / 2, foot), (cx - w / 2, foot)]
    solid(m, body)
    roof = [(cx, apex), (cx + rw, eave), (cx - rw, eave)]
    m.poly(TT(roof), 0)
    for k in range(1, hatch):                             # ribs fanning down from the apex
        t = k / hatch
        bx = cx - rw + 2 * rw * t
        m.line(TT([(cx + (bx - cx) * 0.16, apex + (eave - apex) * 0.16), (bx, eave - 3)]), S(2.2), 255)
    solid(m, [(cx - rw - 6, eave), (cx + rw + 6, eave), (cx + rw, eave + 12), (cx - rw, eave + 12)], 3.4)
    for k in range(windows):
        wy = eave + 44 + k * 62
        a, b = T(cx - 5.5, wy), T(cx + 5.5, wy + 26)
        m.rrect((a[0], a[1], b[0], b[1]), S(5.5), 0)
    pennant(m, cx, apex + 4, 0.9, flag)


def merlons(m, x0, x1, y, n, h=16):
    """Battlements along a wall top: n teeth."""
    step = (x1 - x0) / (2 * n - 1)
    for k in range(n):
        xa = x0 + 2 * k * step
        solid(m, [(xa, y - h), (xa + step, y - h), (xa + step, y + 2), (xa, y + 2)], 3.6)


def bricks(m, x0, y0, x1, y1, rows, cols):
    """Mortar lines: courses, and joints that step half a brick from course to course."""
    rh = (y1 - y0) / rows
    for r in range(1, rows):
        m.line(TT([(x0, y0 + r * rh), (x1, y0 + r * rh)]), S(2.6), 0)
    cw = (x1 - x0) / cols
    for r in range(rows):
        off = 0.5 if r % 2 else 0.0
        for c in range(cols + 1):
            x = x0 + (c + off) * cw
            if x0 + 4 < x < x1 - 4:
                m.line(TT([(x, y0 + r * rh), (x, y0 + (r + 1) * rh)]), S(2.6), 0)


def castle(m):
    """Our city of spires: a curtain wall, four towers and the gate keep, standing where the cloud meets the paint."""
    base = 764
    # the curtain wall, a palisade of planks either side of the keep
    for x0, x1, top in ((176, 352, 668), (498, 674, 668)):
        solid(m, [(x0, top), (x1, top), (x1, base), (x0, base)])
        merlons(m, x0 + 4, x1 - 4, top, 6)
        n = 11
        for k in range(1, n):
            x = x0 + (x1 - x0) * k / n
            m.line(TT([(x, top + 12 + (7 if k % 2 else 0)), (x, base - 6)]), S(2.2), 0)
    # the two short outer towers, then the two tall spires between the lower knobs
    spire(m, 214, 612, 656, base, 40, flag=1, windows=1, hatch=5)
    spire(m, 636, 612, 656, base, 40, flag=-1, windows=1, hatch=5)
    spire(m, 288, 300, 462, base, 40, flag=1, windows=3)
    spire(m, 562, 300, 462, base, 40, flag=-1, windows=3)
    # the gate keep: brick, battlements, an arched gate with a portcullis
    kx0, kx1, ktop = 338, 512, 604
    solid(m, [(kx0, ktop), (kx1, ktop), (kx1, base), (kx0, base)], 4.6)
    bricks(m, kx0, ktop + 6, kx1, base, 6, 5)
    solid(m, [(kx0 - 10, ktop - 4), (kx1 + 10, ktop - 4), (kx1 + 10, ktop + 10), (kx0 - 10, ktop + 10)], 4.0)
    merlons(m, kx0 - 8, kx1 + 8, ktop - 4, 5, 22)
    gx, gw, gtop = 425, 30, 690
    arch = [(gx - gw, base - 3), (gx - gw, gtop)] + [(gx + gw * math.cos(math.radians(a)), gtop - gw * math.sin(math.radians(a)))
                                                     for a in range(180, -1, -15)] + [(gx + gw, base - 3)]
    m.poly(TT(arch), 0)
    for k in (-2, -1, 0, 1, 2):                          # the portcullis
        m.line(TT([(gx + k * 11, gtop - (gw ** 2 - (k * 11) ** 2) ** 0.5 + 3), (gx + k * 11, base - 4)]), S(2.2), 255)
    for y in (gtop + 6, gtop + 28, gtop + 50):
        m.line(TT([(gx - gw + 3, y), (gx + gw - 3, y)]), S(2.2), 255)
    m.line(TT([(170, base), (680, base)]), S(4.6), 0)    # the ground line


def tiny_spire(m, cx, base, s=1.0, flag=1):
    """A little turret on its own puff of cloud, either side of the Mode toggle."""
    for dx, r in ((-22, 11), (0, 14), (22, 11)):          # a puff of cloud under it: three bumps
        pts = [(cx + dx * s + r * s * math.cos(math.radians(a)), base + 6 - r * s * math.sin(math.radians(a)))
               for a in range(0, 181, 15)]
        outline(m, pts, 3.0, closed=False)
    solid(m, [(cx - 9 * s, base - 30 * s), (cx + 9 * s, base - 30 * s), (cx + 9 * s, base), (cx - 9 * s, base)], 3.0)
    m.poly(TT([(cx, base - 62 * s), (cx + 13 * s, base - 30 * s), (cx - 13 * s, base - 30 * s)]), 0)
    pennant(m, cx, base - 60 * s, 0.5 * s, flag)


def face_print():
    rng = np.random.default_rng(23)
    m = Mask()
    cloud(m, rng)
    castle(m)
    BIG, SMALL = 31, 28

    def label(xy, s, size, ink=0, path=FONT_BLK, track=0.5):
        m.text(T(*xy), s, size, ink, track=track, path=path)

    # the top edge: a cream arrow for each jack, the power mark
    for px, ch in zip(G.JACK_X, "RLRL"):
        x, y = T(px, 46)
        m.poly([(x - 13, y + 11), (x + 13, y + 11), (x, y - 12)], 255)
        m.text((x, y + 4.5), ch, 12.5, 0, track=0, path=FONT_SEMI)
    x, y = T(G.DC_X, 34)
    m.ellipse((x - 14, y - 4.2, x - 5.6, y + 4.2), outline=255, width=1.4)
    m.line([(x - 11.8, y), (x - 7.8, y)], 1.2, 255)
    m.line([(x - 9.8, y - 2), (x - 9.8, y + 2)], 1.2, 255)
    m.d.arc([(x - 3.2) * PS, (y - 3.6) * PS, (x + 4.0) * PS, (y + 3.6) * PS], 40, 320, fill=255, width=int(1.4 * PS))
    m.ellipse((x + 5.6, y - 4.2, x + 14, y + 4.2), outline=255, width=1.4)
    m.line([(x + 7.8, y), (x + 11.8, y)], 1.2, 255)
    m.line([(x - 5.6, y), (x - 3.6, y)], 1.2, 255)
    m.line([(x + 4.0, y), (x + 5.6, y)], 1.2, 255)
    m.text(T(G.DC_X, 56), "9V", 13, 255, track=0.3, path=FONT_SEMI)
    # Mode and its three positions
    label((G.MODE_C[0], 116), "Mode", SMALL)
    label((G.MODE_C[0], 146), "MAN  |  ENV  |  LFO", 14.5, path=FONT_SEMI, track=0.5)
    tiny_spire(m, 340, 262, 1.0, -1)
    tiny_spire(m, 510, 262, 1.0, 1)
    # the knobs' names, under each knob so the standing knob does not hide them
    label((G.LENGTH_C[0], 316), "Length", BIG)
    label((G.FREQ_C[0], 316), "Frequency", BIG)
    label((G.MIX_C[0], 546), "Mix", SMALL)
    label((G.PRESET_C[0], 546), "Preset", SMALL)
    label((G.FILTER_C[0], 546), "Filter", SMALL)
    # Preset: Live and the eight scenes round the knob
    for k, a in enumerate(G.PRESET_ANG):
        px = G.PRESET_C[0] + math.sin(math.radians(a)) * G.PRESET_RING
        py = G.PRESET_C[1] - math.cos(math.radians(a)) * G.PRESET_RING
        m.text(T(px, py), "L" if k == 0 else str(k), 16.5, 0, track=0, path=FONT_SEMI)
    # the bare paint below: the footswitches' names, our name, the maker's mark
    label((G.FS_STRETCH[0], 896), "Stretch", 23, 255)
    label((G.FS_ACTIVE[0], 896), "Activate", 23, 255)
    wm = wordmark("Spirez", S(42) * PS, nib=0.15)
    cx, cy = T(425, 822)
    m.paste(wm, (cx - wm.width / PS / 2, cy - wm.height / PS / 2), 255)
    mw = 78
    mk = gc_mark.mask(mw * PS)
    m.paste(mk, (T(425, 0)[0] - mw / 2, T(0, 916)[1] - mk.height / PS), 255)
    return m


def spun_cap(rc, xx, yy, cx, cy, bright=1.0):
    """A spun-aluminium top of radius rc at (cx, cy): a soft bow-tie of light, fine lathe rings, a centre dimple."""
    dx, dy = xx - cx, yy - cy
    r = np.hypot(dx, dy)
    ang = np.arctan2(dy, dx)
    bow = 0.5 + 0.5 * np.cos(2.0 * (ang + math.radians(40)))
    rings = max(8, int(rc / 9.0))
    ridge = 0.5 + 0.5 * np.cos(2 * math.pi * r / (rc / rings))
    lum = (150.0 + 92.0 * bow ** 1.6) * (0.93 + 0.07 * ridge)
    lum *= 1.0 - 0.22 * smooth(rc * 0.90, rc, r)
    lum *= 1.0 - 0.45 * smooth(rc * 0.07, 0.0, r)
    col = np.dstack([lum * 0.98, lum * 0.99, lum * 1.02]) * bright
    return col, np.clip(rc - r + 0.5, 0.0, 1.0)


def sparkle(w, h, rng, density=0.0022):
    """Metal flake in the paint: sparse bright specks of a few sizes (0..1)."""
    f = (rng.random((h, w)) < density).astype(np.float32) * rng.random((h, w)).astype(np.float32)
    return np.clip(blur_f(f, 0.8) * 5.0 + blur_f(f, 2.0) * 6.0, 0.0, 1.0)


# ------------------------------------------------------------------------------------------------------------------
def paint():
    """(face RGB, ink mask) at FACE_W x FACE_H times PS."""
    rng = np.random.default_rng(49)
    m = face_print()
    w, h = m.im.size
    a = np.asarray(m.im, np.float32) / 255.0
    grain = blur_f(rng.random((h, w)).astype(np.float32), 1.4)
    cloudy = value_noise(w, h, 260, rng)
    flake = sparkle(w, h, rng)
    ink = a * (0.95 + 0.05 * grain)                              # one screen ink on the sparkle coat
    col = np.empty((h, w, 3), np.float32)
    tint = (150.0, 215.0, 235.0)                                 # a flake catches the light pale blue
    for i in range(3):
        ground = PAINT[i] + (cloudy - 0.5) * 7.0 + (grain - 0.5) * 6.0 + flake * (tint[i] - PAINT[i]) * 0.55
        cream = INK[i] - 9.0 * (1.0 - grain)
        col[..., i] = ground * (1.0 - ink) + cream * ink
    return to_img(col), Image.fromarray((ink * 255).astype(np.uint8), "L")


def cap_texture(n=512):
    xx, yy = grid(n, n)
    col, _ = spun_cap(n / 2.0, xx, yy, n / 2.0, n / 2.0, 1.0)
    return to_img(col)


def main():
    os.makedirs(CHASSIS, exist_ok=True)
    face, mask = paint()
    face.save(os.path.join(CHASSIS, "face.png"), optimize=True)
    mask.resize((mask.width // 2, mask.height // 2), Image.LANCZOS).save(os.path.join(CHASSIS, "face_mask.png"), optimize=True)
    cap_texture().save(os.path.join(CHASSIS, "cap_spun.png"), optimize=True)
    print("face_paint: face.png %dx%d, face_mask.png, cap_spun.png" % face.size)


if __name__ == "__main__":
    main()
