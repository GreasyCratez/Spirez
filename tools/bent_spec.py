"""bent_spec.py - Spirez's BENT page: the reverb's digital board after a circuit bender got to it (drawn by
tools/bent_board.py, the family's shared board; this file only says what is on Spirez's board).

The board: U1 the resonant filter, U2 the reverb DSP, U3 the delay RAM, U4 the codec (A-D / D-A), Y1 the clock
crystal, the tank's feedback jumpers JP1, a supply trimmer and the 9 V battery.
The bends:
  XTAL      the clock crystal pulled off its frequency         -> the whole room sinks in pitch and grows longer
  ADDR      a wrong address line on the delay RAM              -> the micro loops read from the wrong place
  JITTER    two body contacts on the clock line                -> a finger on it: the clock wobbles, seasick bells
  ROT       dead low bits in the codec                         -> the tail turns to grit and dies in steps
  SQUEAL    feedback round the filter                          -> the filters ring and whistle
  STARVE    a trimmer in the supply line                       -> the wet sags and sputters under loud playing
  MATRIX    three jumpers on the tank's feedback lines         -> Stock / Cross (left and right swapped) / Invert
  BEND      the toggle that switches all of it in (down = the stock pedal)
Moss solder mask, a rook in the copper (a tower, what else), REV GC-100.

Q-Links in COLUMNS (the house direction): left column (bank 1) Xtal, Addr, Jitter, Rot; right column (bank 2) Squeal,
Starve, Matrix, BEND. The two-column layout is registered here at import (the Lost Hertz way), so bent_board.py stays
identical to the family's master. The moss mask and the rook are registered here too.
"""

import bent_board as bb

# ---- Spirez's own mask and mascot (added to the shared board's tables at import)
bb.MASKS.setdefault("moss", dict(sub=(32, 40, 14), pour=(84, 102, 44), hi=(102, 122, 54), hi2=(138, 158, 84),
                                  hatch=(130, 150, 76), panel=(18, 22, 8), line=(238, 240, 212),
                                  dim=(206, 212, 172), edge=(20, 26, 8), bevel=(120, 140, 64)))

_mascot_mask = bb.mascot_mask


def _rook_mask(kind, x, y, s=1.0):
    """A rook, the chess tower, side on: a stepped foot, a waisted shaft, a flared crown with three merlons, an arched
    door and a slit window cut through it."""
    if kind != "rook":
        return _mascot_mask(kind, x, y, s)
    import math
    from PIL import Image, ImageDraw
    m = Image.new("L", (bb.W * bb.K, bb.H * bb.K), 0)
    d = ImageDraw.Draw(m)
    extras, dots = [], []

    def T(px, py):
        return (x + px * s, y + py * s)

    def poly(points, fill=255):
        d.polygon(bb.pts([T(*q) for q in points]), fill=fill)

    poly([(10, 220), (190, 220), (190, 196), (170, 196), (170, 178), (30, 178), (30, 196), (10, 196)])   # the foot
    poly([(44, 178), (156, 178), (144, 72), (56, 72)])                                                  # the shaft
    poly([(30, 72), (170, 72), (182, 44), (18, 44)])                                                    # the flare
    for x0 in (18, 78, 138):                                                                             # merlons
        poly([(x0, 44), (x0 + 44, 44), (x0 + 44, 0), (x0, 0)])
    arch = [(82, 178), (82, 140)] + [(100 + 18 * math.cos(math.radians(a)), 140 - 18 * math.sin(math.radians(a)))
                                     for a in range(180, -1, -15)] + [(118, 178)]
    poly(arch, 0)                                                                                        # the door
    poly([(94, 86), (106, 86), (106, 112), (94, 112)], 0)                                                # a slit
    poly([(44, 186), (156, 186), (156, 190), (44, 190)], 0)                                              # a course
    extras.append((bb.bezier(T(60, 164), T(58, 130), T(62, 100), T(66, 80), 10), 1.4))                   # a shine line
    return m, extras, dots


bb.mascot_mask = _rook_mask

# ---- the two-column layout (registered into the shared board at import) --------------------------------------
COL_X = (40, 962)                 # left / right column of panels
ROW_Y = (44, 186, 328, 470)       # the four panels of a column, top to bottom


def _slot_box(row, col):
    """row 0 = the left column (spec "top"), row 1 = the right column (spec "bottom"); col = place, top to bottom."""
    return COL_X[row], ROW_Y[col], bb.SLOT_W, bb.SLOT_H


def _qlink_rects():
    """One tall rectangle per Q-Link bank (each column of four panels)."""
    return ["%d %d %d %d" % (x - 6, ROW_Y[0] - 6, bb.SLOT_W + 12, ROW_Y[3] + bb.SLOT_H - ROW_Y[0] + 12) for x in COL_X]


bb.slot_box = _slot_box
bb.qlink_rects = _qlink_rects
bb.SLOT_X = list(COL_X)


def qlink_columns(spec):
    """The two Q-Link banks as columns, top to bottom (parameter names)."""
    return [[c["param"] for c in spec["top"]], [c["param"] for c in spec["bottom"]]]


LPAD = bb.SLOT_W + 14             # left column: gold pads 14 px right of each panel
RPAD = -14                        # right column: gold pads 14 px left of each panel


def lpad(k):
    return (COL_X[0] + LPAD, ROW_Y[k] + bb.SLOT_H + 14)


def rpad(k):
    return (COL_X[1] + RPAD, ROW_Y[k] - 14)


# ---- the parts -------------------------------------------------------------------------------------------------
U1 = (470, 112)          # the resonant filter
U2 = (790, 112)          # the reverb DSP
U3 = (790, 236)          # the delay RAM
U4 = (480, 262)          # the codec
XT = (380, 190)          # the clock crystal (XTAL)
TRIM = (554, 400)        # the supply trimmer (STARVE)
BATT = (806, 470)        # 9 V battery
CONTACTS = ((868, 360), (916, 360))   # body contacts on the clock line (JITTER)
JMP = (690, 330)         # the tank's feedback jumpers (MATRIX)


def parts(d, lyr):
    _ = lyr
    bb.dip(d, U1[0], U1[1], 8, 112, 58, ["VCF", "FILTER"], print_size=14)
    bb.silk_text(d, (U1[0] - 90, U1[1] + 20), "U1", 14)
    bb.dip(d, U2[0], U2[1], 16, 150, 58, ["REVERB", "DSP"], print_size=14)
    bb.silk_text(d, (U2[0] - 110, U2[1] + 20), "U2", 14)
    bb.dip(d, U3[0], U3[1], 16, 150, 58, ["DELAY RAM", "32K x 8"], print_size=14)
    bb.silk_text(d, (U3[0] - 110, U3[1] + 20), "U3", 14)
    bb.dip(d, U4[0], U4[1], 8, 112, 58, ["CODEC", "A-D / D-A"], print_size=14)
    bb.silk_text(d, (U4[0] - 90, U4[1] + 20), "U4", 14)
    bb.crystal(d, XT[0], XT[1], "CLOCK")
    bb.silk_text(d, (XT[0] - 30, XT[1] + 16), "Y1", 13)
    bb.trimpot(d, TRIM[0], TRIM[1], 28, 60)
    bb.silk_text(d, (TRIM[0] - 12, TRIM[1] + 22), "RV1", 13)
    bb.battery_9v(d, BATT[0], BATT[1], 150, 84)
    bb.silk_text(d, (BATT[0] - 74, BATT[1] + 20), "BT1  9V", 14, bold=True)
    for c in CONTACTS:
        bb.body_contact(d, c[0], c[1])
    for k in range(3):
        bb.silk_rect(d, (JMP[0] - 30 + k * 34 - 12, JMP[1] - 10, JMP[0] - 30 + k * 34 + 12, JMP[1] + 10), r=3)
    bb.silk_text(d, (JMP[0] - 50, JMP[1] + 16), "JP1  STK X INV", 12)
    bb.ceramic(d, U2[0] + 96, U2[1] + 40, 9, "22p")
    bb.resistor(d, 600, 670, 196)


SPEC = dict(
    mask="moss",
    title="SPIREZ",
    rev="REV GC-100",
    mascot=("rook", 580, 60, 0.56),
    seed=61,
    top=[
        dict(kind="knob", param="Xtal", name="Xtal", pad_dx=LPAD, to=(XT[0] - 14, XT[1] - 10),
             path=bb.route_hv(lpad(0), (XT[0] - 14, XT[1] - 10))),
        dict(kind="knob", param="Addr", name="Addr", pad_dx=LPAD, to=(U3[0] - 40, U3[1] + 36),
             path=bb.route_hv(lpad(1), (U3[0] - 40, U3[1] + 36))),
        dict(kind="knob", param="Jitter", name="Jitter", pad_dx=LPAD, to=(CONTACTS[0][0], CONTACTS[0][1] + 12),
             path=bb.route_hv(lpad(2), (CONTACTS[0][0], CONTACTS[0][1] + 12))),
        dict(kind="knob", param="Rot", name="Rot", pad_dx=LPAD, to=(U4[0] - 40, U4[1] + 36),
             path=bb.route_hv(lpad(3), (U4[0] - 40, U4[1] + 36))),
    ],
    bottom=[
        dict(kind="knob", param="Squeal", name="Squeal", pad_dx=RPAD, to=(U1[0] + 40, U1[1] - 36),
             path=bb.route_hv(rpad(0), (U1[0] + 40, U1[1] - 36))),
        dict(kind="knob", param="Starve", name="Starve", pad_dx=RPAD, to=(TRIM[0] + 14, TRIM[1] - 10),
             path=bb.route_hv(rpad(1), (TRIM[0] + 14, TRIM[1] - 10))),
        dict(kind="seg", param="Matrix", name="MATRIX", options=["Stock", "Cross", "Invert"]),
        dict(kind="toggle", param="Bend", name="BEND"),
    ],
    traces=[
        [(U1[0] + 64, U1[1]), (U2[0] - 80, U2[1])],                              # filter -> DSP
        [(U2[0], U2[1] + 36), (U2[0], U3[1] - 36)],                              # DSP -> RAM
        [(U3[0] - 80, U3[1]), (640, U3[1]), (640, U4[1]), (U4[0] + 64, U4[1])],  # RAM / codec
        [(XT[0], XT[1] + 12), (XT[0], U4[1]), (U4[0] - 64, U4[1])],              # clock
        [(BATT[0] + 20, BATT[1]), (BATT[0] + 20, 430), (TRIM[0], 430), (TRIM[0], TRIM[1] + 14)],   # supply
    ],
    parts=parts,
    tape=[(690, 520, 70, 20, -8, 49)],
    wires=[
        ((XT[0] + 28, XT[1] - 6), (XT[0] + 60, XT[1] - 150), (U2[0] - 120, U2[1] - 100), (U2[0] - 60, U2[1] - 34), (240, 200, 40)),   # XTAL pull
        ((JMP[0] + 38, JMP[1]), (JMP[0] + 90, JMP[1] + 40), (U3[0] + 120, U3[1] + 90), (U3[0] + 60, U3[1] + 32), (60, 160, 236)),   # MATRIX jumper
    ],
    leads=[((U4[0] - 30, U4[1] - 34), (U4[0] + 40, U4[1] - 34), -24, 90, (220, 40, 40), 30)],      # ROT: across the codec
    glue=[(TRIM[0] + 18, TRIM[1] + 8, 18, 12)],
    kapton=[(JMP[0] + 6, JMP[1] - 30, 56, 14, 8, 21)],
    sticker=(1190, 396),
    notes=[
        (340, 40, "pull the clock", 19, -3),
        (610, 270, "wrong address", 19, 3),
        (360, 330, "bit rot", 19, -4),
        (590, 396, "starve it", 19, 4),
        (846, 386, "touch here", 19, -3),
        (640, 356, "swap the tank", 19, 4),
        (640, 34, "make it whistle", 19, -3),
        (1130, 548, "flip it", 20, -5),
    ],
    arrows=[[(900, 560), (920, 552), (944, 540)]],
    skulls=[(1150, 120, 10)],
    stars=[(360, 250), (944, 440)],
    tag=(476, 486),
    legend=(520, 562),
)

PRODUCT = "Spirez"
TABS = ["PEDAL", "BENT"]
ACTIVE = 1
DEMO = {"Xtal": (0.4, "40 %"), "Addr": (0.25, "25 %"), "Jitter": (0.0, "Off"), "Rot": (0.35, "35 %"),
        "Squeal": (0.5, "50 %"), "Starve": (0.15, "15 %"), "Matrix": (1, ""), "Bend": (1, "")}
