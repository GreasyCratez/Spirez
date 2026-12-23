"""Optional art bake: blender -b -P tools/render_pedal.py [-- --draft] [-- --desk] [-- --dry] (Blender 5.x), after
python tools/face_paint.py and python tools/desk_wood.py.

The normal MPC build uses this script's checked-in results in tools/chassis/: pedal.png (the colour plate, 1280 x 628,
RGBA on a transparent film with the pedal's own shadow; make_skin.py lays it over the desk), desk.png (--desk: the
butcher-block desk alone under the same lights), anchors.json (where every live control sits on the screen) and the
Mode toggle's patches (tog_mode_<0|1|2>.png: Man, Env, LFO). --dry prints where the box lands and renders nothing.
All geometry, materials and lighting are original. Positions are in inches (face_geom.py).
Same route as Slicez 0.2.0 (handbook references/pedal-3d-process.md), the desk after Prismz 0.1.1 (desk-and-margins.md).
"""
import json
import math
import sys
from pathlib import Path

import bmesh
import bpy
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Vector

TOOLS = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS))
import face_geom as G  # noqa: E402
import hw  # noqa: E402

ARGS = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
DRAFT, DESK, DRY = "--draft" in ARGS, "--desk" in ARGS, "--dry" in ARGS
OUT = TOOLS / "chassis"
SW, SH = 1280, 628


def arg(name, default):
    return float(next((a.split("=")[1] for a in ARGS if a.startswith("--%s=" % name)), default))


TILT = math.radians(arg("tilt", 13.0))
DIST = arg("dist", 27.8)
LENS = arg("lens", 90.0)
CAMX = arg("camx", 3.00)
SHX = arg("shx", 0.0)
SHY = arg("shy", 0.0047)
KEY = arg("key", 0.92)

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
hw.setup_gpu(scene)
scene.cycles.samples = 24 if DRAFT else 220
scene.render.resolution_x, scene.render.resolution_y = SW, SH
scene.render.resolution_percentage = 100
scene.render.film_transparent = not DESK
scene.render.image_settings.color_mode = "RGB" if DESK else "RGBA"
scene.world = bpy.data.worlds.new("Soft studio")
scene.world.use_nodes = True
scene.world.node_tree.nodes["Background"].inputs[0].default_value = (0.42, 0.42, 0.44, 1)
scene.world.node_tree.nodes["Background"].inputs[1].default_value = 0.35
scene.view_settings.view_transform = "Standard"
scene.view_settings.look = "None"
M = hw.mats()


# ---- the box: teal sparkle paint, the cream print screened on its top -- -------------------------------------------
def paint_material():
    """face.png projected straight down onto the top (where the normal points up), plain teal on the walls; a fine
    grain in the bare paint, a smoother skin where the cream ink is (face_mask.png), a clear coat over it all."""
    m = bpy.data.materials.new("Teal sparkle coat")
    m.use_nodes = True
    nt = m.node_tree
    bsdf = nt.nodes["Principled BSDF"]
    n = nt.nodes.new
    tc = n("ShaderNodeTexCoord")
    mp = n("ShaderNodeMapping")
    mp.inputs["Location"].default_value = (0.5, 0.5, 0)
    mp.inputs["Scale"].default_value = (1.0 / G.PED_W, 1.0 / G.PED_L, 1)
    tex = n("ShaderNodeTexImage")
    tex.image = bpy.data.images.load(str(OUT / "face.png"))
    tex.extension = "EXTEND"
    tex.interpolation = "Cubic"
    ink = n("ShaderNodeTexImage")
    ink.image = bpy.data.images.load(str(OUT / "face_mask.png"))
    ink.image.colorspace_settings.name = "Non-Color"
    ink.extension = "EXTEND"
    geo = n("ShaderNodeNewGeometry")
    sep = n("ShaderNodeSeparateXYZ")
    top = n("ShaderNodeMapRange")
    top.inputs["From Min"].default_value = 0.55
    top.inputs["From Max"].default_value = 0.90
    mixc = n("ShaderNodeMix")
    mixc.data_type = "RGBA"
    mixc.inputs["A"].default_value = (*hw.srgb((17, 112, 142)), 1)
    nt.links.new(tc.outputs["Object"], mp.inputs["Vector"])
    nt.links.new(mp.outputs["Vector"], tex.inputs["Vector"])
    nt.links.new(mp.outputs["Vector"], ink.inputs["Vector"])
    nt.links.new(geo.outputs["Normal"], sep.inputs["Vector"])
    nt.links.new(sep.outputs["Z"], top.inputs["Value"])
    nt.links.new(top.outputs["Result"], mixc.inputs["Factor"])
    nt.links.new(tex.outputs["Color"], mixc.inputs["B"])
    nt.links.new(mixc.outputs["Result"], bsdf.inputs["Base Color"])
    inktop = n("ShaderNodeMath")
    inktop.operation = "MULTIPLY"
    nt.links.new(ink.outputs["Color"], inktop.inputs[0])
    nt.links.new(top.outputs["Result"], inktop.inputs[1])
    rough = n("ShaderNodeMapRange")
    rough.inputs["To Min"].default_value = 0.34
    rough.inputs["To Max"].default_value = 0.45
    nt.links.new(inktop.outputs["Value"], rough.inputs["Value"])
    nt.links.new(rough.outputs["Result"], bsdf.inputs["Roughness"])
    spec = n("ShaderNodeMapRange")
    spec.inputs["To Min"].default_value = 0.16
    spec.inputs["To Max"].default_value = 0.22
    nt.links.new(inktop.outputs["Value"], spec.inputs["Value"])
    nt.links.new(spec.outputs["Result"], bsdf.inputs["Specular IOR Level"])
    # the sand texture: fine noise, stronger in the bare paint than under the ink
    noise = n("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 62
    noise.inputs["Detail"].default_value = 1.0
    nt.links.new(tc.outputs["Object"], noise.inputs["Vector"])
    strength = n("ShaderNodeMapRange")
    strength.inputs["To Min"].default_value = 0.14
    strength.inputs["To Max"].default_value = 0.06
    nt.links.new(inktop.outputs["Value"], strength.inputs["Value"])
    bump = n("ShaderNodeBump")
    bump.inputs["Distance"].default_value = 0.016
    nt.links.new(strength.outputs["Result"], bump.inputs["Strength"])
    nt.links.new(noise.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    bsdf.inputs["Coat Weight"].default_value = 0.35
    bsdf.inputs["Coat Roughness"].default_value = 0.18
    return m


def die_cast(name, w, l, h, corner, edge, mat):
    """A rounded-rectangle prism in world coordinates (origin at 0, so the print projects by x, y), rolled top edge."""
    bm = bmesh.new()
    pts = []
    for cx, cy, a0 in ((w / 2 - corner, l / 2 - corner, 0), (-w / 2 + corner, l / 2 - corner, 90),
                       (-w / 2 + corner, -l / 2 + corner, 180), (w / 2 - corner, -l / 2 + corner, 270)):
        for i in range(17):
            a = math.radians(a0 + 90 * i / 16)
            pts.append((cx + corner * math.cos(a), cy + corner * math.sin(a)))
    bot = [bm.verts.new((x, y, 0.0)) for x, y in pts]
    top = [bm.verts.new((x, y, h)) for x, y in pts]
    for i in range(len(pts)):
        j = (i + 1) % len(pts)
        bm.faces.new((bot[i], bot[j], top[j], top[i]))
    bm.faces.new(top)
    bm.faces.new(list(reversed(bot)))
    o = hw.link_mesh(name, bm, (0, 0, 0))
    o.data.materials.append(mat)
    mod = o.modifiers.new("Rolled edge", "BEVEL")
    mod.width = edge
    mod.segments = 10
    mod.limit_method = "ANGLE"
    mod.angle_limit = math.radians(40)
    nrm = o.modifiers.new("Normals", "WEIGHTED_NORMAL")
    nrm.keep_sharp = True
    return o


H = G.H
die_cast("Die-cast box", G.PED_W, G.PED_L, H, G.CORNER, 0.085, paint_material())

# ---- the butcher-block desk (tools/desk_wood.py); the pedal's shadow catcher, or with --desk the page background ---
TABLE_W, TABLE_H, TABLE_CX = 18.0, 10.0, CAMX
wood = bpy.data.materials.new("Butcher block")
wood.use_nodes = True
wn = wood.node_tree
wb = wn.nodes["Principled BSDF"]
wtc = wn.nodes.new("ShaderNodeTexCoord")
wmp = wn.nodes.new("ShaderNodeMapping")
wmp.inputs["Location"].default_value = (0.5 - TABLE_CX / TABLE_W, 0.5, 0)
wmp.inputs["Scale"].default_value = (1.0 / TABLE_W, 1.0 / TABLE_H, 1)
wcol = wn.nodes.new("ShaderNodeTexImage")
wcol.image = bpy.data.images.load(str(OUT / "desk_albedo.png"))
wcol.interpolation = "Cubic"
whgt = wn.nodes.new("ShaderNodeTexImage")
whgt.image = bpy.data.images.load(str(OUT / "desk_height.png"))
whgt.image.colorspace_settings.name = "Non-Color"
wbump = wn.nodes.new("ShaderNodeBump")
wbump.inputs["Strength"].default_value = 0.22
wbump.inputs["Distance"].default_value = 0.012
wrough = wn.nodes.new("ShaderNodeMapRange")
wrough.inputs["To Min"].default_value = 0.68
wrough.inputs["To Max"].default_value = 0.50
wn.links.new(wtc.outputs["Object"], wmp.inputs["Vector"])
wn.links.new(wmp.outputs["Vector"], wcol.inputs["Vector"])
wn.links.new(wmp.outputs["Vector"], whgt.inputs["Vector"])
wn.links.new(wcol.outputs["Color"], wb.inputs["Base Color"])
wn.links.new(whgt.outputs["Color"], wbump.inputs["Height"])
wn.links.new(wbump.outputs["Normal"], wb.inputs["Normal"])
wn.links.new(whgt.outputs["Color"], wrough.inputs["Value"])
wn.links.new(wrough.outputs["Result"], wb.inputs["Roughness"])
wb.inputs["Coat Weight"].default_value = 0.10
wb.inputs["Coat Roughness"].default_value = 0.34
bpy.ops.mesh.primitive_plane_add(size=80, location=(0, 0, 0))
desk = bpy.context.object
desk.name = "Desk"
desk.data.materials.append(wood)
desk.is_shadow_catcher = not DESK

# ---- knobs ---------------------------------------------------------------------------------------------------------
BUILD = {"big": hw.level_knob, "small": hw.level_knob}       # the black fluted knob with its spun top, two sizes
knobs = {}
for name, ((px, py), d, cap, kind, h) in G.KNOBS.items():
    x, y = G.model_xy(px, py)
    R, rc = d / 2 * G.UNIT, cap / 2 * G.UNIT
    ztop, zp = BUILD[kind](name, x, y, H, R, rc, h)
    knobs[name] = (x, y, R, ztop, zp)

# ---- toggles (nuts here, bats per position below), lamp, footswitch, jacks ------------------------------------------
TOG = {}
for name, (px, py) in G.TOGGLES.items():
    x, y = G.model_xy(px, py)
    hw.toggle_base(name, x, y, H)
    TOG[name] = (x, y)
LENS_R = 0.080
FS_R = G.D_FS / 2 * G.UNIT
FOOT = {}
for name, (fs, led) in G.FOOT.items():
    fx, fy = G.model_xy(*fs)
    lx, ly = G.model_xy(*led)
    hw.footswitch(name + " footswitch", fx, fy, H, FS_R)
    FOOT[name] = (fx, fy, lx, ly, hw.lamp(name + " lamp", lx, ly, H, 0.128, LENS_R))
for i, px in enumerate(G.JACK_X):
    hw.back_jack("Jack %d" % i, G.model_xy(px, G.BY0)[0], G.PED_L / 2, 0.80)
dx = G.model_xy(G.DC_X, G.BY0)[0]
hw.cyl("DC socket", (dx, G.PED_L / 2 + 0.05, 0.80), 0.17, 0.11, M["rubber"], (math.pi / 2, 0, 0), bevel=0.02)


def area(name, loc, power, color, size, height, aim=(0, 0, 1.0)):
    bpy.ops.object.light_add(type="AREA", location=loc)
    ob = bpy.context.object
    ob.name = name
    ob.rotation_euler = (Vector(aim) - ob.location).to_track_quat("-Z", "Y").to_euler()
    ob.data.energy = power
    ob.data.color = color
    ob.data.shape = "RECTANGLE"
    ob.data.size = size
    ob.data.size_y = height


area("Key softbox", (-7.5, 4.0, 12), 1500 * KEY, (1.0, 0.97, 0.92), 9, 7)
area("Front fill", (1.5, -11, 7.0), 420 * KEY, (1.0, 0.98, 0.95), 10, 3)
area("Right edge", (9, 1, 5.5), 420 * KEY, (0.86, 0.92, 1.0), 4, 6)
area("Back strip", (0, 11, 7.0), 380 * KEY, (1.0, 0.92, 0.82), 10, 1.2)
area("Overhead reflector", (0.5, 7.0, 19.0), 320 * KEY, (1.0, 0.98, 0.95), 12, 9, aim=(0, 0, 0))

# camera: in front of and above the pedal; it looks past the pedal's right side, so the right wall shows
target = Vector((CAMX, 0.04, H * 0.55))
bpy.ops.object.camera_add(location=target + Vector((0, -math.sin(TILT) * DIST, math.cos(TILT) * DIST)))
cam = bpy.context.object
cam.rotation_euler = (target - cam.location).to_track_quat("-Z", "Y").to_euler()
cam.data.type = "PERSP"
cam.data.lens = LENS
cam.data.shift_x = SHX
cam.data.shift_y = SHY
scene.camera = cam
bpy.context.view_layer.update()


def pixel(pos):
    v = world_to_camera_view(scene, cam, Vector(pos))
    return [round(SW * v.x, 2), round(SH * (1 - v.y), 2)]


def disc(x, y, z, r):
    """A circle's centre and its radius points, as screen pixels: c, ex (to the right), ey (to the back)."""
    return dict(c=pixel((x, y, z)), ex=pixel((x + r, y, z)), ey=pixel((x, y + r, z)))


layout = {"knobs": {}}
for name, (x, y, R, ztop, zp) in knobs.items():
    layout["knobs"][name] = dict(top=disc(x, y, ztop, R), ptr=disc(x, y, zp, R))
layout["foot"] = {name: dict(led=disc(lx, ly, lz - 0.016, LENS_R), sw=disc(fx, fy, H + 0.20, FS_R))
                  for name, (fx, fy, lx, ly, lz) in FOOT.items()}
corners3 = [G.model_xy(px, py) for px, py in ((G.BX0, G.BY0), (G.BX1, G.BY0), (G.BX1, G.BY1), (G.BX0, G.BY1))]
layout["face_quad"] = [pixel((x, y, H)) for x, y in corners3]                    # tl tr br bl of the photo's box
box_pts = [pixel((sx * G.PED_W / 2, sy * G.PED_L / 2, z)) for sx in (-1, 1) for sy in (-1, 1) for z in (0, H)]
box_pts += [pixel((G.model_xy(px, G.BY0)[0], G.PED_L / 2 + 0.33, 0.80)) for px in G.JACK_X]
layout["box"] = [min(p[0] for p in box_pts), min(p[1] for p in box_pts), max(p[0] for p in box_pts), max(p[1] for p in box_pts)]
TPW, TPH = 72, 72                                     # a toggle's patch, whole screen pixels
layout["toggles"] = {}
for name, (x, y) in TOG.items():
    c = pixel((x, y, H + 0.12))
    gx, gy = int(round(c[0])), int(round(c[1]))
    layout["toggles"][name] = dict(c=c, patch=[gx - TPW // 2, gy - TPH // 2, TPW, TPH])
print("BOX", layout["box"])
if DRY:
    sys.exit(0)

bats = {name: [hw.toggle_bat3("%s %d" % (name, k), x, y, H, k - 1) for k in range(3)] for name, (x, y) in TOG.items()}


def show(positions):
    """positions: name -> 0 (left: Man), 1 (centre: Env) or 2 (right: LFO)."""
    for name, pair in bats.items():
        for k, objs in enumerate(pair):
            for o in objs:
                o.hide_render = k != positions[name]


if DESK:
    for ob in scene.objects:
        if ob.type == "MESH" and ob is not desk:
            ob.hide_render = True
    scene.render.filepath = str(OUT / ("desk_draft.png" if DRAFT else "desk.png"))
    bpy.ops.render.render(write_still=True)
    sys.exit(0)

(OUT / "anchors.json").write_text(json.dumps(layout, indent=1) + "\n")
show({name: 0 for name in TOG})
scene.render.filepath = str(OUT / ("pedal_draft.png" if DRAFT else "pedal.png"))
bpy.ops.render.render(write_still=True)

# each toggle in each position, as a patch of whole screen pixels that lines up with the plate
if not DRAFT:
    scene.render.use_border = True
    scene.render.use_crop_to_border = True
    for name in TOG:
        x0, y0, pw, ph = layout["toggles"][name]["patch"]
        scene.render.border_min_x = (x0 + 0.01) / SW
        scene.render.border_max_x = (x0 + pw + 0.01) / SW
        scene.render.border_min_y = (SH - y0 - ph + 0.01) / SH
        scene.render.border_max_y = (SH - y0 + 0.01) / SH
        for pos in (0, 1, 2):
            show({n: (pos if n == name else 0) for n in TOG})
            scene.render.filepath = str(OUT / ("tog_%s_%d.png" % (name.split()[0].lower(), pos)))
            bpy.ops.render.render(write_still=True)
