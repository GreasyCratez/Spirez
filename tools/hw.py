"""The Spirez hardware in Blender: materials, the knobs, mini toggles, footswitch, lamp and jacks, shared by
render_pedal.py (the plate) and render_deck.py (the deck's parts). Only Blender imports this. All geometry original.

Sizes are inches. Needs tools/chassis/cap_spun.png (face_paint.py).
"""
import math
from pathlib import Path

import bmesh
import bpy
from mathutils import Matrix, Vector

CHASSIS = Path(__file__).resolve().parent / "chassis"


def srgb(c):
    return tuple(((v / 255.0) / 12.92) if v / 255.0 <= 0.04045 else (((v / 255.0) + 0.055) / 1.055) ** 2.4 for v in c)


def material(name, color, metal=0.0, rough=0.4, coat=0.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    p = m.node_tree.nodes["Principled BSDF"]
    p.inputs["Base Color"].default_value = (*color, 1)
    p.inputs["Metallic"].default_value = metal
    p.inputs["Roughness"].default_value = rough
    if coat:
        p.inputs["Coat Weight"].default_value = coat
        p.inputs["Coat Roughness"].default_value = 0.08
    return m


MATS = {}


def mats():
    if not MATS:
        MATS.update(
            chrome=material("Chrome", (0.84, 0.84, 0.85), 1.0, 0.10),
            bat=material("Toggle bat", (0.80, 0.80, 0.81), 1.0, 0.26),
            nickel=material("Satin nickel", (0.60, 0.60, 0.59), 1.0, 0.30),
            satin=material("Satin button", (0.72, 0.72, 0.70), 0.9, 0.34),
            white=material("White knob plastic", srgb((232, 232, 228)), 0.0, 0.34, 0.25),
            black=material("Black knob", srgb((15, 15, 17)), 0.0, 0.30, 0.45),
            rubber=material("Black plastic", (0.010, 0.010, 0.011), 0.0, 0.45),
            lens=material("Clear lens", srgb((150, 160, 146)), 0.0, 0.06, 1.0))
    return MATS


def setup_gpu(scene):
    scene.render.engine = "CYCLES"
    scene.cycles.use_denoising = True
    prefs = bpy.context.preferences.addons["cycles"].preferences
    for backend in ("OPTIX", "CUDA", "HIP", "METAL"):
        try:
            prefs.compute_device_type = backend
            prefs.refresh_devices()
            if any(dev.type == backend for dev in prefs.devices):
                for dev in prefs.devices:
                    dev.use = dev.type == backend
                scene.cycles.device = "GPU"
                break
        except (TypeError, RuntimeError):
            continue


# ---- primitives ---------------------------------------------------------------------------------------------------
def finish(obj, name, mat, bevel=0.0, segments=4):
    obj.name = name
    obj.data.materials.append(mat)
    if bevel:
        mod = obj.modifiers.new("Rolled edge", "BEVEL")
        mod.width = bevel
        mod.segments = segments
        mod.limit_method = "ANGLE"
        normal = obj.modifiers.new("Machined normals", "WEIGHTED_NORMAL")
        normal.keep_sharp = True
    return obj


def link_mesh(name, bm, loc, smooth=True):
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    if smooth:
        for f in me.polygons:
            f.use_smooth = True
    o = bpy.data.objects.new(name, me)
    o.location = loc
    bpy.context.scene.collection.objects.link(o)
    return o


def cyl(name, loc, r, h, mat, rot=(0, 0, 0), bevel=0.012, n=72):
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=n, radius1=r, radius2=r, depth=h)
    o = link_mesh(name, bm, loc, smooth=False)
    for f in o.data.polygons:
        f.use_smooth = len(f.vertices) == 4 and n > 12
    o.rotation_euler = rot
    return finish(o, name, mat, bevel, 3)


def lathe(name, loc, profile, mat, lobes=0, depth=0.0, seg=240):
    """A turned part from (z, r, weight) rings, closed on top. lobes > 0 cuts that many ribs where the weight is 1."""
    bm = bmesh.new()
    loops = []
    for z, r, kw in profile:
        loop = []
        for i in range(seg):
            a = i * math.tau / seg
            rib = 1.0 - depth * kw * (0.5 - 0.5 * math.cos(lobes * a)) if lobes else 1.0
            loop.append(bm.verts.new((r * rib * math.cos(a), r * rib * math.sin(a), z)))
        loops.append(loop)
    for la, lb in zip(loops, loops[1:]):
        for i in range(seg):
            j = (i + 1) % seg
            bm.faces.new((la[i], la[j], lb[j], lb[i]))
    top = bm.verts.new((0, 0, profile[-1][0]))
    for i in range(seg):
        bm.faces.new((loops[-1][i], loops[-1][(i + 1) % seg], top))
    bm.faces.new(list(reversed(loops[0])))
    o = link_mesh(name, bm, loc)
    o.data.materials.append(mat)
    mod = o.modifiers.new("Crisp edges", "EDGE_SPLIT")
    mod.split_angle = math.radians(40)
    return o


def spun_material(rc):
    """The spun-aluminium top: face_paint.py's bow-tie and lathe rings, projected on a disc of radius rc."""
    key = "Spun %.4f" % rc
    if key in bpy.data.materials:
        return bpy.data.materials[key]
    m = material(key, (1, 1, 1), 0.55, 0.30, 0.15)
    nt = m.node_tree
    bsdf = nt.nodes["Principled BSDF"]
    tc = nt.nodes.new("ShaderNodeTexCoord")
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.inputs["Location"].default_value = (0.5, 0.5, 0)
    mp.inputs["Scale"].default_value = (0.5 / rc, 0.5 / rc, 1)
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = bpy.data.images.load(str(CHASSIS / "cap_spun.png"), check_existing=True)
    tex.extension = "EXTEND"
    nt.links.new(tc.outputs["Object"], mp.inputs["Vector"])
    nt.links.new(mp.outputs["Vector"], tex.inputs["Vector"])
    nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    return m


def spun_disc(name, x, y, z, rc):
    cyl(name, (x, y, z), rc, 0.030, spun_material(rc), bevel=0.006, n=72)
    return z + 0.015


# ---- knobs: each returns (top z, pointer z) -----------------------------------------------------------------------
def white_knob(name, x, y, z0, R, rc, h):
    """White knurled skirt, a smooth rounded shoulder, a spun-aluminium insert."""
    M = mats()
    cyl("Pot nut " + name, (x, y, z0 + 0.012), R * 0.72, 0.024, M["nickel"], bevel=0.004, n=6)
    b = z0 + 0.018
    prof = [(0.0, R * 0.97, 1), (0.02 * h, R, 1), (0.70 * h, R * 0.99, 1), (0.74 * h, R * 0.97, 0.3), (0.80 * h, R * 0.93, 0),
            (0.92 * h, R * 0.91, 0), (0.985 * h, R * 0.85, 0), (h, max(rc * 1.02, R * 0.78), 0)]
    lathe(name + " body", (x, y, b), prof, M["white"], lobes=56, depth=0.045)
    top = spun_disc(name + " cap", x, y, b + h + 0.006, rc)
    return top, b + h * 0.98


def rotary_knob(name, x, y, z0, R, rc, h):
    """The white fluted program knob: ten soft lobes."""
    M = mats()
    cyl("Pot nut " + name, (x, y, z0 + 0.012), R * 0.70, 0.024, M["nickel"], bevel=0.004, n=6)
    b = z0 + 0.018
    prof = [(0.0, R * 0.98, 1), (0.04 * h, R, 1), (0.70 * h, R * 0.985, 1), (0.88 * h, R * 0.95, 0.85),
            (0.97 * h, R * 0.89, 0.55), (h, R * 0.82, 0.25)]
    lathe(name + " body", (x, y, b), prof, M["white"], lobes=10, depth=0.13)
    top = spun_disc(name + " cap", x, y, b + h + 0.004, rc)
    return top, b + h + 0.004


def level_knob(name, x, y, z0, R, rc, h):
    """The big black fluted knob with its silver top."""
    M = mats()
    cyl("Pot nut " + name, (x, y, z0 + 0.012), R * 0.62, 0.024, M["nickel"], bevel=0.004, n=6)
    b = z0 + 0.018
    prof = [(0.0, R * 0.97, 1), (0.03 * h, R, 1), (0.62 * h, R * 0.985, 1), (0.76 * h, R * 0.95, 0.7),
            (0.84 * h, R * 0.89, 0.2), (0.87 * h, R * 0.85, 0), (0.87 * h, max(rc * 1.20, R * 0.78), 0),
            (0.97 * h, max(rc * 1.14, R * 0.74), 0), (h, rc * 1.06, 0)]
    lathe(name + " body", (x, y, b), prof, M["black"], lobes=14, depth=0.09)
    top = spun_disc(name + " cap", x, y, b + h + 0.008, rc)
    return top, b + h


# ---- switches, lamp, jacks ----------------------------------------------------------------------------------------
def toggle_base(name, x, y, z0, s=1.0):
    M = mats()
    cyl(name + " washer", (x, y, z0 + 0.010 * s), 0.150 * s, 0.020 * s, M["nickel"], bevel=0.004, n=48)
    cyl(name + " nut", (x, y, z0 + 0.050 * s), 0.126 * s, 0.066 * s, M["chrome"], (0, 0, math.radians(8)), bevel=0.010, n=6)
    cyl(name + " bushing", (x, y, z0 + 0.105 * s), 0.070 * s, 0.060 * s, M["chrome"], bevel=0.010, n=48)


def toggle_bat(name, x, y, z0, up, s=1.0):
    """The bat leaning toward the back (up) or the front; returns its objects."""
    M = mats()
    ang = math.radians(32 if up else -32)
    pivot = Vector((x, y, z0 + 0.115 * s))
    axis = Vector((0.0, math.sin(ang), math.cos(ang)))
    length = 0.215 * s
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=48, radius1=0.040 * s, radius2=0.058 * s, depth=length)
    rod = link_mesh(name + " bat", bm, pivot + axis * (length / 2), smooth=False)
    for f in rod.data.polygons:
        f.use_smooth = len(f.vertices) == 4
    rod.rotation_euler = axis.to_track_quat("Z", "Y").to_euler()
    rod.data.materials.append(M["bat"])
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=48, v_segments=24, radius=0.060 * s)
    tip = link_mesh(name + " tip", bm, pivot + axis * length)
    tip.data.materials.append(M["bat"])
    return [rod, tip]


def toggle_bat3(name, x, y, z0, pos, s=1.0):
    """A three-position bat: pos -1 leans to the left, 0 stands straight up, +1 leans to the right."""
    M = mats()
    ang = math.radians(30 * pos)
    pivot = Vector((x, y, z0 + 0.115 * s))
    axis = Vector((math.sin(ang), 0.0, math.cos(ang)))
    length = 0.215 * s
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=48, radius1=0.040 * s, radius2=0.058 * s, depth=length)
    rod = link_mesh(name + " bat", bm, pivot + axis * (length / 2), smooth=False)
    for f in rod.data.polygons:
        f.use_smooth = len(f.vertices) == 4
    rod.rotation_euler = axis.to_track_quat("Z", "Y").to_euler()
    rod.data.materials.append(M["bat"])
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=48, v_segments=24, radius=0.060 * s)
    tip = link_mesh(name + " tip", bm, pivot + axis * length)
    tip.data.materials.append(M["bat"])
    return [rod, tip]


def footswitch(name, x, y, z0, R):
    M = mats()
    cyl(name + " washer", (x, y, z0 + 0.012), R, 0.024, M["nickel"], bevel=0.006)
    lathe(name + " collar", (x, y, z0 + 0.02), [(0.0, R * 0.88, 0), (0.09, R * 0.88, 0), (0.125, R * 0.82, 0),
                                                 (0.13, R * 0.66, 0), (0.06, R * 0.62, 0)], M["chrome"])
    lathe(name + " button", (x, y, z0 + 0.05), [(0.0, R * 0.54, 0), (0.17, R * 0.54, 0), (0.205, R * 0.50, 0),
                                                 (0.225, R * 0.34, 0), (0.232, R * 0.12, 0)], M["satin"])


def lamp(name, x, y, z0, r_out, r_lens):
    """A chrome bezel round a clear lens; returns the lens top z."""
    M = mats()
    lathe(name + " bezel", (x, y, z0), [(0.0, r_out, 0), (0.030, r_out * 0.97, 0), (0.048, r_out * 0.82, 0),
                                        (0.046, r_lens * 1.08, 0), (0.014, r_lens * 1.04, 0)], M["chrome"], seg=96)
    lathe(name + " lens", (x, y, z0 + 0.008), [(0.0, r_lens, 0), (0.022, r_lens, 0), (0.048, r_lens * 0.82, 0),
                                               (0.064, r_lens * 0.45, 0)], M["lens"], seg=96)
    return z0 + 0.072


def back_jack(name, x, y_edge, z):
    """A jack on the top edge of the box: washer, hex nut, sleeve, pointing to the back."""
    M = mats()
    rot = (math.pi / 2, 0, 0)
    cyl(name + " washer", (x, y_edge + 0.008, z), 0.235, 0.018, M["rubber"], rot, bevel=0.004)
    cyl(name + " nut", (x, y_edge + 0.060, z), 0.215, 0.090, M["chrome"], rot, bevel=0.014, n=6)
    cyl(name + " sleeve", (x, y_edge + 0.195, z), 0.150, 0.200, M["nickel"], rot, bevel=0.018)
    cyl(name + " lip", (x, y_edge + 0.300, z), 0.162, 0.035, M["chrome"], rot, bevel=0.010)
