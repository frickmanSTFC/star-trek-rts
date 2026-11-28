"""Prefab Habitat (`prefab_habitat`), Dawn of Warp era. MOCKUP stage: only the basic version (--mark 0) exists.

A pre-warp expedition's first home, as the RTS camera sees it from the front: one pressurised cylinder shipped down in a
drop ship and set on jack legs over a landing mat; a boxy airlock porch with steps; portholes; an air handler with
exposed ducts; a water tank; two solar wings on a frame; an antenna mast with a beacon; crates. White paint and
Shuttle orange, like the era's drop ships.

Frame (building_kit.py): Blender +Z up, front toward -Y (= Godot +Z); 1 unit = 1 world unit. Footprint radius 7.

Run:
  /home/user/.bpyvenv/bin/python blender/build_habitat.py --mark 0 --preview blender/previews/habitat --shots hero,game
"""
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import building_kit as K  # noqa: E402
from building_kit import MT, P, bx, zcyl, sphere, empty, railing, bent_pipe, grating, diamond_plate, cylinder, torus, beam  # noqa: E402
import bmesh  # noqa: E402

MARK = int(K.arg("--mark", "0"))
CFG = K.setup("prefab_habitat")
CFG["id"] = f"prefab_habitat-mk{MARK}"

MAT_Z = 0.12                 # top of the landing mat
R = 1.5                      # module radius
LEN = 6.6                    # module length (along X)
CZ = MAT_Z + 0.75 + R        # module axis height
MOD_Y = 0.6                  # module axis y
PIECES = ["Mat", "Cradles", "Module", "Airlock", "Utilities", "Solar", "Mast"]


def materials():
    K.materials()
    for key, colour in (("hull", (0.9, 0.9, 0.87)), ("panel", (0.72, 0.73, 0.74)), ("accent", (0.86, 0.33, 0.07))):
        MT[key].node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (*colour, 1.0)
        MT[key]["colour"] = colour
    K.mat("solar", "Solar", (0.03, 0.05, 0.14), 0.6, 0.18, coat=1.0)
    K.mat("foil", "Foil", (0.8, 0.62, 0.25), 0.9, 0.35, textured=True)
    K.mat("mat", "Mat", (0.33, 0.32, 0.3), 0.3, 0.7, textured=True)
    K.mat("water", "TankBlue", (0.16, 0.36, 0.7), 0.2, 0.45, textured=True)


def ring_x(name, r, minor, x, mat, g, y=MOD_Y, z=CZ):
    o = torus(name, r, minor, (x, y, z), mat, g, segs=28)
    o.rotation_euler = (0, math.pi / 2, 0)
    return o


def outline(w, h, r, segs=6):
    """A w x h rectangle with corners rounded to r, as (x, z) points counter-clockwise."""
    pts = []
    for cx, cz, a0 in ((w / 2 - r, h / 2 - r, 0), (-w / 2 + r, h / 2 - r, 90), (-w / 2 + r, -h / 2 + r, 180), (w / 2 - r, -h / 2 + r, 270)):
        for k in range(segs + 1):
            a = math.radians(a0 + 90 * k / segs)
            pts.append((cx + r * math.cos(a), cz + r * math.sin(a)))
    return pts


def rounded_slab(name, w, h, r, t, loc, mat, g, segs=6):
    """A w x h plate with corners rounded to r, standing in the XZ plane, t thick toward -Y from loc."""
    bm = bmesh.new()
    face = bm.faces.new([bm.verts.new((x, 0, z)) for x, z in outline(w, h, r, segs)])
    ext = bmesh.ops.extrude_face_region(bm, geom=[face])
    bmesh.ops.translate(bm, verts=[e for e in ext["geom"] if isinstance(e, bmesh.types.BMVert)], vec=(0, -t, 0))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return K.mesh_object(name, bm, mat, g, loc)


def rounded_ring(name, w, h, r, band, t, loc, mat, g, segs=6):
    """A flat frame band round a w x h rounded opening, t thick from loc toward +Y (into the wall)."""
    bm = bmesh.new()
    rings = [[bm.verts.new((x, y, z)) for x, z in outline(w + 2 * ww, h + 2 * ww, r + ww, segs)] for ww, y in ((band, 0), (0, 0), (0, t), (band, t))]
    n = len(rings[0])
    for a, b in zip(rings, rings[1:] + rings[:1]):
        for k in range(n):
            bm.faces.new((a[k], a[(k + 1) % n], b[(k + 1) % n], b[k]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return K.mesh_object(name, bm, mat, g, loc)


Z0 = CZ - 1.05                      # module floor = airlock floor = porch deck
LOCK_W, LOCK_D, LOCK_H = 1.7, 1.5, 2.15
LOCK_Y = MOD_Y - R - LOCK_D / 2 + 0.35
YF = LOCK_Y - LOCK_D / 2            # airlock front wall
PORCH_D, PORCH_X = 1.35, (-1.8, 1.05)   # deep enough, and wide enough on the hinge side, for the hatch to swing flat


def hatch(p, g, yf, zc, mt):
    """Submarine-style hatch on a wall whose face is at yf, facing -Y: a flat flush frame band round the opening,
    a thick rounded leaf against the wall, red handwheel, two big hinges on the left, latch dogs. The leaf hangs on
    the pivot <p>HatchDoor at the hinge pin (local Z; negative angles swing it outward). mt: frame, leaf, metal,
    valve, window materials."""
    wo, ho, band = 0.44, 0.85, 0.05            # opening half width / half height, frame band width
    rounded_ring(f"{p}DoorFrame", 2 * wo, 2 * ho, 0.25, band, 0.02, P(0, yf - 0.015, zc), mt["frame"], g)
    leaf = [rounded_slab(f"{p}Door", 0.86, 1.68, 0.24, 0.1, P(0, yf - 0.015, zc), mt["leaf"], g)]   # flush with the frame band
    yd = yf - 0.115
    leaf.append(cylinder(f"{p}DoorPortRim", 0.13, 0.04, (0, yd - 0.01, zc + 0.52), mt["frame"], g, axis="Y", segments=16))
    leaf.append(cylinder(f"{p}DoorPort", 0.09, 0.05, (0, yd - 0.015, zc + 0.52), mt["window"], g, axis="Y", segments=16))
    leaf[-1].visible_shadow = False
    zw = zc + 0.08                             # handwheel at chest height
    leaf.append(cylinder(f"{p}WheelStem", 0.035, 0.12, (0, yd - 0.06, zw), mt["metal"], g, axis="Y", segments=10))
    leaf.append(cylinder(f"{p}WheelHub", 0.065, 0.06, (0, yd - 0.12, zw), mt["valve"], g, axis="Y", segments=12))
    leaf.append(torus(f"{p}Wheel", 0.2, 0.026, (0, yd - 0.12, zw), mt["valve"], g, segs=24))
    leaf[-1].rotation_euler = (math.pi / 2, 0, 0)
    for k in range(4):
        a = math.radians(45 + 90 * k)
        leaf.append(beam(f"{p}WheelSpoke{k}", P(0, yd - 0.12, zw), P(0.2 * math.cos(a), yd - 0.12, zw + 0.2 * math.sin(a)), 0.03, mt["valve"], g))
    hinge = P(-wo - band - 0.06, yd - 0.04, zc)  # hinge pin line
    for k, zh in enumerate((zc - 0.52, zc + 0.52)):
        bx(f"{p}HingeMount{k}", (0.16, 0.12, 0.32), P(hinge.x - 0.04, yf - 0.06, zh), mt["frame"], g, 0.01)
        zcyl(f"{p}Hinge{k}", 0.075, zh - 0.17, zh + 0.17, mt["metal"], g, xy=(hinge.x, hinge.y), segs=14, bev=0.015)
        zcyl(f"{p}HingePin{k}", 0.03, zh + 0.17, zh + 0.23, mt["metal"], g, xy=(hinge.x, hinge.y), segs=8)
        leaf.append(bx(f"{p}HingeStrap{k}", (0.55, 0.035, 0.14), P(-0.28, yd - 0.015, zh), mt["metal"], g, 0.01))
        for j in range(3):
            leaf.append(cylinder(f"{p}StrapBolt{k}{j}", 0.022, 0.02, (-0.4 + j * 0.15, yd - 0.04, zh), mt["frame"], g, axis="Y", segments=8))
    # dogs: clamps from the leaf's face back over the frame band
    for k, (x, z, sx, sz) in enumerate(((wo + 0.02, zc - 0.45, 0.14, 0.08), (wo + 0.02, zc + 0.45, 0.14, 0.08),
                                         (0, zc + ho + 0.02, 0.08, 0.14), (0, zc - ho - 0.02, 0.08, 0.14))):
        leaf.append(bx(f"{p}Dog{k}", (sx, 0.12, sz), P(x, yf - 0.06, z), mt["metal"], g, 0.01))
    piv = empty(f"{p}HatchDoor", hinge, g)
    for o in leaf:
        o.parent = piv
        o.location = o.location - hinge
    return piv


def mat_(g):
    bx("LandingMat", (11.0, 10.0, MAT_Z), P(0, 0.3, MAT_Z / 2), MT["mat"], g, 0.03)   # y -4.7 .. 5.3: the solar back legs and the longer stairs fit
    for k in range(10):   # plank seams
        bx(f"MatSeam{k}", (11.0, 0.03, 0.01), P(0, -4.3 + k * 0.98, MAT_Z + 0.004), MT["dark"], g).visible_shadow = False
    K.stripes("MatEdge", P(-2.2, -4.55), P(2.2, -4.55), 0.3, MAT_Z + 0.006, g)
    for k, (x, y) in enumerate([(-6.2, -3.6), (6.2, 2.6), (-5.6, 4.6), (4.2, -5.6), (0.0, 5.6)]):
        K.point(f"AddOnSpot{k}", P(x, y, 0), g)


def cradles(g):
    for k, x in enumerate((-2.3, 0.0, 2.3)):
        bx(f"Saddle{k}", (0.32, 2.5, 0.5), P(x, MOD_Y, CZ - R - 0.05), MT["trim"], g, 0.03)
        bx(f"Skid{k}", (0.5, 3.4, 0.14), P(x, MOD_Y, MAT_Z + 0.07), MT["steel"], g, 0.02)
        for s in (-1, 1):
            zcyl(f"Jack{k}{s}", 0.09, MAT_Z + 0.1, CZ - R - 0.1, MT["steel"], g, xy=(x, MOD_Y + s * 1.35), segs=8)
            beam(f"Brace{k}{s}", P(x, MOD_Y + s * 1.6, MAT_Z + 0.14), P(x, MOD_Y + s * 0.75, CZ - R + 0.2), 0.07, MT["trim"], g)
            zcyl(f"JackPad{k}{s}", 0.2, MAT_Z, MAT_Z + 0.08, MT["hazard"], g, xy=(x, MOD_Y + s * 1.35), segs=10)


def module(g):
    cylinder("Shell", R, LEN, (0, MOD_Y, CZ), MT["hull"], g, axis="X", segments=32)
    for s in (-1, 1):
        cap = sphere(f"EndCap{s}", R * 0.985, (s * LEN / 2, MOD_Y, CZ), MT["hull"], g, 24)
        cap.scale = (0.42, 1, 1)
        ring_x(f"EndRing{s}", R + 0.03, 0.09, s * LEN / 2, MT["accent"], g)
        cylinder(f"Hatch{s}", 0.55, 0.12, (s * (LEN / 2 + R * 0.4), MOD_Y, CZ), MT["trim"], g, axis="X", segments=16)
        cylinder(f"HatchPort{s}", 0.22, 0.14, (s * (LEN / 2 + R * 0.4 + 0.01), MOD_Y, CZ + 0.05), MT["glass"], g, axis="X", segments=12)
    for k, x in enumerate((-2.05, 0.0, 2.05)):   # side ribs between the two portholes of each pair
        ring_x(f"Rib{k}", R + 0.02, 0.055, x, MT["panel"], g)
    # the orange cheat line along the front, portholes over it
    b = math.asin(0.55 / R)   # the line sits 0.55 below the axis; lie it on the hull there
    for k, (x0, x1) in enumerate(((-3.2, -1.0), (1.0, 3.2))):
        bx(f"CheatLine{k}", (x1 - x0, 0.03, 0.2), P((x0 + x1) / 2, MOD_Y - (R + 0.005) * math.cos(b), CZ - (R + 0.005) * math.sin(b)),
           MT["accent"], g, rot=(b, 0, 0)).visible_shadow = False
    for k, x in enumerate((-2.55, -1.55, 1.55, 2.55)):
        a = math.radians(14)   # a little above the equator, so the camera sees them
        y, z = MOD_Y - R * math.cos(a), CZ + R * math.sin(a)
        for nm, r, d, m in (("PortRim", 0.3, 0.1, MT["trim"]), ("Port", 0.22, 0.13, MT["window"])):
            o = cylinder(f"{nm}{k}", r, d, (x, y, z), m, g, axis="Y", segments=14)
            o.rotation_euler.x -= a   # 90° - a points the disc along the hull's normal there
            o.visible_shadow = False
    # roof: walkway, hand rail, radiator, hatch, a foil-wrapped equipment box
    top = CZ + R
    # 0.055 thick: the hull drops 0.041 under the plate's edges, so the edges sit on it and the crown stays under the top
    diamond_plate("RoofWalk", (LEN - 1.0, 0.7, 0.055), P(0, MOD_Y, top - 0.0175), MT["steel"], g)
    railing("RoofRail", [(-LEN / 2 + 0.5, MOD_Y + 0.3), (LEN / 2 - 0.5, MOD_Y + 0.3)], top + 0.01, g, h=0.6, post=1.4)
    bx("Radiator", (2.2, 0.06, 0.9), P(-1.3, MOD_Y + 0.75, top + 0.42), MT["panel"], g, rot=(math.radians(-18), 0, 0))
    for j in range(6):
        bx(f"RadFin{j}", (0.03, 0.09, 0.86), P(-2.3 + j * 0.4, MOD_Y + 0.75, top + 0.42), MT["steel"], g, rot=(math.radians(-18), 0, 0))
    bx("RoofBox", (0.8, 0.6, 0.45), P(2.0, MOD_Y - 0.05, top + 0.2), MT["foil"], g, 0.04)
    zcyl("RoofVent", 0.14, top - 0.1, top + 0.55, MT["steel"], g, xy=(0.9, MOD_Y + 0.05), segs=10)
    zcyl("RoofVentCap", 0.2, top + 0.55, top + 0.62, MT["trim"], g, xy=(0.9, MOD_Y + 0.05), segs=10)
    K.point("RoofSpot0", P(-0.4, MOD_Y, top + 0.05), g)
    K.point("RoofSpot1", P(2.6, MOD_Y, top + 0.05), g)
    K.point("HabLight", P(0, MOD_Y - R - 1.6, 2.6), g)
    K.point("SparkPoint", P(2.0, MOD_Y - 0.4, top + 0.45), g)


def airlock(g):
    w, d, h, y, z0, yf = LOCK_W, LOCK_D, LOCK_H, LOCK_Y, Z0, YF
    bx("LockBody", (w, d, h), P(0, y, z0 + h / 2), MT["hull"], g, 0.06)
    bx("LockRoof", (w + 0.16, d + 0.1, 0.1), P(0, y, z0 + h + 0.05), MT["accent"], g, 0.02)
    bx("LockBand", (w + 0.03, d + 0.03, 0.22), P(0, y, z0 + 0.3), MT["owner"], g)
    hatch("", g, yf, z0 + 0.98, {"frame": MT["trim"], "leaf": MT["panel"], "metal": MT["steel"], "valve": MT["valve"], "window": MT["window"]})
    bx("DoorLamp", (0.7, 0.07, 0.07), P(0, yf - 0.05, z0 + 2.0), MT["lamp"], g).visible_shadow = False
    bx("DoorPad", (0.1, 0.03, 0.16), P(0.72, yf - 0.03, z0 + 1.05), MT["window"], g).visible_shadow = False
    K.marker("SignFront", P(0, yf - 0.04, z0 + h - 0.02), (math.radians(90), 0, 0), 1.5, 0.16, g)
    # porch deck, steps, rails: the deck runs further left (the hinge side) so the hatch can swing flat against the wall
    x0, x1 = PORCH_X
    pd = PORCH_D
    grating("Porch", (x1 - x0, pd, 0.07), P((x0 + x1) / 2, yf - pd / 2, z0 - 0.03), MT["grate"], g, along="y", pitch=0.06, cross=0.2)
    n = 4
    for j in range(n):
        zt = z0 - 0.03 - (j + 1) * (z0 - MAT_Z) / (n + 1)
        grating(f"Step{j}", (1.2, 0.3, 0.05), P(0, yf - pd - 0.12 - j * 0.3, zt), MT["grate"], g, along="x", pitch=0.05, cross=0.1)
    for s in (-1, 1):
        beam(f"Stringer{s}", P(s * 0.62, yf - pd, z0 - 0.08), P(s * 0.62, yf - pd - n * 0.3, MAT_Z + 0.1), 0.06, MT["trim"], g)
        beam(f"StepRail{s}", P(s * 0.62, yf - pd, z0 + 0.85), P(s * 0.62, yf - pd - n * 0.3, MAT_Z + 0.95), 0.04, MT["rail"], g)
        zcyl(f"RailPostTop{s}", 0.03, z0, z0 + 0.87, MT["rail"], g, xy=(s * 0.62, yf - pd), segs=6)
        zcyl(f"RailPostLow{s}", 0.03, MAT_Z, MAT_Z + 0.97, MT["rail"], g, xy=(s * 0.62, yf - pd - n * 0.3), segs=6)
    for k, (x, yy) in enumerate(((x0 + 0.1, yf - pd + 0.1), (x1 - 0.1, yf - pd + 0.1), (x0 + 0.1, yf - 0.1))):
        zcyl(f"PorchLeg{k}", 0.05, MAT_Z, z0 - 0.05, MT["steel"], g, xy=(x, yy), segs=6)
    railing("PorchRailL", [(x0 + 0.02, yf - 0.02), (x0 + 0.02, yf - pd + 0.02), (-0.66, yf - pd + 0.02)], z0, g, h=0.85, post=0.9)
    railing("PorchRailR", [(x1 - 0.02, yf - 0.02), (x1 - 0.02, yf - pd + 0.02), (0.66, yf - pd + 0.02)], z0, g, h=0.85, post=0.9)


def utilities(g):
    # water tank, back left
    tx, ty = -4.1, 2.9
    zcyl("WaterTank", 0.75, MAT_Z + 0.35, MAT_Z + 2.45, MT["hull"], g, xy=(tx, ty), segs=20, bev=0.1)
    K.band("WaterBand", 0.76, MAT_Z + 1.2, MAT_Z + 1.6, MT["water"], g, xy=(tx, ty), segs=20)
    for j in range(3):
        a = math.radians(90 + j * 120)
        zcyl(f"TankLeg{j}", 0.06, MAT_Z, MAT_Z + 0.5, MT["steel"], g, xy=(tx + 0.6 * math.cos(a), ty + 0.6 * math.sin(a)), segs=6)
    bent_pipe("WaterPipe", [P(tx + 0.75, ty - 0.2, MAT_Z + 0.7), P(tx + 1.5, ty - 0.2, MAT_Z + 0.7), P(tx + 1.5, MOD_Y + 1.2, MAT_Z + 0.7),
                            P(tx + 1.5, MOD_Y + 1.2, CZ - math.sqrt(R * R - 1.2 * 1.2) + 0.02)], 0.07, MT["copper"], g)
    # air handler with ducts into the shell, right of the airlock
    ax, ay = 3.5, -2.3
    bx("AirUnit", (1.5, 1.1, 1.1), P(ax, ay, MAT_Z + 0.65), MT["panel"], g, 0.05)
    bx("AirGrille", (1.1, 0.04, 0.6), P(ax, ay - 0.56, MAT_Z + 0.7), MT["dark"], g)
    zcyl("AirFan", 0.36, MAT_Z + 1.2, MAT_Z + 1.3, MT["dark"], g, xy=(ax, ay), segs=14)
    bx("AirSkid", (1.7, 1.3, 0.1), P(ax, ay, MAT_Z + 0.05), MT["trim"], g)
    # pipe ends stop on the hull surface, so their end flange reads as the hull collar
    dx = ax - 0.6   # over the straight hull (ends at 3.3), clear of the end ring, portholes and cheat line
    bent_pipe("Duct0", [P(dx, ay + 0.55, MAT_Z + 0.85), P(dx, MOD_Y - R - 0.5, MAT_Z + 0.85), P(dx, MOD_Y - R - 0.5, CZ - 0.2),
                        P(dx, MOD_Y - math.sqrt(R * R - 0.04) + 0.02, CZ - 0.2)], 0.17, MT["panel"], g)
    # return line: low under the supply duct's run, then up into the hull side just below the cheat line
    rx, ry = ax - 1.1, ay + 1.05
    bent_pipe("Duct1", [P(ax + 0.2, ay + 0.55, MAT_Z + 0.5), P(ax + 0.2, ry, MAT_Z + 0.5), P(rx, ry, MAT_Z + 0.5), P(rx, ry, CZ - 0.8),
                        P(rx, MOD_Y - math.sqrt(R * R - 0.64) + 0.02, CZ - 0.8)], 0.12, MT["steel"], g)
    # power box + cable to the module, gas bottles, crates
    bx("PowerBox", (0.9, 0.7, 1.3), P(4.6, 2.6, MAT_Z + 0.65), MT["trim"], g, 0.04)
    bx("PowerDoor", (0.7, 0.03, 1.0), P(4.6, 2.24, MAT_Z + 0.7), MT["hazard"], g)
    K.sagging("PowerCable", P(4.2, 2.6, MAT_Z + 1.3), P(3.1, MOD_Y + 0.6, CZ + 0.9), 0.35, 0.035, MT["cable"], g)
    for j in range(3):
        zcyl(f"Bottle{j}", 0.17, MAT_Z, MAT_Z + 1.25, MT["valve"] if j == 1 else MT["hull"], g, xy=(-4.9 + j * 0.4, -1.2), segs=10, bev=0.06)
    bx("BottleRack", (1.35, 0.5, 0.08), P(-4.5, -1.2, MAT_Z + 0.85), MT["trim"], g)
    for j, (x, y, s, yaw, m) in enumerate([(-3.6, -3.0, 0.9, 12, "accent"), (-4.6, -2.9, 0.7, -8, "panel"), (-3.7, -3.05, 0.55, 30, "hull")]):
        z = MAT_Z + s / 2 + (0.9 if j == 2 else 0)
        bx(f"Crate{j}", (s, s, s), P(x, y, z), MT[m], g, 0.04, rot=(0, 0, math.radians(yaw)))


def solar(g):
    # two wings on a tube frame behind the module, tilted to the front
    for k, x in enumerate((-0.6, 3.5)):
        y, z = 3.9, MAT_Z + 1.9
        tilt = math.radians(32)
        bx(f"Panel{k}", (3.3, 1.9, 0.06), P(x, y, z), MT["solar"], g, rot=(tilt, 0, 0))
        bx(f"PanelFrame{k}", (3.4, 2.0, 0.04), P(x, y + 0.02, z - 0.03), MT["steel"], g, rot=(tilt, 0, 0))
        for j in range(1, 6):
            bx(f"Cell{k}{j}", (0.02, 1.9, 0.065), P(x - 1.65 + j * 0.55, y, z), MT["steel"], g, rot=(tilt, 0, 0)).visible_shadow = False
        for s in (-1, 1):
            beam(f"PanelLegF{k}{s}", P(x + s * 1.3, y - 0.75, MAT_Z), P(x + s * 1.3, y - 0.75, z - 0.48), 0.06, MT["steel"], g)
            beam(f"PanelLegB{k}{s}", P(x + s * 1.3, y + 0.8, MAT_Z), P(x + s * 1.3, y + 0.8, z + 0.45), 0.06, MT["steel"], g)
            beam(f"PanelBrace{k}{s}", P(x + s * 1.3, y - 0.75, MAT_Z + 0.1), P(x + s * 1.3, y + 0.8, z + 0.35), 0.04, MT["trim"], g)
        # junction box on the right front leg; a lead up to the panel's low edge and a ground cable to the power box
        jx, jy, cz = x + 1.3, y - 0.84, MAT_Z + 0.025
        bx(f"Junction{k}", (0.2, 0.12, 0.26), P(jx, jy, MAT_Z + 0.55), MT["trim"], g, 0.015)
        bent_pipe(f"PanelLead{k}", [P(jx, jy, MAT_Z + 0.68), P(jx, jy, MAT_Z + 1.37)], 0.02, MT["cable"], g, segs=6, flange=False)
        run = [P(jx, jy, MAT_Z + 0.42), P(jx, jy, cz), P(jx, 2.85, cz), P(4.17, 2.85, cz)] if k == 0 else \
              [P(jx, jy, MAT_Z + 0.42), P(jx, jy, cz), P(jx, 2.93, cz)]
        bent_pipe(f"SolarCable{k}", run, 0.02, MT["cable"], g, bend=4, segs=6, flange=False, welds=False)


def mast(g):
    piv = empty("Masts", P(0, 0, MAT_Z), g)
    mx, my = -4.0, 4.3   # open back-left corner: guys clear the water tank, the solar wing and the hull
    zcyl("MastPole", 0.07, 0, 6.6, MT["steel"], piv, xy=(mx, my), segs=8, radius2=0.04)
    zcyl("MastFoot", 0.22, 0, 0.3, MT["hazard"], piv, xy=(mx, my), segs=10)
    for j, (deg, r) in enumerate(((80, 0.95), (200, 1.4), (320, 1.5))):
        gx, gy = mx + r * math.cos(math.radians(deg)), my + r * math.sin(math.radians(deg))
        beam(f"Guy{j}", P(mx, my, 4.6), P(gx, gy, 0.04), 0.02, MT["cable"], piv)
        bx(f"GuyAnchor{j}", (0.16, 0.16, 0.04), P(gx, gy, 0.02), MT["hazard"], piv, 0.01)
    bx("MastArm", (1.1, 0.05, 0.05), P(mx, my, 5.6), MT["trim"], piv)
    d = K.lathe("Dish", [(0, 0.0), (0.2, 0.02), (0.4, 0.09), (0.55, 0.2), (0.56, 0.2), (0.4, 0.07), (0.2, 0.0), (0, -0.02)], MT["hull"], piv,
                (mx + 0.55, my - 0.1, 5.75), segs=20)
    d.rotation_euler = (math.radians(55), 0, math.radians(-25))
    zcyl("Whip", 0.015, 5.6, 7.3, MT["cable"], piv, xy=(mx - 0.5, my), segs=5)
    sphere("Beacon", 0.09, P(mx, my, 6.66 + MAT_Z), MT["beacon"], g, 10)
    K.light_mast("LightMast", -5.2, -3.9, MAT_Z, 4.2, 40, piv, heads=1)


def interior(ox):
    """Cutaway of the module's inside for two crew (mockup only, never exported): floor, the back half of the wall
    liner and end bulkheads, two bunks, washroom, galley, table with two stools, desk with screens, lockers."""
    K.mat("int_wall", "IntWall", (0.8, 0.81, 0.82), 0.05, 0.6, cull=False)
    K.mat("int_floor", "IntFloor", (0.2, 0.21, 0.23), 0.3, 0.6)
    K.mat("int_cab", "IntCabinet", (0.66, 0.68, 0.71), 0.2, 0.45)
    K.mat("int_top", "IntWorktop", (0.3, 0.31, 0.33), 0.4, 0.35)
    K.mat("int_cushion", "IntCushion", (0.16, 0.27, 0.48), 0.0, 0.8)
    K.mat("int_linen", "IntLinen", (0.88, 0.88, 0.85), 0.0, 0.9)
    K.mat("int_door", "IntDoor", (0.86, 0.33, 0.07), 0.1, 0.5)
    K.mat("int_metal", "IntMetal", (0.55, 0.57, 0.6), 0.8, 0.35)
    K.mat("int_valve", "IntValve", (0.7, 0.1, 0.08), 0.3, 0.5)
    K.mat("int_screen", "IntScreen", (0.02, 0.05, 0.08), 0.2, 0.3, emission=(0.25, 0.7, 1.0), strength=2.0)
    M = {k: MT[f"int_{k}"] for k in ("wall", "floor", "cab", "top", "cushion", "linen", "door", "screen", "metal", "valve")}
    g = empty("prefab_habitat_interior", P(ox, 0, 0))
    ri, zf, xe = R - 0.08, CZ - 1.05, LEN / 2 - 0.05   # liner radius, floor level, bulkhead x

    def fx(name, x0, x1, y0, y1, h0, h1, mat, bev=0.015):
        """A box by its extents: x along the module, y measured from the axis (+ = back wall), h above the floor."""
        return bx(name, (x1 - x0, y1 - y0, h1 - h0), P((x0 + x1) / 2, MOD_Y + (y0 + y1) / 2, zf + (h0 + h1) / 2), mat, g, bev)

    # back half of the liner, from the floor's back edge up over the crown; the front half is cut away
    p0, p1 = -math.asin((CZ - zf) / ri), math.radians(105)
    arc = [p0 + (p1 - p0) * k / 28 for k in range(29)]
    bm = bmesh.new()
    cols = [[bm.verts.new((x, MOD_Y + ri * math.cos(p), CZ + ri * math.sin(p))) for p in arc] for x in (-xe, xe)]
    for k in range(len(arc) - 1):
        bm.faces.new((cols[0][k], cols[1][k], cols[1][k + 1], cols[0][k + 1]))
    K.mesh_object("IntLiner", bm, M["wall"], g, smooth=True)
    ycut = ri * math.cos(p1)
    for s in (-1, 1):   # bulkheads: same cut, with the end hatch ring
        bm = bmesh.new()
        bm.faces.new([bm.verts.new((s * xe, MOD_Y + ri * math.cos(p), CZ + ri * math.sin(p))) for p in arc] + [bm.verts.new((s * xe, MOD_Y + ycut, zf))])
        K.mesh_object(f"IntBulkhead{s}", bm, M["wall"], g)
        ring = torus(f"IntEndHatch{s}", 0.5, 0.045, (s * (xe - 0.03), MOD_Y + 0.1, CZ), M["metal"], g, segs=24)
        ring.rotation_euler = (0, math.pi / 2, 0)
    half = math.sqrt(ri * ri - (CZ - zf) ** 2)
    fx("IntFloor", -xe, xe, -half, half, -0.06, 0, M["floor"], 0)
    # airlock room in front of the module, roof off: outer hatch shut, inner hatch open into the lock, bench, suits
    yi = MOD_Y - half                          # the module floor's front edge = the lock's inner wall
    A = lambda y: y - MOD_Y                    # noqa: E731  fx measures y from the axis
    fx("LockFloor", -0.85, 0.85, A(YF), A(yi), -0.06, 0, M["floor"], 0)
    for s in (-1, 1):
        fx(f"LockSide{s}", min(s * 0.8, s * 0.85), max(s * 0.8, s * 0.85), A(YF), A(yi), 0, LOCK_H, M["wall"], 0)
    zc = Z0 + 0.98                             # hatch centre; opening h 0.13 .. 1.83
    for nm, yw in (("Outer", YF), ("Inner", yi)):
        for part, (x0, x1, h0, h1) in (("L", (-0.8, -0.44, 0, LOCK_H)), ("R", (0.44, 0.8, 0, LOCK_H)),
                                        ("Top", (-0.44, 0.44, zc + 0.85 - zf, LOCK_H)), ("Sill", (-0.44, 0.44, 0, zc - 0.85 - zf))):
            fx(f"{nm}Wall{part}", x0, x1, A(yw), A(yw + 0.05), h0, h1, M["wall"], 0)
    hm = {"frame": M["metal"], "leaf": M["cab"], "metal": M["metal"], "valve": M["valve"], "window": M["screen"]}
    hatch("Out", g, YF, zc, hm)
    hatch("In", g, yi, zc, hm).rotation_euler.z = -math.radians(90)
    fx("LockBench", -0.8, -0.42, A(YF + 0.05), A(YF + 0.42), 0.4, 0.46, M["top"], 0.01)
    fx("LockBenchLeg", -0.66, -0.6, A(YF + 0.2), A(YF + 0.26), 0, 0.4, M["metal"], 0.005)
    fx("LockPanel", 0.76, 0.8, A(yi - 0.4), A(yi - 0.12), 1.05, 1.45, M["screen"], 0.005)
    for j, ys in enumerate((-1.0, -1.6)):
        fx(f"SuitHook{j}", 0.7, 0.8, A(ys - 0.03), A(ys + 0.03), 1.62, 1.66, M["metal"], 0.005)
    fx("CeilingLight", -2.8, 2.8, -0.07, 0.07, 2.34, 2.38, MT["lamp"], 0.01)
    # west: two bunks on the back wall, washroom on the front side
    fx("BunkBase", -3.15, -1.25, 0.5, 1.25, 0, 0.35, M["cab"])
    for j in range(3):
        fx(f"BunkDrawer{j}", -3.0 + j * 0.62, -2.6 + j * 0.62, 0.48, 0.5, 0.15, 0.19, M["metal"], 0.005)
    fx("BunkMattress0", -3.12, -1.28, 0.52, 1.22, 0.35, 0.5, M["cushion"])
    fx("Pillow0", -3.05, -2.7, 0.62, 1.12, 0.5, 0.58, M["linen"], 0.03)
    fx("BunkShelf1", -3.15, -1.25, 0.52, 1.3, 1.25, 1.33, M["cab"])
    fx("BunkMattress1", -3.12, -1.28, 0.55, 1.26, 1.33, 1.47, M["cushion"])
    fx("Pillow1", -3.05, -2.7, 0.66, 1.14, 1.47, 1.55, M["linen"], 0.03)
    fx("BunkRail", -2.9, -1.6, 0.52, 0.56, 1.47, 1.62, M["metal"], 0.005)
    for x in (-3.13, -1.27):
        fx(f"BunkPost{x}", x - 0.02, x + 0.02, 0.5, 0.54, 0, 1.33, M["metal"], 0.005)
    for j in range(3):
        fx(f"BunkRung{j}", -1.27, -1.23, 0.48, 0.75, 0.55 + j * 0.3, 0.58 + j * 0.3, M["metal"], 0.005)
    fx("Washroom", -3.15, -2.2, -0.95, -0.25, 0, 2.0, M["wall"])
    fx("WashroomDoor", -2.21, -2.18, -0.85, -0.35, 0.05, 1.9, M["door"], 0.005)
    # middle: galley on the back wall; table and two stools on the front side, clear of the airlock
    fx("GalleyBase", -1.0, 0.7, 0.62, 1.35, 0, 0.88, M["cab"])
    fx("Worktop", -1.02, 0.72, 0.6, 1.37, 0.88, 0.92, M["top"], 0.005)
    fx("Sink", -0.8, -0.4, 0.8, 1.15, 0.9, 0.93, M["metal"], 0.01)
    for j in range(2):
        cylinder(f"Hob{j}", 0.1, 0.01, (0.05 + j * 0.3, MOD_Y + 0.98, zf + 0.925), M["top"], g, segments=16)
    fx("Cupboards", -1.0, 0.7, 0.88, 1.16, 1.45, 1.85, M["cab"])
    fx("Fridge", 0.75, 1.2, 0.65, 1.25, 0, 1.7, M["cab"])
    fx("FridgeHandle", 0.78, 0.82, 0.62, 0.65, 0.9, 1.4, M["metal"], 0.005)
    fx("TableTop", 1.05, 1.85, -0.7, -0.05, 0.72, 0.76, M["top"], 0.01)
    fx("TableLeg", 1.42, 1.48, -0.4, -0.34, 0, 0.72, M["metal"], 0.005)
    for j, x in enumerate((0.75, 2.15)):
        cylinder(f"StoolSeat{j}", 0.19, 0.06, (x, MOD_Y - 0.37, zf + 0.47), M["cushion"], g, segments=16)
        cylinder(f"StoolLeg{j}", 0.03, 0.44, (x, MOD_Y - 0.37, zf + 0.22), M["metal"], g, segments=8)
    # east: desk with screens on the back wall, lockers on the front side
    fx("Desk", 1.3, 3.1, 0.7, 1.35, 0.72, 0.76, M["top"], 0.005)
    fx("DeskCabinet", 2.6, 3.1, 0.72, 1.33, 0, 0.72, M["cab"])
    fx("DeskLeg", 1.32, 1.36, 0.72, 0.76, 0, 0.72, M["metal"], 0.005)
    for j, x in enumerate((1.5, 2.3)):
        fx(f"Screen{j}", x, x + 0.65, 1.3, 1.34, 1.0, 1.42, M["screen"], 0.005)
    cylinder("ChairSeat", 0.22, 0.06, (2.1, MOD_Y + 0.3, zf + 0.47), M["cushion"], g, segments=16)
    cylinder("ChairLeg", 0.03, 0.44, (2.1, MOD_Y + 0.3, zf + 0.22), M["metal"], g, segments=8)
    fx("ChairBack", 1.92, 2.28, 0.08, 0.12, 0.5, 0.95, M["cushion"])
    fx("Lockers", 2.25, 3.15, -0.95, -0.4, 0, 1.85, M["cab"])
    for j in range(3):
        fx(f"LockerSeam{j}", 2.25 + (j + 1) * 0.225, 2.26 + (j + 1) * 0.225, -0.96, -0.95, 0.05, 1.8, M["top"], 0)
    return g


BUILDERS = [mat_, cradles, module, airlock, utilities, solar, mast]
PIVOTS = {"Masts", "HatchDoor"}
SEPARATE = {"Beacon"}
EMPTIES = {"SparkPoint", "HabLight", "SignFront", "RoofSpot0", "RoofSpot1"} | {f"AddOnSpot{k}" for k in range(5)}
KEEP = PIVOTS | SEPARATE | EMPTIES | {f"Build{k}" for k in range(len(PIECES))}
SIGNS = {"SignFront": ("HABITAT 01", (0.1, 0.1, 0.12))}


def main():
    if MARK != 0:
        sys.exit("only --mark 0 (the basic version) is built so far")
    materials()
    root = K.assemble("prefab_habitat", PIECES, BUILDERS)
    night = [("NDoor", (1.0, 0.85, 0.6), 90, P(0, -3.4, 2.6)), ("NMast", (1.0, 0.95, 0.85), 200, P(-4.8, -3.5, 4.2))]
    shots = {"hero": ((12.5, -15.5, 8.5), (0.0, 0.2, 2.0), 32),
             "close": ((4.5, -9.0, 3.4), (0.3, -0.8, 1.9), 26),
             "night": ((-8.0, -15.5, 8.0), (0.0, 0.2, 2.0), 32),
             "top": ((0, -0.01, 80), (0, 0, 0), "ortho", 17),
             "back": ((-11.0, 14.0, 8.0), (0.0, 0.5, 2.0), 32)}
    K.finish(root, KEEP, SEPARATE, "HabitatGrime", MAT_Z, shots=shots, night_lights=night, signs=SIGNS, rover_at=(-8.5, -5.5, 160))
    if "--interior" in K.argv:   # mockup cutaway beside the model; after finish, so it is never joined, baked or exported
        interior(14.0)


main()
