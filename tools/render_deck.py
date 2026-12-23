"""Optional art bake: blender -b -P tools/render_deck.py [-- --draft] (Blender 5.x), after python tools/face_paint.py.

The control deck's parts, the pedal's own hardware (hw.py) seen from above (orthographic, tilted 12 degrees), each on a
transparent film with its soft shadow: tools/chassis/deck_big.png, deck_small.png (knobs without pointers; make_skin.py
draws those), deck_mode_0..2.png (the Mode toggle left / centre / right), deck_tog_0.png / deck_tog_1.png (a mini toggle
up / down), deck_fs.png (footswitch),
and deck.json (where each knob's top sits in its picture). The build never calls Blender.
"""
import json
import math
import sys
from pathlib import Path

import bpy
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Vector

TOOLS = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS))
import face_geom as G  # noqa: E402
import hw  # noqa: E402

ARGS = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
DRAFT = "--draft" in ARGS
OUT = TOOLS / "chassis"
RES = 300

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
hw.setup_gpu(scene)
if "--cpu" in ARGS:                 # these small pictures render fine on the processor when the GPU is busy
    scene.cycles.device = "CPU"
scene.cycles.samples = 24 if DRAFT else 160
scene.render.resolution_x = scene.render.resolution_y = RES
scene.render.film_transparent = True
scene.render.image_settings.color_mode = "RGBA"
scene.world = bpy.data.worlds.new("Soft studio")
scene.world.use_nodes = True
scene.world.node_tree.nodes["Background"].inputs[0].default_value = (0.42, 0.42, 0.44, 1)
scene.world.node_tree.nodes["Background"].inputs[1].default_value = 0.40
scene.view_settings.view_transform = "Standard"
M = hw.mats()

bpy.ops.mesh.primitive_plane_add(size=40, location=(0, 0, 0))
bpy.context.object.is_shadow_catcher = True
FLOOR = bpy.context.object


def area(name, loc, power, color, size, aim=(0, 0, 0)):
    bpy.ops.object.light_add(type="AREA", location=loc)
    ob = bpy.context.object
    ob.name = name
    ob.rotation_euler = (Vector(aim) - ob.location).to_track_quat("-Z", "Y").to_euler()
    ob.data.energy = power
    ob.data.color = color
    ob.data.size = size


area("Key", (-4.0, 3.0, 6), 360, (1.0, 0.97, 0.92), 4)
area("Fill", (1.5, -5, 4), 90, (1.0, 0.98, 0.95), 4)
area("Rim", (4, 2, 3), 80, (0.86, 0.92, 1.0), 3)
area("Over", (0, 3, 8), 110, (1.0, 0.98, 0.95), 6)

TILT = math.radians(12)
bpy.ops.object.camera_add(location=(0, -math.sin(TILT) * 20, math.cos(TILT) * 20))
cam = bpy.context.object
cam.rotation_euler = (Vector((0, 0, 0)) - cam.location).to_track_quat("-Z", "Y").to_euler()
cam.data.type = "ORTHO"
scene.camera = cam
KEEP = set(scene.objects)


def pixel(pos):
    v = world_to_camera_view(scene, cam, Vector(pos))
    return [round(RES * v.x, 2), round(RES * (1 - v.y), 2)]


layout = {}


def shot(name, scale):
    cam.data.ortho_scale = scale
    bpy.context.view_layer.update()
    scene.render.filepath = str(OUT / (name + ".png"))
    bpy.ops.render.render(write_still=True)


def clear():
    for o in list(scene.objects):
        if o not in KEEP:
            bpy.data.objects.remove(o, do_unlink=True)


def knob(name, build, params, frame=1.45):
    (d, cap, h) = params
    R, rc = d / 2 * G.UNIT, cap / 2 * G.UNIT
    ztop, zp = build(name, 0.0, 0.0, 0.0, R, rc, h)
    cam.data.ortho_scale = R * 2 * frame
    bpy.context.view_layer.update()
    layout[name] = dict(c=pixel((0, 0, zp)), ex=pixel((R, 0, zp)), ey=pixel((0, R, zp)))
    shot(name, R * 2 * frame)
    clear()


knob("deck_big", hw.level_knob, (G.D_BIG, G.D_BIG_CAP, 0.50), 1.22)
knob("deck_small", hw.level_knob, (G.D_SMALL, G.D_SMALL_CAP, 0.44), 1.28)
for pos in (0, 1, 2):                                  # the Mode toggle: left (Man), centre (Env), right (LFO)
    hw.toggle_base("t", 0.0, 0.0, 0.0)
    hw.toggle_bat3("t", 0.0, 0.0, 0.0, pos - 1)
    shot("deck_mode_%d" % pos, 0.66)
    clear()
for pos in (0, 1):                                     # a two-position toggle (Tails): up, down
    hw.toggle_base("t", 0.0, 0.0, 0.0)
    hw.toggle_bat("t", 0.0, 0.0, 0.0, pos == 0)
    shot("deck_tog_%d" % pos, 0.66)
    clear()
R = G.D_FS / 2 * G.UNIT
hw.footswitch("f", 0.0, 0.0, 0.0, R)
shot("deck_fs", R * 2 * 1.35)
clear()
(OUT / "deck.json").write_text(json.dumps(layout, indent=1) + "\n")
print("deck parts rendered")
