#!/usr/bin/env python3
"""Spirez skin: writes Plugin Skins (TUI.json, Q-Links.json, every PNG) from code, plus screen previews.

The pedal as a 3D object on a butcher-block desk (handbook references/pedal-3d-process.md and desk-and-margins.md).
tools/chassis/pedal.png is a path-traced plate of the pedal (tools/render_pedal.py, Blender; its print is
tools/face_paint.py), desk.png the desk under the same lights, anchors.json where every live control landed,
tog_mode_*.png the Mode toggle rendered in its three positions. All checked in: the build never calls Blender, this
script needs only Pillow and numpy.

On the plate the face stays live: the five knobs' pointers (film strips drawn in each knob's own perspective), the
Mode toggle, both footswitches and their lamps. Beside it lies the control deck (ours), the same teal box with cream
print and teal panels, holding the four Q-Link columns A to D, each control with its knob (tools/render_deck.py's
parts, the pedal's own hardware), name and live value. The Q-Link frames sit on the deck.

Two tabs: PEDAL and BENT (tools/bent_board.py + tools/bent_spec.py).

Usage:  make_skin.py <build/params.json> <out skins dir> [--preview <dir>]
"""
import argparse
import json
import math
import os
import shutil
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.environ.get("MPC_SDK") or os.path.join(HERE, "..", "..", ".."), "tools"))
sys.path.insert(0, HERE)
from gen_ui import (Obj, obj, dump_json, entry, component_definition, action, knob_filmstrip_data,  # noqa: E402
                    button_data, knob_overlay_data, menu_overlay_data, overlay_component)
import face_geom as G  # noqa: E402
import bent_board  # noqa: E402  the BENT page, shared look across the GreasyCratez family
import bent_spec   # noqa: E402
from face_paint import (FONT_MED, FONT_SEMI, FONT_HEAVY, PAINT, INK, Mask, argb, blur_f, diffuse, down,  # noqa: E402
                        env, font, grid, rgba, sdf_round_box, smooth, to_img, tracked, value_noise, castle)

# ------------------------------------------------------------------------------------------------------------------
# Parameters: a mirror of src/spirez_params.h (checked against build/params.json)
# ------------------------------------------------------------------------------------------------------------------
PARAMS = ["Level", "Length", "Frequency", "Mode", "Mix", "Preset", "Filter", "Stretch", "Activate", "Morph", "Reso",
          "Width", "Lo Cut", "Tails", "Xtal", "Jitter", "Addr", "Rot", "Squeal", "Starve", "Matrix", "Bend"]
P = {n: i for i, n in enumerate(PARAMS)}
CHOICES = {"Mode": ["Man", "Env", "LFO"], "Preset": ["Live", "1", "2", "3", "4", "5", "6", "7", "8"],
           "Matrix": ["Stock", "Cross", "Invert"]}
BOOLS = ["Stretch", "Activate", "Tails", "Bend"]


def H(name):
    return "Parameter %d" % P[name]


W, HT = 1280, 628
SS = 4                          # pointer and lamp supersampling
CHASSIS = os.path.join(HERE, "chassis")


def chassis(name):
    return Image.open(os.path.join(CHASSIS, name)).convert("RGBA")


with open(os.path.join(CHASSIS, "anchors.json"), encoding="utf-8") as _f:
    ANCH = json.load(_f)
with open(os.path.join(CHASSIS, "deck.json"), encoding="utf-8") as _f:
    DECKA = json.load(_f)


def _homography(src, dst):
    a, b = [], []
    for (x, y), (u, v) in zip(src, dst):
        a.append([x, y, 1, 0, 0, 0, -u * x, -u * y])
        a.append([0, 0, 0, x, y, 1, -v * x, -v * y])
        b += [u, v]
    return np.append(np.linalg.solve(np.array(a, float), np.array(b, float)), 1.0).reshape(3, 3)


_HM = _homography([(G.BX0, G.BY0), (G.BX1, G.BY0), (G.BX1, G.BY1), (G.BX0, G.BY1)], ANCH["face_quad"])


def scr(px, py):
    """A point of the printed face (photo pixels) on the screen."""
    u, v, w = _HM @ (px, py, 1.0)
    return u / w, v / w


# the deck beside the pedal, placed from the plate's own right edge (its side wall)
MARGIN, GAP = 26, 22


def _pedal_right():
    a = np.asarray(chassis("pedal.png"))[..., 3]
    return int(np.where((a > 200).any(axis=0))[0].max())


PX, PY = _pedal_right() + GAP, MARGIN
PW, PH = W - MARGIN - PX, HT - 2 * MARGIN
RIM, CGAP = 7, 7                                  # the deck's black rim; between the column panels
CW = (PW - 2 * RIM - 12 - 3 * CGAP) // 4          # one column
CX0 = PX + (PW - 4 * CW - 3 * CGAP) // 2
ROW0, PITCH = PY + 48, 123
KS, VH = 72, 28                                   # deck knob cell, value window height
QPAD = 5

COLS = [["Length", "Mix", "Morph", "Stretch"], ["Mode", "Preset"],
        ["Frequency", "Filter", "Reso", "Activate"], ["Width", "Lo Cut", "Level", "Tails"]]
TITLES = ["A \u00b7 Reverb", "B \u00b7 Scene", "C \u00b7 Filter", "D \u00b7 Ours"]
NAMES = {}
NOTES = {"Morph": "ours", "Reso": "ours"}
FOOT = ("Stretch", "Activate")
LED_S = 30


def slug(name):
    return name.lower().replace(" ", "_")


def even(v):
    return int(v) // 2 * 2


def frames_for(p):
    return len(CHOICES[p]) if p in CHOICES else 127


def angles_for(p):
    if p == "Preset":
        return G.PRESET_ANG
    return [-150 + 300 * i / 126 for i in range(127)]


def disc_r(a):
    return math.hypot(a["ex"][0] - a["c"][0], a["ex"][1] - a["c"][1])


FAC = 2.16                                             # a face knob's cell, x its radius


# ------------------------------------------------------------------------------------------------------------------
# Layout: every live control, shared by TUI.json and the previews (screen pixels)
# ------------------------------------------------------------------------------------------------------------------
def widgets():
    wg = []
    # the Mode toggle first: its rendered patches lie under everything else. Three positions, so a film strip.
    x, y, w, h = ANCH["toggles"]["Mode"]["patch"]
    wg.append(dict(kind="knob", param="Mode", x=x, y=y, w=w, h=h, strip="tog_mode.png", frames=3, look=None))
    for p in G.KNOBS:
        a = ANCH["knobs"][p]["ptr"]
        s = max(48, even(disc_r(a) * FAC + 1))
        wg.append(dict(kind="knob", param=p, x=int(round(a["c"][0] - s / 2)), y=int(round(a["c"][1] - s / 2)), w=s, h=s,
                       strip="ptr_%s.png" % slug(p), frames=frames_for(p), look="white"))
    for p in FOOT:
        fx, fy = ANCH["foot"][p]["sw"]["c"]
        s = even(disc_r(ANCH["foot"][p]["sw"]) * 2 + 14)
        wg.append(dict(kind="button", param=p, x=int(round(fx - s / 2)), y=int(round(fy - s / 2)), w=s, h=s,
                       on="stomp_clear.png", off="stomp_clear.png"))
        lx, ly = ANCH["foot"][p]["led"]["c"]
        wg.append(dict(kind="led", param=p, x=int(round(lx - LED_S / 2)), y=int(round(ly - LED_S / 2)), w=LED_S,
                       h=LED_S, strip="led.png", frames=2))
    # the deck: four Q-Link columns
    for c, col in enumerate(COLS):
        x = CX0 + c * (CW + CGAP)
        for r, p in enumerate(col):
            y = ROW0 + r * PITCH
            kx, ky = x + (CW - KS) // 2, y + 2
            if p == "Mode":
                wg.append(dict(kind="knob", param=p, x=kx, y=ky, w=KS, h=KS, strip="dk_mode.png", frames=3, look=None, col=c))
            elif p == "Tails":
                wg.append(dict(kind="button", param=p, x=kx, y=ky, w=KS, h=KS, on="deck_tog_on.png",
                               off="deck_tog_off.png", col=c))
            elif p in FOOT:
                wg.append(dict(kind="button", param=p, x=kx, y=ky, w=KS, h=KS, on="deck_fs.png", off="deck_fs.png", col=c))
                wg.append(dict(kind="led", param=p, x=kx + KS + 6, y=ky + (KS - LED_S) // 2, w=LED_S, h=LED_S,
                               strip="led.png", frames=2, col=c))
            else:
                strip = "dk_preset.png" if p == "Preset" else "dk_big.png" if p in ("Length", "Frequency") else "dk_small.png"
                wg.append(dict(kind="knob", param=p, x=kx, y=ky, w=KS, h=KS, strip=strip, frames=frames_for(p),
                               look="white", col=c))
            wg.append(dict(kind="value", param=p, x=x + 9, y=y + 93, w=CW - 18, h=VH, col=c))
    return wg


def box_of(wd):
    return wd["x"], wd["y"], wd["w"], wd["h"]


def qrects():
    """One frame per deck column, round that column's knobs and value windows, the same gap on every side."""
    out = []
    for c in range(4):
        bx = [box_of(wd) for wd in widgets() if wd.get("col") == c]
        l, t = min(b[0] for b in bx) - QPAD, min(b[1] for b in bx) - QPAD
        r, b_ = max(b[0] + b[2] for b in bx) + QPAD, max(b[1] + b[3] for b in bx) + QPAD
        out.append("%d %d %d %d" % (l, t, r - l, b_ - t))
    return out


# ------------------------------------------------------------------------------------------------------------------
# Pointers, lamp, table marks
# ------------------------------------------------------------------------------------------------------------------
def pointer(disc, look, angle, ox, oy, size):
    """One frame: the pointer alone, in the knob's own perspective. disc: c / ex / ey screen points of the knob's top."""
    big = size * SS
    im = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    c = np.array(disc["c"], float)
    ax, ay = np.array(disc["ex"], float) - c, np.array(disc["ey"], float) - c
    t = math.radians(angle)
    u = ax * math.sin(t) + ay * math.cos(t)            # one radius toward the pointer
    n = ax * math.cos(t) - ay * math.sin(t)            # one radius across it
    o = np.array([ox, oy], float)

    def q(rho, side):
        p = (c + u * rho + n * side - o) * SS
        return float(p[0]), float(p[1])

    R = math.hypot(*u)
    d = ImageDraw.Draw(im)
    if look == "tab":                                   # the white tab standing out of the knurled rim
        r0, r1, hw = 0.70, 1.15, max(0.095, 1.7 / R)
        quad = [q(r0, hw), q(r1, hw), q(r1, -hw), q(r0, -hw)]
        sh = Image.new("RGBA", (big, big), (0, 0, 0, 0))
        ImageDraw.Draw(sh).polygon([(x + SS * 1.2, y + SS * 2.0) for x, y in quad], fill=(0, 0, 0, 190))
        im.alpha_composite(sh.filter(ImageFilter.GaussianBlur(SS * 1.0)))
        d = ImageDraw.Draw(im)
        d.polygon([(x, y + SS * 1.6) for x, y in quad], fill=(128, 128, 126, 255))        # the tab's side
        d.polygon(quad, fill=(252, 252, 249, 255))
        d.line(quad + [quad[0]], fill=(96, 96, 96, 255), width=SS)
        d.line([q(r0, 0), q(r1 - 0.06, 0)], fill=(180, 180, 178, 255), width=max(1, SS // 2))
    elif look == "line":                                # black line on the fluted program knob
        r0, r1, hw = 0.55, 0.93, max(0.065, 1.5 / R)
        d.polygon([q(r0, hw), q(r1, hw), q(r1, -hw), q(r0, -hw)], fill=(18, 18, 20, 255))
    else:                                               # white line on the black level knob
        r0, r1, hw = 0.63, 0.94, max(0.05, 1.3 / R)
        d.polygon([q(r0, hw), q(r1, hw), q(r1, -hw), q(r0, -hw)], fill=(250, 250, 247, 255))
    return down(im, size, size)


def strip_of(frames):
    w, h = frames[0].size
    out = Image.new("RGBA", (w, h * len(frames)), (0, 0, 0, 0))
    for i, f in enumerate(frames):
        out.paste(f, (0, i * h))
    return out


def clean_render(path):
    """A Blender part on a transparent film: its soft shadow fades out before the frame's edge, so no square shows."""
    im = np.asarray(Image.open(path).convert("RGBA"), dtype=np.float32)
    al = im[..., 3:4]
    h, w = al.shape[:2]
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    ramp = lambda d, k: np.clip(d / k, 0.0, 1.0)  # noqa: E731
    win = ramp(xx, w * 0.12) * ramp(yy, h * 0.12) * ramp(w - 1 - xx, w * 0.14) * ramp(h - 1 - yy, h * 0.14)
    win = (win * win * (3 - 2 * win))[..., None]
    solid = np.clip((al - 150.0) / 80.0, 0.0, 1.0)
    al = np.maximum(al - 6.0, 0.0) * (1.0 - (1.0 - win) * (1.0 - solid))
    return Image.fromarray(np.clip(np.concatenate([im[..., :3], al], axis=2), 0, 255).astype(np.uint8), "RGBA")


def deck_part(name):
    return clean_render(os.path.join(CHASSIS, name + ".png")).resize((KS, KS), Image.LANCZOS)


def deck_disc(name):
    res = 300.0
    return {k: [v[0] * KS / res, v[1] * KS / res] for k, v in DECKA[name].items()}


def deck_strip(part, look, angles):
    base = deck_part(part)
    disc = deck_disc(part)
    out = []
    for a in angles:
        f = base.copy()
        f.alpha_composite(pointer(disc, look, a, 0, 0, KS))
        out.append(f)
    return strip_of(out)


def lamp(size, lens_r, on):
    """The LED behind the pedal's clear lens: pale and clear when off, red when lit (the chrome bezel is rendered)."""
    big = size * SS
    c = big / 2.0
    xx, yy = grid(big, big)
    r = np.hypot(xx - c, yy - c)
    rl = lens_r * SS
    t = np.clip(r / rl, 0, 1)
    dome = np.sqrt(np.clip(1.0 - t * t, 0.0, 1.0)) * rl * 0.6
    shd = diffuse(dome, 0.55)[..., None]
    if on:
        core = np.array([255.0, 236.0, 226.0], np.float32)
        edge = np.array([255.0, 40.0, 26.0], np.float32)
        w1 = smooth(0.15, 0.85, t)[..., None]
        col = core * (1 - w1) + edge * w1
    else:
        col = np.array([150.0, 158.0, 144.0], np.float32) * shd * (1.0 - 0.4 * t[..., None] ** 2)
        col = col + np.array([28.0, 38.0, 10.0], np.float32) * smooth(0.5, 0.0, t)[..., None]
    sx, sy = c - rl * 0.35, c - rl * 0.38
    spot = np.clip(1.0 - np.hypot(xx - sx, yy - sy) / (rl * 0.32), 0, 1)[..., None] ** 1.5
    col = col + spot * 115.0
    ring = np.clip(rl + SS * 1.6 - r + 0.5, 0, 1) - np.clip(rl - r + 0.5, 0, 1)
    im = to_img(col, np.clip(rl - r + 0.5, 0, 1))
    under = to_img(np.zeros((big, big, 3), np.float32) + 14.0, np.clip(rl + SS * 1.4 - r + 0.5, 0, 1) * (ring > 0) * 0.85)
    under.alpha_composite(im)
    return down(under, size, size)


# ------------------------------------------------------------------------------------------------------------------
# The control deck (ours): the pedal's teal box, its cream print and teal panels
# ------------------------------------------------------------------------------------------------------------------
def textured_box(w, h, radius, seed, bevel=6.0):
    """The teal paint seen from above: a fine sand grain, faint clouding, a rounded edge that picks up the
    key light at the top left. RGBA with the box's own alpha."""
    s = 2
    bw, bh = w * s, h * s
    rng = np.random.default_rng(seed)
    xx, yy = grid(bw, bh)
    d = sdf_round_box(xx, yy, 0, 0, bw, bh, radius * s)
    grain = blur_f(rng.random((bh, bw)).astype(np.float32), 0.7)
    cloud = value_noise(bw, bh, 80 * s, rng)
    lit = diffuse(grain * 1.6, 0.35)
    col = np.empty((bh, bw, 3), np.float32)
    for i in range(3):
        col[..., i] = PAINT[i] * (0.80 + 0.32 * lit) + (cloud - 0.5) * 3.0
    col += (1.0 - yy / bh)[..., None] * 3.0
    t = np.clip(-d / (bevel * s), 0.0, 1.0)
    e = env(bevel * s * 0.9 * np.sqrt(1.0 - (1.0 - t) ** 2)) - 176.0
    col += np.clip(e, -40, None)[..., None] * 0.34 * (t < 1.0)[..., None]
    return down(to_img(col, np.clip(0.5 - d, 0.0, 1.0)), w, h)


def lay_panel(im, pan, x, y):
    """Lay the deck on the desk: a tight contact shadow and a wider soft one, thrown right and down like the pedal's."""
    a = pan.getchannel("A")
    for dx, dy, blur, alpha in ((2, 3, 2.5, 150), (7, 10, 13, 115)):
        sh = Image.new("RGBA", im.size, (0, 0, 0, 0))
        sh.paste((18, 10, 4, alpha), (x + dx, y + dy), a)
        im.alpha_composite(sh.filter(ImageFilter.GaussianBlur(blur)))
    im.alpha_composite(pan, (x, y))


def value_slot(w, h):
    """The window a live value sits in: a small recess in the black paint."""
    s = SS
    bw, bh = w * s, h * s
    xx, yy = grid(bw, bh)
    d = sdf_round_box(xx, yy, 0, 0, bw, bh, 5 * s)
    col = np.zeros((bh, bw, 3), np.float32) + np.array([5.0, 5.0, 6.0], np.float32)
    hm = -3.0 * s * np.sqrt(1.0 - (1.0 - np.clip(-d / (1.6 * s), 0, 1)) ** 2)
    e = env(hm) - 176.0
    col += np.clip(e, 0, None)[..., None] * 0.30 * (np.clip(-d / (3.0 * s), 0, 1) < 0.6)[..., None]
    rim = (d < 0) & (d > -1.2 * s)
    col = np.where(rim[..., None], np.maximum(col, 74.0), col)
    return down(to_img(col, np.clip(0.5 - d, 0, 1)), w, h)


def spire_tile(w, h):
    """Our city of spires on its own cream plate (face_paint.py's castle, cut out of a print of its own)."""
    m = Mask()
    m.rrect((0, 0, G.FACE_W, G.FACE_H), 0, 255)
    castle(m)
    fx0, fy0 = G.face_xy(245, 236)
    fx1 = G.face_xy(605, 0)[0]
    fy1 = fy0 + (fx1 - fx0) * h / w
    cut_ = m.im.crop((int(fx0 * G.PS), int(fy0 * G.PS), int(fx1 * G.PS), int(fy1 * G.PS))).resize((w, h), Image.LANCZOS)
    a = np.asarray(cut_, np.float32)[..., None] / 255.0
    col = np.array(INK, np.float32) * a + np.array(PAINT, np.float32) * 0.82 * (1.0 - a)
    mask = Image.new("L", (w * SS, h * SS), 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, w * SS - 1, h * SS - 1], radius=10 * SS, fill=255)
    return to_img(col, np.asarray(down(mask, w, h), np.float32) / 255.0)


def deck_print():
    """The deck: box, white print, the four black column panels with their titles on white steps, names, footer."""
    pan = textured_box(PW, PH, 18, seed=31)
    m = Mask(W, HT)
    m.rrect((PX + RIM, PY + RIM, PX + PW - RIM, PY + PH - RIM), 12, 255)
    top, bot = PY + 17, PY + PH - 31
    for c, title in enumerate(TITLES):
        x = CX0 + c * (CW + CGAP)
        m.rrect((x, top, x + CW, bot), 10, 0)
        tw = m.tlen(title, 19, 0.3)
        m.rrect((x - 4, top - 8, x + tw + 17, top + 23), 8, 255)
        m.text((x + 6, top + 9), title, 19, 0, track=0.3, anchor="lm")
    for c, col in enumerate(COLS):
        x = CX0 + c * (CW + CGAP)
        for r, p in enumerate(col):
            y = ROW0 + r * PITCH + 83
            name = NAMES.get(p, p)
            if p in NOTES:
                a, b = m.tlen(name, 18, 0.3), m.tlen(NOTES[p], 15, 0.2, path=FONT_MED)
                lx = x + CW / 2 - (a + 6 + b) / 2
                m.text((lx, y), name, 18, 255, track=0.3, anchor="lm")
                m.text((lx + a + 6, y + 1), NOTES[p], 15, 190, track=0.2, anchor="lm", path=FONT_MED)
            else:
                m.text((x + CW / 2, y), name, 18, 255, track=0.3)
    m.text((PX + RIM + 14, PY + PH - 18), "A CATHEDRAL IN A CRATE  \u2022  MADE FOR MPC", 15, 0, track=1.2, anchor="lm")
    m.text((PX + PW - RIM - 14, PY + PH - 18), "this deck is ours, not on the pedal", 15, 0, track=0.3, anchor="rm",
           path=FONT_MED)
    # the print on the box: m is drawn in screen pixels, supersampled
    mask = down(m.im, W, HT).crop((PX, PY, PX + PW, PY + PH))
    a = np.asarray(mask, np.float32) / 255.0
    rng = np.random.default_rng(7)
    g = blur_f(rng.random((PH, PW)).astype(np.float32), 0.6)
    col = np.empty((PH, PW, 3), np.float32)
    for i in range(3):
        col[..., i] = INK[i] - 8.0 * (1.0 - g)
    pan.alpha_composite(to_img(col, a * (0.94 + 0.06 * g)))
    return pan


def draw_page():
    """Desk, the deck with its shadows, then the pedal plate last (its shadow lies on the desk and the deck's edge)."""
    im = chassis("desk.png")
    lay_panel(im, deck_print(), PX, PY)
    for wd in widgets():
        if wd["kind"] == "value":
            im.alpha_composite(value_slot(wd["w"], wd["h"]), (wd["x"], wd["y"]))
    b_col = CX0 + 1 * (CW + CGAP)
    im.alpha_composite(spire_tile(CW - 18, 2 * PITCH - 20), (b_col + 9, ROW0 + 2 * PITCH + 4))
    plate = chassis("pedal.png")
    if plate.size != (W, HT) or im.size != (W, HT):
        raise ValueError("tools/chassis/pedal.png and desk.png must be %dx%d" % (W, HT))
    im.alpha_composite(plate)
    return im


# ------------------------------------------------------------------------------------------------------------------
# TUI
# ------------------------------------------------------------------------------------------------------------------
FONT_NAME = "Titillium Web"
WHITE = (250, 250, 248)


def label(kind, colour, height, just="horizontallyCentred verticallyCentred", style="SemiBold", handle="Data"):
    return Obj([("version", 1),
                ("textStyle", obj(("version", 1),
                                  ("font", obj(("version", 1), ("name", FONT_NAME), ("style", style), ("height", float(height)))),
                                  ("colour", colour), ("justification", just), ("case", "Original"))),
                ("type", kind), ("handleName", handle)])


def focus_child(w, h):
    return entry("focus", "Focus", obj(("version", 1), ("backgroundColour", "18ffffff"), ("outlineColour", "ffffffff"),
                                       ("backgroundInset", 2.0), ("outlineThickness", 1.0)),
                 "0 0 %d %d" % (w, h), "No", "Show", "WhenFocussed")


def acts():
    return [action("Mouse Down", "Q-Link", "Data", ""),
            action("Double Click", "Show Overlay", "Data", "knob overlay"),
            action("Enter Pressed", "Show Overlay", "Data", "knob overlay")]


def knob_def(strip, size, frames):
    children = [focus_child(size, size),
                entry("knob", "Knob", knob_filmstrip_data(strip, frames), "0 0 %d %d" % (size, size), "No", "Show", "Always")]
    return component_definition(acts(), children, "00000000")


def image_strip(img, frames):
    return obj(("version", 2), ("imageType", "FilmStrip"), ("colour", "0"), ("image", img), ("numFrames", frames), ("handleName", "Data"))


def def_name(wd):
    return "knob_%s_%d_%d" % (wd["strip"].split(".")[0], wd["w"], wd["frames"])


def build_tui():
    defs, seen = [], set()
    for wd in widgets():
        if wd["kind"] == "knob" and def_name(wd) not in seen:
            seen.add(def_name(wd))
            defs.append((def_name(wd), knob_def(wd["strip"], wd["w"], wd["frames"])))
    bgc = "ff0c0c10"
    defs.append(("knob overlay", overlay_component("KnobOverlay", knob_overlay_data(False), bgc)))
    defs.append(("menu overlay", overlay_component("MenuOverlay", menu_overlay_data(), bgc)))

    ch = []
    for wd in widgets():
        p, k = wd["param"], wd["kind"]
        remap = [("Data", H(p))]
        b = "%d %d %d %d" % box_of(wd)
        where = "" if "col" not in wd else " deck"
        if k == "knob":
            ch.append(entry(p + where, def_name(wd), obj(("version", 1), ("handleName", "Data")), b, "Yes", "Hide",
                            "Always", remap=remap))
        elif k == "button":
            ch.append(entry(p + where, "Button", button_data(wd["on"], wd["off"], 1, 1), b, "No", "Hide", "Always",
                            remap=remap))
        elif k == "led":
            ch.append(entry(p + where + " lamp", "Image", image_strip(wd["strip"], wd["frames"]), b, "No", "Hide",
                            "Always", remap=remap))
        elif k == "value":
            ch.append(entry(p + " value", "Label", label("Value", argb(WHITE), 22.0), b, "No", "Show", "Always",
                            remap=remap))
    tabs = [obj(("version", 1), ("tabName", "PEDAL"), ("fnKeyIndex", 0), ("fnKeySubIndex", 0),
                ("componentDefinition", component_definition([], ch, "ff5e4330", bg_image="bg_pedal.png")),
                ("qlinkBoundsData", qrects()))]
    bdefs, bchildren, brects = bent_board.tui_page(bent_spec.SPEC, H)
    defs.extend(bdefs.items())
    tabs.append(obj(("version", 1), ("tabName", "BENT"), ("fnKeyIndex", 1), ("fnKeySubIndex", 0),
                    ("componentDefinition", component_definition([], bchildren, "ff0c0c10", bg_image="bg_bent.png")),
                    ("qlinkBoundsData", brects)))
    replacements = []
    for n, chs in CHOICES.items():
        replacements.append(obj(("key", H(n)), ("value", list(chs))))
    for n in BOOLS:
        replacements.append(obj(("key", H(n)), ("value", ["Off", "On"])))
    page = obj(("version", 1),
               ("componentDefinitions", obj(("version", 2), ("importFiles", []),
                                            ("localComponentDefinitions", [obj(("key", k), ("value", v)) for k, v in defs]))),
               ("replacementStrings", replacements),
               ("info", obj(("version", 1), ("type", "CompleteDescription"))),
               ("tabs", tabs))
    return obj(("pageData", page))


def build_qlinks():
    def qmap(groups):
        m = {}
        for c, params in enumerate(groups):
            for r, p in enumerate(params):
                m[13 + c - 4 * r] = P[p]
        return Obj(("Q-Link %d" % q, m.get(q, -1)) for q in range(1, 17))

    entries = [obj(("Tab", 1), ("SubTab", 1), ("Bank Direction", "Column"), ("Q-Links", qmap(COLS))),
               obj(("Tab", 2), ("SubTab", 1), ("Bank Direction", "Column"),
                   ("Q-Links", qmap(bent_spec.qlink_columns(bent_spec.SPEC))))]
    return obj(("version", 4), ("info", obj(("version", 1), ("type", "CompleteDescription"))),
               ("Screen Mode Q-Links", obj(("version", 4), ("map", entries))),
               ("Program Mode Q-Links", qmap(COLS)))


# ------------------------------------------------------------------------------------------------------------------
# Previews
# ------------------------------------------------------------------------------------------------------------------
DEMO = {"Level": 0.5, "Length": 0.5, "Frequency": 0.62, "Mode": 0, "Mix": 0.5, "Preset": 0, "Filter": 0.5,
        "Stretch": 0, "Activate": 1, "Morph": 0.4, "Reso": 0.53, "Width": 0.5, "Lo Cut": 0.0, "Tails": 1}
DEMO_TEXT = {"Level": "+0.0 dB", "Length": "5.2 s", "Frequency": "1.8 kHz", "Mode": "Man", "Mix": "50 %",
             "Preset": "Live", "Filter": "50 %", "Stretch": "Off", "Activate": "On", "Morph": "1.6 s", "Reso": "Q 3.0",
             "Width": "100 %", "Lo Cut": "Off", "Tails": "On"}


def frame(img, k, frames):
    hh = img.height // frames
    return img.crop((0, k * hh, img.width, (k + 1) * hh))


def render_preview(bg, assets, rects=None):
    im = bg.copy()
    d = ImageDraw.Draw(im, "RGBA")
    vf = font(FONT_SEMI, 22)
    for wd in widgets():
        p, k = wd["param"], wd["kind"]
        v = DEMO.get(p, 0)
        x, y, w, h = box_of(wd)
        if k == "knob":
            fr = wd["frames"]
            fi = int(round(v)) if fr <= 9 else int(round(v * (fr - 1)))
            im.alpha_composite(frame(assets[wd["strip"]], fi, fr), (x, y))
        elif k == "button":
            im.alpha_composite(assets[wd["on"] if v >= 0.5 else wd["off"]], (x, y))
        elif k == "led":
            im.alpha_composite(frame(assets[wd["strip"]], int(v), 2), (x, y))
        elif k == "value":
            tracked(d, (x + w / 2, y + h / 2), DEMO_TEXT.get(p, ""), vf, rgba(WHITE), 0.3, "mm")
    if rects:
        for q in rects:
            x, y, w, h = map(int, q.split())
            d.rounded_rectangle([x, y, x + w, y + h], radius=8, outline=(255, 162, 26, 255), width=3)
    return im


# ------------------------------------------------------------------------------------------------------------------
def check_params(params_json):
    with open(params_json, encoding="utf-8") as f:
        params = json.load(f)["params"]
    names = [p["name"] for p in params]
    if names != PARAMS:
        for i, (a, b) in enumerate(zip(names, PARAMS)):
            if a != b:
                sys.exit('make_skin: parameter %d is "%s", the skin expects "%s"' % (i, a, b))
        sys.exit("make_skin: the plugin has %d parameters, the skin expects %d" % (len(names), len(PARAMS)))
    for p in params:
        if p["name"] in CHOICES and p.get("choices") and p["choices"] != CHOICES[p["name"]]:
            sys.exit("make_skin: choices of %s differ: %s" % (p["name"], p["choices"]))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("params")
    ap.add_argument("out")
    ap.add_argument("--preview")
    a = ap.parse_args()
    check_params(a.params)
    if os.path.isdir(a.out):
        shutil.rmtree(a.out)
    os.makedirs(a.out)
    assets = {}

    def save(name, im):
        assets[name] = im
        im.save(os.path.join(a.out, name), optimize=True)

    # the face's pointers, each in its own knob's perspective
    for wd in widgets():
        if wd["kind"] == "knob" and "col" not in wd and wd["look"]:
            disc = ANCH["knobs"][wd["param"]]["ptr"]
            save(wd["strip"], strip_of([pointer(disc, wd["look"], ang, wd["x"], wd["y"], wd["w"])
                                        for ang in angles_for(wd["param"])]))
        elif wd["kind"] == "button" and "col" not in wd:
            save("stomp_clear.png", Image.new("RGBA", (wd["w"], wd["h"]), (0, 0, 0, 0)))
    patch = ANCH["toggles"]["Mode"]["patch"]
    save("tog_mode.png", strip_of([feathered(chassis("tog_mode_%d.png" % k), patch) for k in range(3)]))
    # the deck's parts
    sweep = angles_for("Mix")
    save("dk_big.png", deck_strip("deck_big", "white", sweep))
    save("dk_small.png", deck_strip("deck_small", "white", sweep))
    save("dk_preset.png", deck_strip("deck_small", "white", G.PRESET_ANG))
    save("dk_mode.png", strip_of([deck_part("deck_mode_%d" % k) for k in range(3)]))
    save("deck_tog_on.png", deck_part("deck_tog_0"))          # the bat up = on
    save("deck_tog_off.png", deck_part("deck_tog_1"))
    save("deck_fs.png", deck_part("deck_fs"))
    lens_r = disc_r(ANCH["foot"]["Activate"]["led"])
    save("led.png", strip_of([lamp(LED_S, lens_r, False), lamp(LED_S, lens_r, True)]))

    bg = draw_page()
    bg.convert("RGB").save(os.path.join(a.out, "bg_pedal.png"), optimize=True)
    bg_bent = bent_board.render_page(bent_spec.SPEC)
    bg_bent.save(os.path.join(a.out, "bg_bent.png"), optimize=True)
    for n, im in bent_board.make_assets(bent_spec.SPEC).items():
        save(n, im)

    with open(os.path.join(a.out, "TUI.json"), "w", encoding="utf-8", newline="\n") as f:
        f.write(dump_json(build_tui()) + "\n")
    with open(os.path.join(a.out, "Q-Links.json"), "w", encoding="utf-8", newline="\n") as f:
        f.write(dump_json(build_qlinks()) + "\n")

    if a.preview:
        os.makedirs(a.preview, exist_ok=True)
        render_preview(bg, assets, qrects()).convert("RGB").save(os.path.join(a.preview, "Spirez - PEDAL.png"))
        render_preview(bg, assets, None).convert("RGB").save(os.path.join(a.preview, "Spirez - PEDAL (clean).png"))
        bent_board.page_with_widgets(bg_bent, bent_spec.SPEC, assets, bent_spec.DEMO).convert("RGB").save(
            os.path.join(a.preview, "Spirez - BENT.png"))
    total = sum(os.path.getsize(os.path.join(a.out, n)) for n in os.listdir(a.out))
    print("make_skin: %d files, %.1f KB" % (len(os.listdir(a.out)), total / 1024))


def feathered(im, patch):
    """A rendered toggle position, its edges faded so it sits into the plate."""
    w, h = patch[2], patch[3]
    if im.size != (w, h):
        raise ValueError("a toggle patch is %s, anchors.json says %s" % (im.size, (w, h)))
    mask = Image.new("L", (w, h), 0)
    ImageDraw.Draw(mask).rounded_rectangle([3, 3, w - 4, h - 4], radius=10, fill=255)
    mask = mask.filter(ImageFilter.GaussianBlur(1.6))
    out = im.copy()
    a = np.asarray(out.getchannel("A"), np.float32) * np.asarray(mask, np.float32) / 255.0
    out.putalpha(Image.fromarray(a.astype(np.uint8), "L"))
    return out


if __name__ == "__main__":
    main()
