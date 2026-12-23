"""Spirez face geometry, shared by the painter (face_paint.py), the 3D bake (render_pedal.py, render_deck.py) and
make_skin.py. No dependencies.

Positions are "face px": 200 to the inch, origin at the box's top left corner, the box 850 x 925 (4.25 x 4.625 in),
measured off a straight-on product photo of the pedal this is modelled on (seen in a browser, never stored or
shipped). Model space (Blender): inches, x to the right, y to the back (top of the pedal), z up, origin under the box's
centre.
"""
BX0, BY0, BX1, BY1 = 0, 0, 850, 925                    # the box
BW, BH = BX1 - BX0, BY1 - BY0
PED_W = 4.25                                           # inches across
UNIT = PED_W / BW                                      # inches per face px
PED_L = BH * UNIT                                      # 4.625 long
H = 1.22                                               # the box's height
CORNER = 34 * UNIT                                     # the die-cast corner radius

# the flat print is painted at SC screen px per face px (616 px tall), supersampled PS times
SC = 616.0 / BH
FACE_W, FACE_H = int(round(BW * SC)), 616
PS = 4

LENGTH_C, FREQ_C = (174, 176), (676, 176)              # the two big knobs
D_BIG, D_BIG_CAP = 192, 112
MIX_C, PRESET_C, FILTER_C = (167, 436), (425, 436), (683, 436)
D_SMALL, D_SMALL_CAP = 140, 82
MODE_C = (425, 196)                                    # the MAN | ENV | LFO toggle (it leans left / stands / leans right)
PRESET_ANG = [-120 + 30 * k for k in range(9)]         # Live, 1..8: degrees clockwise from 12 o'clock
PRESET_RING = 104                                      # radius of the printed numbers
LED_STRETCH, LED_ACTIVE = (122, 694), (728, 694)
FS_STRETCH, FS_ACTIVE = (112, 806), (738, 806)
D_FS = 112
JACK_X = (150, 292, 558, 700)                          # the four jacks on the top edge
DC_X = 425

# face knobs: parameter name -> (centre, diameter, cap diameter, kind, height in inches)
KNOBS = {
    "Length": (LENGTH_C, D_BIG, D_BIG_CAP, "big", 0.50),
    "Frequency": (FREQ_C, D_BIG, D_BIG_CAP, "big", 0.50),
    "Mix": (MIX_C, D_SMALL, D_SMALL_CAP, "small", 0.44),
    "Preset": (PRESET_C, D_SMALL, D_SMALL_CAP, "small", 0.44),
    "Filter": (FILTER_C, D_SMALL, D_SMALL_CAP, "small", 0.44),
}
TOGGLES = {"Mode": MODE_C}
FOOT = {"Stretch": (FS_STRETCH, LED_STRETCH), "Activate": (FS_ACTIVE, LED_ACTIVE)}


def model_xy(px, py):
    """Face px -> model x, y."""
    return (px - (BX0 + BX1) / 2.0) * UNIT, ((BY0 + BY1) / 2.0 - py) * UNIT


def face_xy(px, py):
    """Face px -> the flat print's screen px."""
    return (px - BX0) * SC, (py - BY0) * SC
