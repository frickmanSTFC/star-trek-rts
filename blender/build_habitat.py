"""Prefab Habitat (`prefab_habitat`), Dawn of Warp era. MOCKUP stage: --mark 0 (basic), 1 (Twin), 2 (Garden), 3 (Stacked), 4 (Hab block) and 5 (Complex) exist.

A pre-warp expedition's first home, as the RTS camera sees it from the front: one pressurised cylinder shipped down in a
drop ship and set on jack legs over a landing mat; a boxy airlock porch with steps; portholes; an air handler with
exposed ducts; a water tank; two solar wings on a frame; an antenna mast with a beacon; crates. White paint and
Shuttle orange, like the era's drop ships.

Mark 1 "Twin": a second module side by side behind the first, joined by a walk-through tunnel; the tank, mast, solar
wings and power box move back behind it and the mat grows to match.

Mark 2 "Garden": the Twin plus a raised glazed greenhouse wing east of the front module (grow beds, grow lights, a
water recycler), joined by a short tube through the front module's east end hatch; its deck legs hide behind skirt
armour; the air unit gets a dust filter. Six crew.

Mark 3 "Stacked": the Garden plus an upper floor: a third module on a steel portal frame over the front module,
joined to it by a vertical shaft, with a glazed cupola on its roof; the roof deck and ladder move up to it; steel
shutters over every porthole; a second floodlight mast. Ten crew.

Mark 4 "Hab block": the Stacked plus a commons dome (mess hall) west of the front module, joined by a walk-through
tunnel, and a third wing (quarters + workshop) north of the dome; steel armour plates low on every module; a perimeter
fence with sensor posts and a front gate. Sixteen crew.

Mark 5 "Complex": the Hab block plus a fourth wing west of the dome, so the dome is a hub with three wings round it;
the dome's roof becomes a glazed atrium with trees; an earth berm outside the fence, open at the gate; a blast-door
housing over the airlock; a watch tower in the front west corner. Twenty-four crew.

Frame (building_kit.py): Blender +Z up, front toward -Y (= Godot +Z); 1 unit = 1 world unit. Footprint radius 7.

Run:
  /home/user/.bpyvenv/bin/python blender/build_habitat.py --mark 0 --preview blender/previews/habitat --shots hero,game
"""
import math
import os
import random
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import building_kit as K  # noqa: E402
from building_kit import MT, P, bx, zcyl, sphere, empty, railing, bent_pipe, grating, diamond_plate, cylinder, torus, beam  # noqa: E402
import bmesh  # noqa: E402
import bpy  # noqa: E402
from mathutils import Matrix  # noqa: E402

MARK = int(K.arg("--mark", "0"))
CFG = K.setup("prefab_habitat")
DAMAGE = K.arg("--damage")   # a damaged version of the Basic, by cause (see DAMAGES)
DAMAGES = ("attack", "bombard", "breach", "shrapnel",                  # attack
           "electrical", "airunit", "blowout", "tank", "legs",         # internal failure
           "sandstorm", "meteor", "quake", "lightning", "acid", "wildlife")   # the planet
if DAMAGE and (DAMAGE not in DAMAGES or MARK != 0):
    sys.exit("--damage takes: " + ", ".join(DAMAGES) + " (and only with --mark 0)")
CFG["id"] = f"prefab_habitat-mk{MARK}" + (f"-{DAMAGE}" if DAMAGE else "")

MAT_Z = 0.12                 # top of the landing mat
RIB_X = (-2.05, 0.0, 2.05)   # hull ribs; the saddles sit under them
R = 1.5                      # module radius
RS = R + 0.075               # rib outer radius (rib ring R + 0.02, tube 0.055)
LEN = 6.6                    # module length (along X)
CZ = MAT_Z + 0.75 + R        # module axis height
MOD_Y = 0.6                  # module axis y
TWIN = MARK >= 1
GARDEN = MARK >= 2
STACKED = MARK >= 3
UB = CZ + RS + 0.3                           # Mk III: top of the frame beams the upper floor rests on
CZ_U = UB + 0.13 + RS                        # Mk III: the upper module's axis height (saddles as under the others)
SHAFT_X = 2.69                               # Mk III: the shaft between the floors (between the last rib and the end ring)
DRESS = "U" if STACKED else ""               # the module that carries the dressing points (the top one)
HABBLOCK = MARK >= 4
COMPLEX = MARK >= 5
XD = -7.6 - 6.12                             # Mk V: the fourth wing's centre x (on the dome's axis, its east end in the dome)
BOT_X = -3.6 if HABBLOCK else -4.9           # gas bottles (Mk IV: clear of the upper floor's ladder)
WEST = 13.1 if COMPLEX else 5.2 if HABBLOCK else 0.0   # Mk IV/V: the mat grows west by this much
DX, DY, DR = -7.6, 0.6, 2.4                  # Mk IV: commons dome centre and drum radius (on the front module's axis)
WX, WY = DX, 6.72                            # Mk IV: third wing's centre; it runs north-south, its east end in the dome
GX0, GX1, GY0, GY1 = 5.0, 8.4, -0.8, 3.6   # Mk II greenhouse footprint (deck), east of the front module
GEXT = 3.6 if GARDEN else 0.0               # Mk II: the mat grows east by this much
IN_X = 14.0 + GEXT + (6.0 if MARK >= 4 else 0.0) + (8.0 if MARK >= 5 else 0.0)   # where the inside cutaway stands (mockup only)
MY2 = MOD_Y + 4.2            # Mk I: the back module's axis (a 1.2 gap for the tunnel)
BK = 4.4 if TWIN else 0.0    # Mk I: everything that stood behind module 1 moves back this far
ROWS = (0.0, 2.6) if TWIN else (0.0,)   # solar rows (y offsets); Mk I doubles the wings
# one-time emergency exits in the module end hatches: Mk 0 both ends; Mk I the front module's west end and the back
# module's east end (the air ducts run under the front module's east end)
ESCAPE = ((-1, 1),) if not TWIN else ((-1,), (1,)) if MARK < 4 else ((), (1,), (-1,)) + (((-1,),) if MARK >= 5 else ())   # Mk IV: + wing "C"; Mk V: + wing "D"
TRAY_Z = MAT_Z + 0.1                     # cable tray floor
MY_BACK = MY2 if TWIN else MOD_Y   # the module the back utilities (water, power) feed
WORN = MARK == 0   # the realistic pass (wear, seams, lamps, slack cables): Basic only until the owner approves it
PIECES = ["Mat", "Cradles", "Module", "Airlock", "Utilities", "Solar", "Mast"] + (["Greenhouse"] if GARDEN else []) + (["Commons"] if MARK >= 4 else []) + (["Dressing"] if WORN else []) + (["Damage"] if DAMAGE else [])
BURNS = []   # --damage: (centre, radius[, colour]) stains baked into the paint; filled by the damage builder
FX = []      # --damage: fire, smoke, light and lightning for the pictures only; filled by the damage builder


def materials():
    K.materials()
    worn = (("hull", (0.82, 0.82, 0.78)), ("accent", (0.74, 0.29, 0.08)), ("rail", (0.66, 0.52, 0.14))) if WORN else ()   # sun-faded paint
    for key, colour in (("hull", (0.9, 0.9, 0.87)), ("panel", (0.72, 0.73, 0.74)), ("accent", (0.86, 0.33, 0.07))) + worn:
        MT[key].node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (*colour, 1.0)
        MT[key]["colour"] = colour
    K.mat("solar", "Solar", (0.03, 0.05, 0.14), 0.6, 0.18, coat=1.0)
    K.mat("foil", "Foil", (0.8, 0.62, 0.25), 0.9, 0.35, textured=True)
    K.mat("mat", "Mat", (0.33, 0.32, 0.3), 0.3, 0.7, textured=True)
    K.mat("water", "TankBlue", (0.16, 0.36, 0.7), 0.2, 0.45, textured=True)
    K.mat("plant", "Plant", (0.16, 0.42, 0.1), 0.0, 0.75)
    K.mat("soil", "Soil", (0.18, 0.12, 0.08), 0.0, 0.9)
    m = bpy.data.materials.new("GreenGlass")   # see-through greenhouse glazing (not grimed)
    m.use_nodes = True
    g = m.node_tree.nodes["Principled BSDF"]
    g.inputs["Base Color"].default_value = (0.86, 0.93, 0.96, 1.0)
    g.inputs["Roughness"].default_value = 0.05
    g.inputs["Alpha"].default_value = 0.22
    m.use_backface_culling = False
    m.surface_render_method = "BLENDED"   # smooth see-through in EEVEE (dithered looks grainy)
    m["colour"] = (0.86, 0.93, 0.96)
    MT["greenglass"] = m
    if not WORN:
        return
    K.mat("patch", "Patch", (0.5, 0.5, 0.48), 0.7, 0.45, textured=True)   # bare welded repair plate
    K.mat("dead", "DeadCell", (0.09, 0.08, 0.08), 0.0, 0.9)
    K.mat("bulb", "Bulb", (1.0, 0.85, 0.6), 0.0, 0.3, emission=(1.0, 0.78, 0.45), strength=40.0)
    K.mat("burnt", "Burnt", (0.02, 0.018, 0.016), 0.2, 0.9)
    K.mat("ember", "Ember", (0.5, 0.07, 0.01), 0.0, 0.8, emission=(1.0, 0.16, 0.02), strength=2.5)
    K.mat("led", "Led", (0.2, 1.0, 0.4), 0.0, 0.3, emission=(0.2, 1.0, 0.4), strength=12.0)
    hull = MT["hull"].node_tree.nodes["Principled BSDF"]
    hull.inputs["Roughness"].default_value = 0.6
    hull.inputs["Coat Weight"].default_value = 0.0
    if CFG["preview"]:   # pictures only (not exported): a fine uneven surface, so paint stops looking like plastic
        for m in K.TEXTURED:
            nt = m.node_tree
            geo, noise, bump = (nt.nodes.new(t) for t in ("ShaderNodeNewGeometry", "ShaderNodeTexNoise", "ShaderNodeBump"))
            noise.inputs["Scale"].default_value = 5.0
            noise.inputs["Detail"].default_value = 10.0
            bump.inputs["Strength"].default_value = 0.6
            bump.inputs["Distance"].default_value = 0.02
            nt.links.new(geo.outputs["Position"], noise.inputs["Vector"])
            nt.links.new(noise.outputs["Fac"], bump.inputs["Height"])
            nt.links.new(bump.outputs["Normal"], nt.nodes["Principled BSDF"].inputs["Normal"])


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


def stadium_points(w, h, n):
    """n points spaced evenly round a w x h stadium (straight sides, half-round ends), as (x, z)."""
    r, s = w / 2, h - w                        # end radius, straight length
    per = 2 * s + 2 * math.pi * r
    out = []
    for i in range(n):
        d = per * i / n
        if d < s:                              # right side, going up
            out.append((r, -s / 2 + d))
            continue
        d -= s
        if d < math.pi * r:                    # top end
            a = d / r
            out.append((r * math.cos(a), s / 2 + r * math.sin(a)))
            continue
        d -= math.pi * r
        if d < s:                              # left side, going down
            out.append((-r, s / 2 - d))
            continue
        a = math.pi + (d - s) / r              # bottom end
        out.append((r * math.cos(a), -s / 2 + r * math.sin(a)))
    return out


def hatch(p, g, yf, zc, mt):
    """Submarine-style hatch on a wall whose face is at yf, facing -Y, in a stadium (pill) opening 0.88 x 1.70:
    a wide flat flange with a ring of rivets and a raised inner lip; a thick leaf with a riveted rim and a domed
    centre panel; two heavy hinge arms reaching past the leaf's edge to knuckles on one long pin held by lugs on the
    frame; the handwheel on the latch side, a grab handle on the frame, a small round window high up. The leaf hangs
    on the pivot <p>HatchDoor at the pin (local Z; negative angles swing it outward). mt: frame, leaf, metal, valve,
    window materials."""
    wo, ho, band = 0.44, 0.85, 0.1             # opening half width / half height, flange width
    rr = wo - 0.001                            # stadium ends (a hair under half the width keeps the outline's points apart)
    rounded_ring(f"{p}DoorFrame", 2 * wo, 2 * ho, rr, band, 0.02, P(0, yf - 0.015, zc), mt["frame"], g, segs=10)
    rounded_ring(f"{p}DoorLip", 2 * wo, 2 * ho, rr, 0.025, 0.035, P(0, yf - 0.03, zc), mt["frame"], g, segs=10)
    for k, (x, z) in enumerate(stadium_points(2 * wo + band, 2 * ho + band, 30)):
        cylinder(f"{p}FrameRivet{k}", 0.013, 0.02, (x, yf - 0.02, zc + z), mt["metal"], g, axis="Y", segments=6)
    # leaf: back face 0.015 off the wall (flush with the flange), rim 0.06 thick, domed panel on it
    leaf = [rounded_slab(f"{p}Door", 0.86, 1.68, 0.429, 0.06, P(0, yf - 0.015, zc), mt["leaf"], g, segs=10)]
    yd = yf - 0.075                            # leaf rim face
    dome = rounded_slab(f"{p}DoorPanel", 0.7, 1.5, 0.349, 0.04, P(0, yd + 0.005, zc), mt["leaf"], g, segs=10)
    K.BV["bevel"](dome, 0.03, 3, 60.0)
    leaf.append(dome)
    yp = yd - 0.035                            # panel face
    for k, (x, z) in enumerate(stadium_points(0.86 - 0.075, 1.68 - 0.075, 24)):
        leaf.append(cylinder(f"{p}LeafRivet{k}", 0.012, 0.02, (x, yd - 0.005, zc + z), mt["metal"], g, axis="Y", segments=6))
    leaf.append(cylinder(f"{p}DoorPortRim", 0.1, 0.03, (0.1, yp - 0.01, zc + 0.52), mt["frame"], g, axis="Y", segments=16))
    leaf.append(cylinder(f"{p}DoorPort", 0.07, 0.035, (0.1, yp - 0.015, zc + 0.52), mt["window"], g, axis="Y", segments=16))
    leaf[-1].visible_shadow = False
    xw, zw = 0.2, zc + 0.02                    # handwheel on the latch side, chest height
    leaf.append(bx(f"{p}WheelBox", (0.12, 0.05, 0.18), P(xw + 0.08, yp - 0.02, zw - 0.05), mt["metal"], g, 0.01))
    leaf.append(cylinder(f"{p}WheelStem", 0.025, 0.1, (xw, yp - 0.05, zw), mt["metal"], g, axis="Y", segments=8))
    leaf.append(cylinder(f"{p}WheelHub", 0.04, 0.05, (xw, yp - 0.1, zw), mt["valve"], g, axis="Y", segments=10))
    leaf.append(torus(f"{p}Wheel", 0.13, 0.018, (xw, yp - 0.1, zw), mt["valve"], g, segs=20))
    leaf[-1].rotation_euler = (math.pi / 2, 0, 0)
    for k in range(5):
        a = math.radians(90 + 72 * k)
        leaf.append(beam(f"{p}WheelSpoke{k}", P(xw, yp - 0.1, zw), P(xw + 0.13 * math.cos(a), yp - 0.1, zw + 0.13 * math.sin(a)), 0.02, mt["valve"], g))
    # hinges: one long pin outside the flange, lugs above and below each arm (frame), arms + knuckles (leaf)
    hinge = P(-wo - band - 0.06, yf - 0.115, zc)
    zhs = (zc - 0.55, zc + 0.55)
    zcyl(f"{p}HingePin", 0.018, zhs[0] - 0.16, zhs[1] + 0.16, mt["metal"], g, xy=(hinge.x, hinge.y), segs=8)
    for k, zh in enumerate(zhs):
        for j, dz in enumerate((-0.09, 0.09)):
            bx(f"{p}HingeLug{k}{j}", (0.16, 0.13, 0.06), P(hinge.x + 0.02, yf - 0.065, zh + dz), mt["frame"], g, 0.012)
        leaf.append(zcyl(f"{p}HingeKnuckle{k}", 0.045, zh - 0.055, zh + 0.055, mt["metal"], g, xy=(hinge.x, hinge.y), segs=10))
        leaf.append(bx(f"{p}HingeArm{k}", (0.42, 0.08, 0.11), P(hinge.x + 0.21, yf - 0.115, zh), mt["metal"], g, 0.02))
    # grab handle on the frame, on the latch side
    gx = wo + band + 0.07
    bent_pipe(f"{p}GrabHandle", [P(gx, yf + 0.005, zc - 0.25), P(gx, yf - 0.08, zc - 0.25), P(gx, yf - 0.08, zc + 0.25), P(gx, yf + 0.005, zc + 0.25)],
              0.016, mt["metal"], g, bend=3, segs=6, flange=False, welds=False)
    piv = empty(f"{p}HatchDoor", hinge, g)
    for o in leaf:
        o.parent = piv
        o.location = o.location - hinge
    return piv


def mat_(g):
    back = BK + ROWS[-1]
    bx("LandingMat", (11.0 + GEXT + WEST, 10.0 + back, MAT_Z), P((GEXT - WEST) / 2, 0.3 + back / 2, MAT_Z / 2), MT["mat"], g, 0.03)   # y -4.7 .. 5.3 + back: solar legs and stairs fit
    for k in range(int((9.6 + back) / 0.98) + 1):   # plank seams
        bx(f"MatSeam{k}", (11.0 + GEXT + WEST, 0.03, 0.01), P((GEXT - WEST) / 2, -4.3 + k * 0.98, MAT_Z + 0.004), MT["dark"], g).visible_shadow = False
    K.stripes("MatEdge", P(-2.2, -4.55), P(2.2, -4.55), 0.3, MAT_Z + 0.006, g)
    for k, (x, y) in enumerate([(-6.2, -3.6), (8.6, -2.6) if GARDEN else (6.2, 2.6), (-5.6, 4.6 + BK), (4.2, -5.6), (0.0, 5.6 + BK + ROWS[-1])]):
        K.point(f"AddOnSpot{k}", P(x, y, 0), g)


def saddle(name, x, my, yh, zb, t, g, cz=None):
    """A steel saddle across the hull at x, under a rib: flat underside at zb, top cut to the rib's outer curve
    (radius RS) between y = my -+ yh, t thick along x; a rubber strip on the curve that the rib rests in."""
    cz = CZ if cz is None else cz
    bm = bmesh.new()
    ys = [-yh + 2 * yh * k / 16 for k in range(17)]
    top = [(y, cz - math.sqrt(RS * RS - y * y) - 0.025) for y in ys]   # 2.5 cm under the rib: the rubber strip fills it
    outline = [(-yh, zb)] + top + [(yh, zb)]
    face = bm.faces.new([bm.verts.new((-t / 2, my + y, z)) for y, z in outline])
    ext = bmesh.ops.extrude_face_region(bm, geom=[face])
    bmesh.ops.translate(bm, verts=[e for e in ext["geom"] if isinstance(e, bmesh.types.BMVert)], vec=(t, 0, 0))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    K.mesh_object(name, bm, MT["trim"], g, P(x, 0, 0))
    bm = bmesh.new()   # rubber strip on the curve, a little wider than the saddle
    rows = [[bm.verts.new((dx, my + y, z + dz)) for y, z in top] for dx, dz in ((-t / 2 - 0.02, 0), (t / 2 + 0.02, 0), (t / 2 + 0.02, 0.025), (-t / 2 - 0.02, 0.025))]
    for r0, r1 in zip(rows, rows[1:] + rows[:1]):
        for k in range(len(top) - 1):
            bm.faces.new((r0[k], r0[k + 1], r1[k + 1], r1[k]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    K.mesh_object(f"{name}Pad", bm, MT["dark"], g, P(x, 0, 0))


def cradles(g):
    """Each module rests on three saddles cut to the hull; each saddle stands on two screw jacks (base plate, square
    outer tube, screw, turning collar, top plate) right under it, bolted to a skid."""
    for p, my in (("", MOD_Y), ("B", MY2))[:2 if TWIN else 1]:
        cradle_at(g, p, my)
    if HABBLOCK:   # the third wing runs north-south: built along x under a frame turned -90 degrees
        wg = empty("WingCradleFrame", P(WX, WY, 0), g)
        wg.rotation_euler.z = -math.pi / 2
        cradle_at(wg, "C", 0.0)
    if COMPLEX:    # the fourth wing runs east-west, west of the dome
        cradle_at(empty("WingDCradleFrame", P(XD, 0, 0), g), "D", DY)


def cradle_at(g, p, my):
    zs = MAT_Z + 0.14                          # skid top
    zb = CZ - RS - 0.13                        # saddle underside
    for k, x in enumerate(RIB_X):
        yh = 1.0 if x == 0 else 1.3
        saddle(f"{p}Saddle{k}", x, my, yh, zb, 0.26, g)
        bx(f"{p}Skid{k}", (0.5, 3.4, 0.14), P(x, my, MAT_Z + 0.07), MT["steel"], g, 0.02)
        for s in (-1, 1):
            jy = my + s * min(1.0, yh - 0.16)
            bx(f"{p}JackBase{k}{s}", (0.3, 0.3, 0.025), P(x, jy, zs + 0.0125), MT["trim"], g)
            bx(f"{p}JackTube{k}{s}", (0.14, 0.14, 0.24), P(x, jy, zs + 0.025 + 0.12), MT["hazard"], g, 0.01)
            zt = zs + 0.265                # tube top
            zcyl(f"{p}JackCollar{k}{s}", 0.075, zt, zt + 0.05, MT["steel"], g, xy=(x, jy), segs=10)
            zcyl(f"{p}JackScrew{k}{s}", 0.035, zt + 0.05, zb - 0.025, MT["steel"], g, xy=(x, jy), segs=8)
            bx(f"{p}JackHead{k}{s}", (0.24, 0.24, 0.025), P(x, jy, zb - 0.0125), MT["trim"], g)
            for j, dy in enumerate((-0.11, 0.11)):   # bolts on the base plate
                zcyl(f"{p}JackBolt{k}{s}{j}", 0.018, zs + 0.025, zs + 0.05, MT["dark"], g, xy=(x, jy + dy), segs=6)


def module(g):
    module_at(g, MOD_Y, "", -1, ESCAPE[0], roof=not STACKED)
    if STACKED:
        module_at(g, MOD_Y, "U", -1, (), CZ=CZ_U, cupola=True, ladder=(-1, 1.4) if HABBLOCK else None)
        stack_frame(g)
    if TWIN:
        module_at(g, MY2, "B", 1, ESCAPE[1])
        tunnel(g)
    if HABBLOCK:   # the third wing, portholes facing west (outward)
        wm = empty("WingFrame", P(WX, WY, 0), g)
        wm.rotation_euler.z = -math.pi / 2
        module_at(wm, 0.0, "C", -1, ESCAPE[2])
    if COMPLEX:    # the fourth wing, portholes facing south (the front)
        module_at(empty("WingDFrame", P(XD, 0, 0), g), DY, "D", -1, ESCAPE[3])


def tunnel(g):
    """Mk I: a walk-through tube between the modules (floor at module floor level), collars where it meets each
    hull, a band in the middle and a stand under it."""
    tr, tz = 0.95, CZ - 0.15                    # bottom just under the floor, 1.9 across
    y0, y1 = MOD_Y + 0.85, MY2 - 0.85           # both ends buried in the hulls
    cylinder("Tunnel", tr, y1 - y0, (0, (y0 + y1) / 2, tz), MT["hull"], g, axis="Y", segments=28)
    for j, yc in enumerate((MOD_Y + 1.25, MY2 - 1.25)):   # collars 0.85 .. 1.65 off each axis: buried where the hull curves in
        cylinder(f"TunnelCollar{j}", tr + 0.08, 0.8, (0, yc, tz), MT["accent"], g, axis="Y", segments=28)
    band = torus("TunnelBand", tr + 0.02, 0.05, (0, (MOD_Y + MY2) / 2, tz), MT["panel"], g, segs=28)
    band.rotation_euler = (math.pi / 2, 0, 0)
    h = tz - tr - MAT_Z + 0.05
    bx("TunnelStand", (1.3, 0.35, h), P(0, (MOD_Y + MY2) / 2, MAT_Z + h / 2), MT["trim"], g, 0.02)


def stack_frame(g):
    """Mk III: two steel portal frames (columns outside the front module, a beam across) carry the upper module on
    saddles under its ribs; long beams tie the frames; a vertical shaft joins the two floors."""
    xs = (-RIB_X[-1], RIB_X[-1])
    for i, x in enumerate(xs):
        for j, y in enumerate((MOD_Y - 1.85, MOD_Y + 1.85)):
            bx(f"StackCol{i}{j}", (0.2, 0.2, UB - MAT_Z), P(x, y, (MAT_Z + UB) / 2), MT["steel"], g, 0.01)
            bx(f"StackColBase{i}{j}", (0.36, 0.36, 0.03), P(x, y, MAT_Z + 0.015), MT["trim"], g)
        bx(f"StackBeam{i}", (0.2, 3.9, 0.2), P(x, MOD_Y, UB - 0.1), MT["steel"], g, 0.01)
        saddle(f"USaddle{i}", x, MOD_Y, 1.3, UB, 0.26, g, cz=CZ_U)
    for j, y in enumerate((MOD_Y - 1.85, MOD_Y + 1.85)):
        bx(f"StackTie{j}", (2 * xs[1] - 0.2, 0.16, 0.16), P(0, y, UB - 0.1), MT["steel"], g, 0.01)
    # the way up: a glazed shaft (0.9 m across inside) with a ladder from the lower floor to the upper floor, so the
    # climb shows from outside; hatches in both hulls open into it
    z0, z1 = CZ + R - 0.15, CZ_U - R + 0.15
    glass = zcyl("StackShaft", 0.45, z0, z1, MT["greenglass"], g, xy=(SHAFT_X, MOD_Y), segs=24)
    glass.visible_shadow = False
    for k in range(6):
        a = math.radians(30 + 60 * k)
        zcyl(f"StackShaftPost{k}", 0.022, z0, z1, MT["hull"], g, xy=(SHAFT_X + 0.46 * math.cos(a), MOD_Y + 0.46 * math.sin(a)), segs=6)
    for k, zc in enumerate((CZ + R + 0.08, CZ_U - R - 0.08)):
        zcyl(f"StackShaftCollar{k}", 0.48, zc - 0.05, zc + 0.05, MT["accent"], g, xy=(SHAFT_X, MOD_Y), segs=24)
    K.ladder("StackLadder", P(SHAFT_X, MOD_Y + 0.33, CZ - 1.05), CZ_U - 1.05, (0, -1), g, cage=False, width=0.4)


def cupola(g, x, y, top):
    """Mk III: a small glazed observation cupola on the upper module's crown, between the last rib and the end ring."""
    zcyl("CupolaBase", 0.46, top - 0.12, top + 0.25, MT["hull"], g, xy=(x, y), segs=20)
    zcyl("CupolaRing", 0.5, top + 0.2, top + 0.28, MT["accent"], g, xy=(x, y), segs=20)
    dome = sphere("CupolaGlass", 0.42, (x, y, top + 0.28), MT["greenglass"], g, 16)
    dome.scale = (1, 1, 0.75)
    dome.visible_shadow = False
    for k in range(6):
        a = math.radians(60 * k)
        pts = [P(x + 0.425 * math.cos(a) * math.cos(t), y + 0.425 * math.sin(a) * math.cos(t), top + 0.28 + 0.32 * math.sin(t))
               for t in (math.radians(v) for v in (0, 30, 60, 90))]
        for j, (a_, b_) in enumerate(zip(pts, pts[1:])):
            beam(f"CupolaRib{k}{j}", a_, b_, 0.035, MT["hull"], g)


def escape_hatch(p, s, g, my):
    """A one-time emergency exit in the end hatch at end s: a red panel in a yellow warning ring, held by eight
    explosive bolts, with a recessed pull handle; under it a rope-ladder pack. The panel hangs on <p>EscapePanel<s>
    (fired: it blows outward and falls away) and the rope ladder on <p>EscapeLadder<s> (rest scale Z 0.001 = rolled
    up; fired: scale Z 1 hangs it to the ground)."""
    x = s * (LEN / 2 + R * 0.4)
    cylinder(f"{p}Hatch{s}", 0.58, 0.12, (x, my, CZ), MT["trim"], g, axis="X", segments=24)
    ring = torus(f"{p}EscapeRing{s}", 0.54, 0.035, (x + s * 0.06, my, CZ), MT["hazard"], g, segs=28)
    ring.rotation_euler = (0, math.pi / 2, 0)
    pc = P(x + s * 0.08, my, CZ)
    parts = [cylinder(f"{p}EscapeDisc{s}", 0.48, 0.05, pc, MT["valve"], g, axis="X", segments=24)]
    for k in range(8):
        a = math.radians(22.5 + 45 * k)
        parts.append(cylinder(f"{p}EscapeBolt{s}{k}", 0.03, 0.04, pc + P(s * 0.03, 0.42 * math.cos(a), 0.42 * math.sin(a)), MT["dark"], g, axis="X", segments=6))
    parts.append(bx(f"{p}EscapeRecess{s}", (0.03, 0.3, 0.12), pc + P(s * 0.02, 0, -0.18), MT["dark"], g, 0.01))
    parts.append(bx(f"{p}EscapeHandle{s}", (0.05, 0.24, 0.04), pc + P(s * 0.05, 0, -0.18), MT["hazard"], g, 0.01))
    piv = empty(f"{p}EscapePanel{s}", pc, g)
    for o in parts:
        o.parent = piv
        o.location = o.location - pc
    bx(f"{p}EscapePack{s}", (0.17, 0.5, 0.24), P(s * 3.92, my, CZ - 0.66), MT["hazard"], g, 0.03)   # rope ladder, packed
    top = P(s * 4.08, my, CZ - 0.55)
    lh = top.z - MAT_Z
    lad = []
    for k, dy in enumerate((-0.18, 0.18)):
        lad.append(K.strut(f"{p}EscapeRope{s}{k}", top + P(0, dy, 0), top + P(0, dy, -lh), 0.01, MT["cable"], g, 5))
        lad.append(bx(f"{p}EscapeHook{s}{k}", (0.12, 0.03, 0.04), top + P(-s * 0.06, dy, 0.02), MT["steel"], g))
    for k in range(int(lh / 0.3)):
        lad.append(bx(f"{p}EscapeRung{s}{k}", (0.03, 0.4, 0.03), top + P(0, 0, -0.3 * (k + 1)), MT["hazard"], g))
    lp = empty(f"{p}EscapeLadder{s}", top, g)
    for o in lad:
        o.parent = lp
        o.location = o.location - top
    lp.scale = (1, 1, 0.001)


def module_at(g, MOD_Y, p, face, escape=(), CZ=CZ, roof=True, cupola=False, ladder=None):  # noqa: N803  (shadow the globals on purpose: any axis)
    """One module on the axis y = MOD_Y at height CZ; portholes and cheat line on the face side (-1 front, +1 back);
    roof = walkway, ladder and roof gear (False under a stacked floor); cupola = a glazed cupola at the walkway's
    east end instead of the roof box (Mk III's top); ladder = (side, offset from the axis) of the roof ladder, default
    the side away from the face at 0.75. Only module DRESS carries the dressing points."""
    cylinder(f"{p}Shell", R, LEN, (0, MOD_Y, CZ), MT["hull"], g, axis="X", segments=32)
    for s in (-1, 1):
        cap = sphere(f"{p}EndCap{s}", R * 0.985, (s * LEN / 2, MOD_Y, CZ), MT["hull"], g, 24)
        cap.scale = (0.42, 1, 1)
        ring_x(f"{p}EndRing{s}", R + 0.03, 0.09, s * LEN / 2, MT["accent"], g, y=MOD_Y, z=CZ)
        if s in escape:
            escape_hatch(p, s, g, MOD_Y)
            continue
        cylinder(f"{p}Hatch{s}", 0.55, 0.12, (s * (LEN / 2 + R * 0.4), MOD_Y, CZ), MT["trim"], g, axis="X", segments=16)
        cylinder(f"{p}HatchPort{s}", 0.22, 0.14, (s * (LEN / 2 + R * 0.4 + 0.01), MOD_Y, CZ + 0.05), MT["glass"], g, axis="X", segments=12)
    for k, x in enumerate(RIB_X):   # side ribs between the two portholes of each pair
        ring_x(f"{p}Rib{k}", R + 0.02, 0.055, x, MT["panel"], g, y=MOD_Y, z=CZ)
    # the orange cheat line along the front, portholes over it
    b = math.asin(0.55 / R)   # the line sits 0.55 below the axis; lie it on the hull there
    for k, (x0, x1) in enumerate(((-3.2, -1.0), (1.0, 3.2))):
        bx(f"{p}CheatLine{k}", (x1 - x0, 0.03, 0.2), P((x0 + x1) / 2, MOD_Y + face * (R + 0.005) * math.cos(b), CZ - (R + 0.005) * math.sin(b)),
           MT["accent"], g, rot=(-face * b, 0, 0)).visible_shadow = False
    for k, x in enumerate((-2.55, -1.55, 1.55, 2.55)):
        a = math.radians(14)   # a little above the equator, so the camera sees them
        y, z = MOD_Y + face * R * math.cos(a), CZ + R * math.sin(a)
        for nm, r, d, m in (("PortRim", 0.3, 0.1, MT["trim"]), ("Port", 0.22, 0.13, MT["window"])):
            o = cylinder(f"{p}{nm}{k}", r, d, (x, y, z), m, g, axis="Y", segments=14)
            o.rotation_euler.x += face * a   # 90° -+ a points the disc along the hull's normal there
            o.visible_shadow = False
        if STACKED:   # Mk III: a steel storm shutter hinged over each porthole, propped open like a visor
            nrm, tan = P(0, face * math.cos(a), math.sin(a)), P(0, -face * math.sin(a), math.cos(a))
            hinge = P(x, y, z) + tan * 0.33 + nrm * 0.07
            d = nrm * math.cos(math.radians(35)) - tan * math.sin(math.radians(35))
            K.obox(f"{p}Shutter{k}", (0.03, 0.5, 0.64), hinge + d * 0.25, d, MT["steel"], g, up=P(1, 0, 0))
            cylinder(f"{p}ShutterHinge{k}", 0.025, 0.66, hinge, MT["dark"], g, axis="X", segments=6)
    # roof: one deck at the landing's height (just over the end rings): a diamond-plate walkway on brackets over the
    # crown, a grated landing at the west end where the caged ladder comes up, one handrail all the way round
    if HABBLOCK:   # Mk IV: bolted steel armour plates low on the face side, between the saddles
        be = math.radians(63)
        segs_ = ((-3.0, -2.18), (-1.92, -0.18), (0.18, 1.92)) + (() if p in ("B", "U") else ((2.22, 3.0),))   # B: power feeds, U: the stair shaft
        for k, (x0, x1) in enumerate(segs_):
            y, z = MOD_Y + face * (R + 0.02) * math.cos(be), CZ - (R + 0.02) * math.sin(be)
            bx(f"{p}Armour{k}", (x1 - x0, 0.035, 0.55), P((x0 + x1) / 2, y, z), MT["steel"], g, 0.01, rot=(-face * be, 0, 0))
    if not roof:
        return
    top = CZ + R
    sd, off = ladder or (-face, 0.75)                 # ladder side (+-1 in y) and its distance off the axis
    ly, lz = MOD_Y + sd * off, top + 0.13             # ladder line y; deck top (end ring top is top + 0.12)
    lx0, lx1, xe = -LEN / 2 - 1.0, -LEN / 2 + 0.5, (RIB_X[-1] - 0.15 if cupola else LEN / 2 - 0.5)
    diamond_plate(f"{p}RoofWalk", (xe - lx1, 0.7, 0.055), P((lx1 + xe) / 2, MOD_Y, lz - 0.0275), MT["steel"], g)   # rests on the ribs
    for i, x in enumerate(v for v in (-2.6, -1.0, 1.0, 2.6) if v < xe - 0.1):
        for j, yy in enumerate((-0.27, 0.27)):
            zs = CZ + math.sqrt(R * R - yy * yy)
            hb = lz - 0.055 - zs + 0.01
            bx(f"{p}WalkBracket{i}{j}", (0.06, 0.06, hb), P(x, MOD_Y + yy, zs + hb / 2 - 0.005), MT["trim"], g)
    # rungs on the landing's outer edge: the climber goes up outside it, inside the cage, and steps through the rails
    K.ladder(f"{p}RoofLadder", P(lx0, ly, MAT_Z), lz, (-1, 0), g)
    yn, yw, yl = MOD_Y - sd * 0.35, MOD_Y + sd * 0.35, ly + sd * 0.22   # walkway edges (far, ladder side), landing's far edge
    ya, yb = sorted((yn, yl))
    grating(f"{p}RoofLanding", (lx1 - lx0, yb - ya, 0.05), P((lx0 + lx1) / 2, (ya + yb) / 2, lz - 0.025), MT["grate"], g, along="x", pitch=0.05, cross=0.15)
    railing(f"{p}RoofRail", [(lx0 + 0.02, ly - sd * 0.25), (lx0 + 0.02, yn), (xe, yn), (xe, yw), (lx1, yw), (lx1, yl), (lx0 + 0.05, yl)],
            lz, g, h=0.9, post=0.8)
    bx(f"{p}Radiator", (2.2, 0.06, 0.9), P(-1.3, MOD_Y + 0.75, top + 0.42), MT["panel"], g, rot=(math.radians(-18), 0, 0))
    for j in range(6):
        bx(f"{p}RadFin{j}", (0.03, 0.09, 0.86), P(-2.3 + j * 0.4, MOD_Y + 0.75, top + 0.42), MT["steel"], g, rot=(math.radians(-18), 0, 0))
    if cupola:
        globals()["cupola"](g, 2.7, MOD_Y, top)
    else:
        bx(f"{p}RoofBox", (0.5, 0.5, 0.45), P(xe - 0.32, MOD_Y, lz + 0.225), MT["foil"], g, 0.04)     # at the walkway's end
    vy = MOD_Y + face * 0.6                           # vent off the walkway, on the near slope
    zcyl(f"{p}RoofVent", 0.14, top - 0.2, top + 0.55, MT["steel"], g, xy=(0.9, vy), segs=10)
    zcyl(f"{p}RoofVentCap", 0.2, top + 0.55, top + 0.62, MT["trim"], g, xy=(0.9, vy), segs=10)
    if p != DRESS:
        return
    K.point("RoofSpot0", P(-0.4, MOD_Y, lz), g)
    K.point("RoofSpot1", P(min(1.6, xe - 0.3), MOD_Y, lz), g)
    K.point("HabLight", P(0, MOD_Y - R - 1.6, 2.6), g)   # the porch light (same spot at every mark)
    K.point("SparkPoint", P(xe - 0.32, MOD_Y, lz + 0.5), g)


def airlock(g):
    w, d, h, y, z0, yf = LOCK_W, LOCK_D, LOCK_H, LOCK_Y, Z0, YF
    bx("LockBody", (w, d, h), P(0, y, z0 + h / 2), MT["hull"], g, 0.06)
    bx("LockRoof", (w + 0.16, d + 0.1, 0.1), P(0, y, z0 + h + 0.05), MT["accent"], g, 0.02)
    bx("LockBand", (w + 0.03, d + 0.03, 0.22), P(0, y, z0 + 0.3), MT["owner"], g)
    hatch("", g, yf, z0 + 0.98, {"frame": MT["trim"], "leaf": MT["panel"], "metal": MT["steel"], "valve": MT["valve"], "window": MT["window"]})
    if COMPLEX:   # Mk V: a blast door rolled up in a housing on the airlock roof; it drops down guide channels at the corners
        bx("BlastHousing", (1.8, 0.42, 0.38), P(0, yf - 0.05, z0 + h + 0.1 + 0.19), MT["steel"], g, 0.03)
        K.stripes("BlastStripes", P(-0.85, yf - 0.25), P(0.85, yf - 0.25), 0.14, z0 + h + 0.483, g)   # on its top
        for k, x in enumerate((-0.8, 0.8)):
            bx(f"BlastChannel{k}", (0.06, 0.06, h), P(x * 1.0125, yf - 0.03, z0 + h / 2), MT["steel"], g)   # x 0.78..0.84: clear of the keypad
    bx("DoorLamp", (0.7, 0.07, 0.07), P(0, yf - 0.05, z0 + 2.0), MT["lamp"], g).visible_shadow = False
    bx("DoorPad", (0.1, 0.03, 0.16), P(0.72, yf - 0.03, z0 + 1.05), MT["window"], g).visible_shadow = False
    K.marker("SignFront", P(0, yf - 0.04, z0 + h - 0.02), (math.radians(90), 0, 0), 1.5, 0.16, g)
    # porch deck, steps, rails: the deck runs further left (the hinge side) so the hatch can swing flat against the wall
    x0, x1 = PORCH_X
    pd = PORCH_D
    grating("Porch", (x1 - x0, pd, 0.07), P((x0 + x1) / 2, yf - pd / 2, z0 - 0.03), MT["grate"], g, along="y", pitch=0.06, cross=0.2)
    # stair: treads fixed between two deep stringers (flat bar on edge) that run from under the porch's front edge to
    # base plates on the mat; the stringer's centre line passes through the treads' centres
    n, sw, sd = 4, 0.05, 0.22                  # treads; stringer thickness and depth
    rise = (z0 - MAT_Z) / (n + 1)
    ty = [yf - pd - 0.12 - j * 0.3 for j in range(n)]
    tz = [z0 - 0.03 - (j + 1) * rise for j in range(n)]
    for j in range(n):
        grating(f"Step{j}", (2 * 0.62 - sw + 0.01, 0.3, 0.05), P(0, ty[j], tz[j]), MT["grate"], g, along="x", pitch=0.05, cross=0.1)
    slope = (tz[0] - tz[-1]) / (ty[0] - ty[-1])          # z per y along the treads' centre line
    zl = lambda y: tz[0] + slope * (y - ty[0])           # noqa: E731
    ya = yf - pd + 0.04                                   # top end, tucked under the porch deck
    yb = ty[0] + (MAT_Z + sd / 2 - tz[0]) / slope        # bottom end: the stringer's lower edge meets the mat
    for s in (-1, 1):
        a_, b_ = P(s * 0.62, ya, zl(ya)), P(s * 0.62, yb, zl(yb))
        K.obox(f"Stringer{s}", (sw, (b_ - a_).length, sd), (a_ + b_) / 2, b_ - a_, MT["trim"], g)
        bx(f"StringerBase{s}", (0.14, 0.24, 0.02), P(s * 0.62, yb - 0.05, MAT_Z + 0.01), MT["trim"], g)
        bx(f"StringerCleat{s}", (0.12, 0.08, 0.16), P(s * 0.62, yf - pd + 0.04, z0 - 0.15), MT["trim"], g)   # bolted to the porch frame
    for k, (x, yy) in enumerate(((x0 + 0.1, yf - pd + 0.1), (x1 - 0.1, yf - pd + 0.1), (x0 + 0.1, yf - 0.1))):
        zcyl(f"PorchLeg{k}", 0.05, MAT_Z, z0 - 0.05, MT["steel"], g, xy=(x, yy), segs=6)
    # each porch rail runs on down its side of the stair as one bent tube
    foot = yb - 0.08                          # the bottom rail posts stand on the stringer base plates
    railing("PorchRailL", [(x0 + 0.02, yf - 0.02), (x0 + 0.02, yf - pd), (-0.62, yf - pd)], z0, g, h=0.85, post=0.9, extra=[(-0.62, foot, MAT_Z)])
    railing("PorchRailR", [(x1 - 0.02, yf - 0.02), (x1 - 0.02, yf - pd), (0.62, yf - pd)], z0, g, h=0.85, post=0.9, extra=[(0.62, foot, MAT_Z)])


def utilities(g):
    # water tank, back left
    tx, ty = -4.1, 2.9 + BK
    zcyl("WaterTank", 0.75, MAT_Z + 0.35, MAT_Z + 2.45, MT["hull"], g, xy=(tx, ty), segs=20, bev=0.1)
    K.band("WaterBand", 0.76, MAT_Z + 1.2, MAT_Z + 1.6, MT["water"], g, xy=(tx, ty), segs=20)
    for j in range(3):
        a = math.radians(90 + j * 120)
        zcyl(f"TankLeg{j}", 0.06, MAT_Z, MAT_Z + 0.5, MT["steel"], g, xy=(tx + 0.6 * math.cos(a), ty + 0.6 * math.sin(a)), segs=6)
    bent_pipe("WaterPipe", [P(tx + 0.75, ty - 0.2, MAT_Z + 0.7), P(tx + 1.5, ty - 0.2, MAT_Z + 0.7), P(tx + 1.5, MY_BACK + 1.2, MAT_Z + 0.7),
                            P(tx + 1.5, MY_BACK + 1.2, CZ - math.sqrt(R * R - 1.2 * 1.2) + 0.02)], 0.07, MT["copper"], g)
    if TWIN:   # a second tank behind the first; its line tees into the first tank's line at the corner
        t2 = ty + 1.6
        zcyl("WaterTank2", 0.75, MAT_Z + 0.35, MAT_Z + 2.45, MT["hull"], g, xy=(tx, t2), segs=20, bev=0.1)
        K.band("WaterBand2", 0.76, MAT_Z + 1.2, MAT_Z + 1.6, MT["water"], g, xy=(tx, t2), segs=20)
        for j in range(3):
            a = math.radians(90 + j * 120)
            zcyl(f"Tank2Leg{j}", 0.06, MAT_Z, MAT_Z + 0.5, MT["steel"], g, xy=(tx + 0.6 * math.cos(a), t2 + 0.6 * math.sin(a)), segs=6)
        bent_pipe("WaterPipe2", [P(tx + 0.75, t2 - 0.2, MAT_Z + 0.7), P(tx + 1.5, t2 - 0.2, MAT_Z + 0.7), P(tx + 1.5, ty - 0.13, MAT_Z + 0.7)],
                  0.07, MT["copper"], g, flange=False)
    # air handler with ducts into the shell, right of the airlock
    ax, ay = 3.5, -2.3
    uw = 2.0 if TWIN else 1.5   # Mk I: a bigger unit serving both modules
    bx("AirUnit", (uw, 1.1, 1.1), P(ax, ay, MAT_Z + 0.65), MT["panel"], g, 0.05)
    bx("AirGrille", (uw - 0.4, 0.04, 0.6), P(ax, ay - 0.56, MAT_Z + 0.7), MT["dark"], g)
    if GARDEN:   # Mk II: a dust filter box over the intake grille, with a pleated face
        bx("DustFilter", (uw - 0.3, 0.2, 0.8), P(ax, ay - 0.65, MAT_Z + 0.72), MT["panel"], g, 0.02)
        for j in range(9):
            bx(f"DustPleat{j}", (0.03, 0.03, 0.66), P(ax - (uw - 0.5) / 2 + j * (uw - 0.5) / 8, ay - 0.76, MAT_Z + 0.72), MT["dark"], g)
    for j, fx_ in enumerate((-0.45, 0.45) if TWIN else (0.0,)):
        zcyl(f"AirFan{j}", 0.36, MAT_Z + 1.2, MAT_Z + 1.3, MT["dark"], g, xy=(ax + fx_, ay), segs=14)
    bx("AirSkid", (uw + 0.2, 1.3, 0.1), P(ax, ay, MAT_Z + 0.05), MT["trim"], g)
    # pipe ends stop on the hull surface, so their end flange reads as the hull collar
    dx = ax - 0.6   # over the straight hull (ends at 3.3), clear of the end ring, portholes and cheat line
    bent_pipe("Duct0", [P(dx, ay + 0.55, MAT_Z + 0.85), P(dx, MOD_Y - R - 0.5, MAT_Z + 0.85), P(dx, MOD_Y - R - 0.5, CZ - 0.2),
                        P(dx, MOD_Y - math.sqrt(R * R - 0.04) + 0.02, CZ - 0.2)], 0.17, MT["panel"], g)
    # return line: low under the supply duct's run, then up into the hull side just below the cheat line
    rx, ry = ax - 1.1, ay + 1.05
    bent_pipe("Duct1", [P(ax + 0.2, ay + 0.55, MAT_Z + 0.5), P(ax + 0.2, ry, MAT_Z + 0.5), P(rx, ry, MAT_Z + 0.5), P(rx, ry, CZ - 0.8),
                        P(rx, MOD_Y - math.sqrt(R * R - 0.64) + 0.02, CZ - 0.8)], 0.12, MT["steel"], g)
    if TWIN:   # supply and return to the back module: up the east side past module 1's end, into the gap, into its front face
        gy = MOD_Y + 2.15                      # the gap between the modules
        bent_pipe("Duct2", [P(4.3, ay + 0.55, MAT_Z + 0.85), P(4.3, gy, MAT_Z + 0.85), P(dx, gy, MAT_Z + 0.85), P(dx, gy, CZ - 0.2),
                            P(dx, MY2 - math.sqrt(R * R - 0.04) + 0.02, CZ - 0.2)], 0.17, MT["panel"], g)
        bent_pipe("Duct3", [P(ax + uw / 2, ay, MAT_Z + 0.5), P(4.75, ay, MAT_Z + 0.5), P(4.75, gy - 0.33, MAT_Z + 0.5), P(rx, gy - 0.33, MAT_Z + 0.5),
                            P(rx, gy - 0.33, CZ - 0.8), P(rx, MY2 - math.sqrt(R * R - 0.64) + 0.02, CZ - 0.8)], 0.12, MT["steel"], g)
    # power boxes; each feeds the back module through conduit at knee height that rises beside a jack leg to a
    # junction box on the hull's underside (cable glands where it leaves the box)
    bx("PowerBox", (0.9, 0.7, 1.3), P(4.6, 2.6 + BK, MAT_Z + 0.65), MT["trim"], g, 0.04)
    bx("PowerDoor", (0.7, 0.03, 1.0), P(4.6, 2.24 + BK, MAT_Z + 0.7), MT["hazard"], g)
    if TWIN:   # the left solar wings feed this one
        bx("PowerBox2", (0.9, 0.7, 1.3), P(3.5, 2.4 + BK, MAT_Z + 0.65), MT["trim"], g, 0.04)
        bx("PowerDoor2", (0.7, 0.03, 1.0), P(3.5, 2.04 + BK, MAT_Z + 0.7), MT["hazard"], g)
    zc_ = MAT_Z + 0.25
    face_back = 1                            # the boxes stand behind the back module
    fy = MY_BACK + face_back * 1.05          # rise point: under the hull, below the orange line (and inside the jacks)
    feeds = ([[P(4.13, 2.6 + BK, zc_), P(2.65, 2.6 + BK, zc_), P(2.65, fy, zc_)]] if not TWIN else
             [[P(3.03, 2.4 + BK, zc_), P(2.65, 2.4 + BK, zc_), P(2.65, fy, zc_)],
              [P(5.07, 2.6 + BK, zc_), P(5.3, 2.6 + BK, zc_), P(5.3, fy - 0.12, zc_), P(2.95, fy - 0.12, zc_)]])
    for i, run in enumerate(feeds):
        top = run[-1].copy()
        top.z = CZ - math.sqrt(R * R - (top.y - MY_BACK) ** 2) + 0.03
        bent_pipe(f"PowerFeed{i}", run + [top], 0.028, MT["steel"], g, bend=3, segs=8, flange=False, welds=False)
        d = (run[1] - run[0]).normalized()
        cylinder(f"PowerGland{i}", 0.045, 0.05, run[0] - d * 0.01, MT["dark"], g, axis="X" if abs(d.x) > 0.5 else "Y", segments=8)
        bx(f"HullJunction{i}", (0.2, 0.16, 0.16), top + P(0, 0, 0.04), MT["trim"], g, 0.02)
        for j in range(1, len(run) - 1 + 1):   # standoff clamps on the low run
            a, b = run[j - 1], run[j]
            c = (a + b) / 2
            bx(f"FeedClamp{i}{j}", (0.07, 0.07, zc_ - MAT_Z), P(c.x, c.y, (MAT_Z + zc_) / 2), MT["trim"], g)
    for j in range(3):
        zcyl(f"Bottle{j}", 0.17, MAT_Z, MAT_Z + 1.25, MT["valve"] if j == 1 else MT["hull"], g, xy=(BOT_X + j * 0.4, -1.2), segs=10, bev=0.06)
    bx("BottleRack", (1.35, 0.5, 0.08), P(BOT_X + 0.4, -1.2, MAT_Z + 0.85), MT["trim"], g)
    for j, (x, y, s, yaw, m) in enumerate([(-3.6, -3.0, 0.9, 12, "accent"), (-4.6, -2.9, 0.7, -8, "panel"), (-3.7, -3.05, 0.55, 30, "hull")]):
        z = MAT_Z + s / 2 + (0.9 if j == 2 else 0)
        bx(f"Crate{j}", (s, s, s), P(x, y, z), MT[m], g, 0.04, rot=(0, 0, math.radians(yaw)))


def solar(g):
    # two wings a row on tube frames behind the modules, tilted to the front (Mk I: two rows)
    y0, pby = 3.9 + BK, 2.6 + BK           # first row's centre line, power box centre y
    for k, (dy, x) in enumerate((dy, x) for dy in ROWS for x in (-0.6, 3.5)):
        y, z = y0 + dy, MAT_Z + 1.9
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
        bent_pipe(f"SolarDrop{k}", [P(jx, jy, MAT_Z + 0.42), P(jx, jy, TRAY_Z + 0.03)], 0.018, MT["steel"], g, segs=6, flange=False, welds=False)
    # a ladder cable tray under each row's junction boxes; row 2's comes round the east edge to row 1's, which runs on
    # behind the power boxes; a conduit rises from it into each box's back
    ty = [y0 + dy - 0.86 for dy in ROWS]      # tray centre lines: just in front of each row's front legs
    xe_ = 5.25 if TWIN else 4.9
    K.cable_tray("TrayRow1", [(0.62, ty[0]), (xe_, ty[0])], TRAY_Z, MAT_Z, g, MT["cable"], cables=2 if not TWIN else 4)
    if TWIN:
        K.cable_tray("TrayRow2", [(0.62, ty[1]), (xe_, ty[1]), (xe_, ty[0])], TRAY_Z, MAT_Z, g, MT["cable"], cables=2)
    for i, (bxx, back) in enumerate([(4.6, pby + 0.35)] + ([(3.5, 2.4 + BK + 0.35)] if TWIN else [])):
        bent_pipe(f"BoxFeed{i}", [P(bxx, ty[0], TRAY_Z + 0.03), P(bxx, ty[0], MAT_Z + 0.45), P(bxx, back - 0.02, MAT_Z + 0.45)], 0.022, MT["steel"], g,
                  bend=3, segs=6, flange=False, welds=False)


def BEDS(xc):  # noqa: N802
    """Mk II grow beds (x, y from, y to, plants a row): the west one starts past the tube door, the east one stops
    short of the recycler."""
    return ((xc - 0.95, MOD_Y + 1.0, GY1 - 0.3, 8), (xc + 0.95, GY0 + 0.3, GY1 - 0.9, 14))


def door_wall(g, x, z0, mt, wall, p="", opened=0):
    """Mk II: where the tube meets the greenhouse's west wall, an opaque panel just inside the glass carrying a hatch
    (the airlock's kind) that faces into the greenhouse; `opened` swings it (degrees, inward)."""
    bx(f"{p}GreenDoorWallPanel", (0.06, 2.0, 2.05), P(x + 0.03, MOD_Y, z0 + 1.025), wall, g)
    e = empty(f"{p}GreenDoorWall", P(x + 0.06, MOD_Y, 0), g)
    e.rotation_euler.z = math.radians(90)      # the hatch builder faces local -Y: turned to face +X, into the greenhouse
    hatch(f"{p}Green", e, 0.0, z0 + 0.98, mt).rotation_euler.z = -math.radians(opened)


def greenhouse(g):
    """Mk II: a glazed vaulted greenhouse on a raised deck at module floor height east of the front module, joined
    to its east end hatch by a short tube; skirt armour hides the deck legs; two grow beds, grow lights, a water
    recycler inside."""
    z0 = CZ - 1.05                                   # deck top = module floor
    xc, yc, w, ln = (GX0 + GX1) / 2, (GY0 + GY1) / 2, GX1 - GX0, GY1 - GY0
    bx("GreenDeck", (w, ln, 0.15), P(xc, yc, z0 - 0.075), MT["trim"], g, 0.02)
    for i, x in enumerate((GX0 + 0.25, xc, GX1 - 0.25)):
        for j, y in enumerate((GY0 + 0.25, yc, GY1 - 0.25)):
            zcyl(f"GreenLeg{i}{j}", 0.07, MAT_Z, z0 - 0.15, MT["steel"], g, xy=(x, y), segs=8)
    for k, (cx, cy, sx, sy) in enumerate(((xc, GY0 + 0.02, w, 0.04), (xc, GY1 - 0.02, w, 0.04), (GX0 + 0.02, yc, 0.04, ln - 0.08), (GX1 - 0.02, yc, 0.04, ln - 0.08))):
        bx(f"GreenSkirt{k}", (sx, sy, z0 - 0.15 - MAT_Z), P(cx, cy, (MAT_Z + z0 - 0.15) / 2), MT["steel"], g, 0.01)
    prof = [(-w / 2, 0.0), (-w / 2, 1.8), (-1.0, 2.6), (0.0, 2.9), (1.0, 2.6), (w / 2, 1.8), (w / 2, 0.0)]
    bm = bmesh.new()
    rows = [[bm.verts.new((xc + px, y, z0 + pz)) for px, pz in prof] for y in (GY0, GY1)]
    for k in range(len(prof) - 1):
        bm.faces.new((rows[0][k], rows[0][k + 1], rows[1][k + 1], rows[1][k]))
    for row in rows:
        bm.faces.new(row)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    K.mesh_object("GreenGlass", bm, MT["greenglass"], g).visible_shadow = False
    for i in range(7):   # frame ribs
        y = GY0 + 0.03 + (ln - 0.06) * i / 6
        for k in range(len(prof) - 1):
            beam(f"GreenRib{i}_{k}", P(xc + prof[k][0], y, z0 + prof[k][1]), P(xc + prof[k + 1][0], y, z0 + prof[k + 1][1]), 0.06, MT["hull"], g)
    for k, (px, pz) in enumerate(prof[1:-1]):   # purlins
        beam(f"GreenPurlin{k}", P(xc + px, GY0, z0 + pz), P(xc + px, GY1, z0 + pz), 0.05, MT["hull"], g)
    for k, px in enumerate((-w / 2, w / 2)):     # sills
        beam(f"GreenSill{k}", P(xc + px, GY0, z0 + 0.06), P(xc + px, GY1, z0 + 0.06), 0.1, MT["accent"], g)
    beam("GreenRidgeVent", P(xc, GY0 + 0.5, z0 + 2.95), P(xc, GY1 - 0.5, z0 + 2.95), 0.12, MT["panel"], g)
    # joining tube through the front module's east end hatch, into the greenhouse's west wall
    # walk-through tube like the modules' tunnel (floor at deck height), ending at the greenhouse wall in a door
    cylinder("GreenTube", 0.95, GX0 - 3.55, ((3.55 + GX0) / 2, MOD_Y, CZ - 0.15), MT["hull"], g, axis="X", segments=28)
    ring_x("GreenTubeBand", 0.97, 0.05, 4.4, MT["accent"], g, y=MOD_Y, z=CZ - 0.15)
    door_wall(g, GX0, z0, {"frame": MT["trim"], "leaf": MT["panel"], "metal": MT["steel"], "valve": MT["valve"], "window": MT["window"]},
              MT["hull"])
    # inside: two grow beds of plants, a grated walkway, grow lights, a water recycler
    for b, (bx_, ya, yb, n) in enumerate(BEDS(xc)):
        bx(f"GrowBed{b}", (0.7, yb - ya, 0.5), P(bx_, (ya + yb) / 2, z0 + 0.25), MT["dark"], g, 0.02)
        bx(f"GrowSoil{b}", (0.62, yb - ya - 0.08, 0.02), P(bx_, (ya + yb) / 2, z0 + 0.5), MT["soil"], g)
        for j in range(n):
            for k, dx in enumerate((-0.16, 0.16)):
                rr = 0.11 + 0.04 * ((j * 7 + k * 3 + b) % 4) / 3
                sphere(f"Plant{b}{j}{k}", rr, (bx_ + dx, ya + 0.2 + j * (yb - ya - 0.4) / (n - 1), z0 + 0.5 + rr * 0.7), MT["plant"], g, 6)
        bx(f"GrowLight{b}", (0.08, ln - 0.6, 0.04), P(bx_, yc, z0 + 2.15), MT["lamp"], g).visible_shadow = False
    grating("GreenWalk", (0.9, ln - 0.3, 0.04), P(xc, yc, z0 + 0.02), MT["grate"], g, along="y", pitch=0.06, cross=0.25)
    zcyl("Recycler", 0.32, z0, z0 + 1.3, MT["hull"], g, xy=(GX1 - 0.45, GY1 - 0.45), segs=14, bev=0.05)
    K.band("RecyclerBand", 0.33, z0 + 0.5, z0 + 0.7, MT["water"], g, xy=(GX1 - 0.45, GY1 - 0.45), segs=14)


def commons(g):
    """Mk IV: the commons dome (mess hall) west of the front module on an armoured deck, a walk-through tunnel to the
    front module's west end hatch, a collar where the third wing's east end enters it; the perimeter fence."""
    z0 = CZ - 1.05
    zcyl("CommonsDeck", DR + 0.1, z0 - 0.15, z0, MT["trim"], g, xy=(DX, DY), segs=32)
    zcyl("CommonsSkirt", DR + 0.05, MAT_Z, z0 - 0.15, MT["steel"], g, xy=(DX, DY), segs=32)
    zcyl("CommonsDrum", DR, z0, z0 + 1.6, MT["hull"], g, xy=(DX, DY), segs=40)
    if COMPLEX:   # Mk V: the dome's roof is a glazed atrium with trees in planters on the deck; drum and band open-topped
        bm = bmesh.new()
        bmesh.ops.create_uvsphere(bm, u_segments=40, v_segments=20, radius=DR)
        bmesh.ops.delete(bm, geom=[v for v in bm.verts if v.co.z < -1e-4], context="VERTS")
        dome = K.mesh_object("CommonsDome", bm, MT["greenglass"], g, P(DX, DY, z0 + 1.6), smooth=True)
        dome.visible_shadow = False
        for k, (tx, ty) in enumerate(((-0.6, -0.9), (0.8, -0.4), (-0.3, 0.9))):
            zcyl(f"AtriumPlanter{k}", 0.45, z0, z0 + 0.4, MT["panel"], g, xy=(DX + tx, DY + ty), segs=14)
            zcyl(f"AtriumSoil{k}", 0.4, z0 + 0.4, z0 + 0.42, MT["soil"], g, xy=(DX + tx, DY + ty), segs=14)
            zcyl(f"AtriumTrunk{k}", 0.07, z0 + 0.42, z0 + 1.5, MT["soil"], g, xy=(DX + tx, DY + ty), segs=8)
            sphere(f"AtriumTree{k}", 0.55, (DX + tx, DY + ty, z0 + 1.9), MT["plant"], g, 12)
    else:
        dome = sphere("CommonsDome", DR, (DX, DY, z0 + 1.6), MT["hull"], g, 40)
    dome.scale = (1, 1, 0.85)
    zcyl("CommonsBand", DR + 0.04, z0 + 1.5, z0 + 1.66, MT["accent"], g, xy=(DX, DY), segs=40)
    if COMPLEX:   # open-topped drum and band under the atrium glass
        for nm in ("CommonsDrum", "CommonsBand"):
            me = bpy.data.objects[nm].data
            bm = bmesh.new()
            bm.from_mesh(me)
            bmesh.ops.delete(bm, geom=[f for f in bm.faces if abs(f.normal.z) > 0.9], context="FACES")
            bm.to_mesh(me)
            bm.free()
    for k in range(8):   # meridian ribs
        a = math.radians(22.5 + 45 * k)
        pts = [P(DX + (DR + 0.03) * math.cos(a) * math.cos(t), DY + (DR + 0.03) * math.sin(a) * math.cos(t), z0 + 1.6 + 0.85 * (DR + 0.03) * math.sin(t))
               for t in (math.radians(v) for v in (0, 20, 40, 60, 80))]
        for j, (a_, b_) in enumerate(zip(pts, pts[1:])):
            beam(f"CommonsRib{k}{j}", a_, b_, 0.07, MT["panel"], g)
    zcyl("CommonsVent", 0.35, z0 + 1.6 + 0.85 * DR - 0.1, z0 + 1.6 + 0.85 * DR + 0.25, MT["steel"], g, xy=(DX, DY), segs=16)
    for k, deg in enumerate((240, 270, 315) if COMPLEX else (150, 190, 230, 270, 315)):   # clear of the tunnel and wings
        a = math.radians(deg)
        for nm, rr, d, m in (("CommonsPortRim", 0.3, 0.1, MT["trim"]), ("CommonsPort", 0.22, 0.13, MT["window"])):
            o = cylinder(f"{nm}{k}", rr, d, (DX + DR * math.cos(a), DY + DR * math.sin(a), z0 + 1.05), m, g, axis="Y", segments=14)
            o.rotation_euler.z = a - math.pi / 2
            o.visible_shadow = False
    x1 = DX + DR - 0.1                         # tunnel end, inside the drum
    cylinder("CommonsTube", 0.95, x1 - (-3.55), ((x1 - 3.55) / 2, MOD_Y, CZ - 0.15), MT["hull"], g, axis="X", segments=28)
    ring_x("CommonsTubeBand", 0.97, 0.05, -4.45, MT["accent"], g, y=MOD_Y, z=CZ - 0.15)
    collar = torus("WingCollar", 1.56, 0.08, (WX, DY + DR + 0.2, CZ), MT["accent"], g, segs=40)
    collar.rotation_euler = (math.pi / 2, 0, 0)
    if COMPLEX:
        collar = torus("WingDCollar", 1.56, 0.08, (DX - DR - 0.2, DY, CZ), MT["accent"], g, segs=40)
        collar.rotation_euler = (0, math.pi / 2, 0)
    # perimeter fence on the mat's edge, with a gate at the front stairs and sensor posts at the corners
    back = BK + ROWS[-1]
    fx0, fx1, fy0, fy1 = -5.5 - WEST + 0.25, 5.5 + GEXT - 0.25, -4.7 + 0.25, 5.3 + back - 0.25
    corners = [(fx0, fy0), (fx0, fy1), (fx1, fy1), (fx1, fy0)]
    runs = [((-2.6, fy0), (fx0, fy0), (fx0, fy1), (fx1, fy1), (fx1, fy0), (2.6, fy0))]
    k = 0
    for run in runs:
        for (ax_, ay_), (bx_, by_) in zip(run, run[1:]):
            a_, b_ = P(ax_, ay_, MAT_Z), P(bx_, by_, MAT_Z)
            n = max(1, round((b_ - a_).length / 2.2))
            for i in range(n):
                q = a_.lerp(b_, i / n)
                zcyl(f"FencePost{k}", 0.035, MAT_Z, MAT_Z + 1.6, MT["steel"], g, xy=(q.x, q.y), segs=6)
                k += 1
            for j, h in enumerate((0.45, 0.95, 1.45)):
                K.strut(f"FenceWire{k}_{j}", a_ + P(0, 0, h), b_ + P(0, 0, h), 0.006, MT["cable"], g, 4)
    for i, (x, y) in enumerate(((-2.6, fy0), (2.6, fy0))):   # gate posts
        zcyl(f"GatePost{i}", 0.07, MAT_Z, MAT_Z + 1.8, MT["hazard"], g, xy=(x, y), segs=8)
    if COMPLEX:
        berm(g, back)
        watch_tower(g, -17.0, -3.2)
    for i, (x, y) in enumerate(corners):   # sensor posts
        zcyl(f"SensorPost{i}", 0.06, MAT_Z, MAT_Z + 2.6, MT["steel"], g, xy=(x, y), segs=8)
        bx(f"SensorHead{i}", (0.22, 0.22, 0.16), P(x, y, MAT_Z + 2.68), MT["trim"], g, 0.02)
        sphere(f"SensorLamp{i}", 0.05, (x, y, MAT_Z + 2.8), MT["beacon"], g, 8)


def berm(g, back):
    """Mk V: a sloped earth bank 1 m outside the mat's edge (2 m wide at the foot, 0.9 m high), open at the gate."""
    K.mat("earth", "Earth", (0.36, 0.28, 0.19), 0.0, 0.95)
    x0, x1, y0, y1 = -5.5 - WEST - 1.0, 5.5 + GEXT + 1.0, -4.7 - 1.0, 5.3 + back + 1.0
    prof = [(-1.0, 0.0), (-0.3, 0.9), (0.3, 0.9), (1.0, 0.0)]
    runs = [((-3.4, y0), (x0, y0)), ((x0, y0 - 1.0), (x0, y1 + 1.0)), ((x0 - 1.0, y1), (x1 + 1.0, y1)), ((x1, y1 + 1.0), (x1, y0 - 1.0)),
            ((x1, y0), (3.4, y0))]
    for k, ((ax_, ay_), (bx_, by_)) in enumerate(runs):
        a_, b_ = P(ax_, ay_, 0), P(bx_, by_, 0)
        u = (b_ - a_).normalized()
        n = P(-u.y, u.x, 0)
        bm = bmesh.new()
        ends = [[bm.verts.new(q + n * o + P(0, 0, z)) for o, z in prof] for q in (a_, b_)]
        for i in range(len(prof) - 1):
            bm.faces.new((ends[0][i], ends[0][i + 1], ends[1][i + 1], ends[1][i]))
        bm.faces.new(ends[0])
        bm.faces.new(list(reversed(ends[1])))
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        K.mesh_object(f"Berm{k}", bm, MT["earth"], g)


def watch_tower(g, x, y):
    """Mk V: a lattice watch tower: four legs tapering to a deck at 6 m, a cabin with a window band, a rail round the
    deck open where the caged ladder (east face) comes up, a searchlight and a beacon."""
    zd = MAT_Z + 6.0
    for i, (sx, sy) in enumerate(((-1, -1), (1, -1), (1, 1), (-1, 1))):
        beam(f"TowerLeg{i}", P(x + sx * 0.75, y + sy * 0.75, MAT_Z), P(x + sx * 0.55, y + sy * 0.55, zd), 0.1, MT["steel"], g)
        bx(f"TowerFoot{i}", (0.32, 0.32, 0.04), P(x + sx * 0.75, y + sy * 0.75, MAT_Z + 0.02), MT["trim"], g)
    for j, z in enumerate((MAT_Z + 1.5, MAT_Z + 3.0, MAT_Z + 4.5)):
        w = 0.75 - 0.2 * (z - MAT_Z) / 6.0
        for i, (a_, b_) in enumerate((((-1, -1), (1, -1)), ((1, -1), (1, 1)), ((1, 1), (-1, 1)), ((-1, 1), (-1, -1)))):
            beam(f"TowerRing{j}{i}", P(x + a_[0] * w, y + a_[1] * w, z), P(x + b_[0] * w, y + b_[1] * w, z), 0.05, MT["steel"], g)
    grating("TowerDeck", (2.2, 2.2, 0.08), P(x, y, zd - 0.04), MT["grate"], g, along="y", pitch=0.06, cross=0.25)
    bx("TowerCabin", (1.5, 1.5, 0.9), P(x, y, zd + 0.45), MT["hull"], g, 0.03)
    bx("TowerWindows", (1.52, 1.52, 0.5), P(x, y, zd + 1.15), MT["window"], g)
    bx("TowerRoof", (1.8, 1.8, 0.1), P(x, y, zd + 1.45), MT["accent"], g, 0.02)
    sphere("TowerBeacon", 0.08, (x, y, zd + 1.58), MT["beacon"], g, 8)
    bx("TowerSearchlight", (0.3, 0.4, 0.3), P(x + 0.5, y - 0.5, zd + 1.68), MT["dark"], g, 0.02)
    K.ladder("TowerLadder", P(x + 1.15, y, MAT_Z), zd, (1, 0), g)
    e = 1.08
    railing("TowerRail", [(x + e, y + 0.3), (x + e, y + e), (x - e, y + e), (x - e, y - e), (x + e, y - e), (x + e, y - 0.3)], zd, g, h=0.9, post=0.8)


def mast(g):
    piv = empty("Masts", P(0, 0, MAT_Z), g)
    mx, my = -4.0, 4.3 + BK + (2.3 if TWIN else 0.0)   # open back-left corner: guys clear the water tank, the solar wing and the hull
    zcyl("MastPole", 0.07, 0, 6.6, MT["steel"], piv, xy=(mx, my), segs=8, radius2=0.04)
    zcyl("MastFoot", 0.22, 0, 0.3, MT["hazard"], piv, xy=(mx, my), segs=10)
    for j, (deg, r) in enumerate(((80, 0.95), (200, 1.4), (320, 1.5))):
        gx, gy = mx + r * math.cos(math.radians(deg)), my + r * math.sin(math.radians(deg))
        a, b = P(mx, my, 4.6), P(gx, gy, 0.06)
        u = (a - b).normalized()
        K.strut(f"Guy{j}", a, b, 0.008, MT["cable"], piv, 5)
        K.strut(f"GuyTurnbuckle{j}", b + u * 0.15, b + u * 0.45, 0.02, MT["steel"], piv, 6)
        bx(f"GuyAnchor{j}", (0.16, 0.16, 0.04), P(gx, gy, 0.02), MT["hazard"], piv, 0.01)
    bx("MastArm", (1.1, 0.05, 0.05), P(mx, my, 5.6), MT["trim"], piv)
    d = K.lathe("Dish", [(0, 0.0), (0.2, 0.02), (0.4, 0.09), (0.55, 0.2), (0.56, 0.2), (0.4, 0.07), (0.2, 0.0), (0, -0.02)], MT["hull"], piv,
                (mx + 0.55, my - 0.1, 5.75), segs=20)
    d.rotation_euler = (math.radians(55), 0, math.radians(-25))
    zcyl("Whip", 0.015, 5.6, 7.3, MT["cable"], piv, xy=(mx - 0.5, my), segs=5)
    sphere("Beacon", 0.09, P(mx, my, 6.66 + MAT_Z), MT["beacon"], g, 10)
    K.light_mast("LightMast", -5.2, -3.9, MAT_Z, 4.2, 40, piv, heads=1)
    if STACKED:   # Mk III: a second floodlight on the east front corner
        K.light_mast("LightMast2", 8.6 if GARDEN else 5.0, -4.0, MAT_Z, 4.2, 140, piv, heads=2)


def wire(name, pts, r, material, g, n=8):
    """A flowing cable: a smooth (Catmull-Rom) curve through pts, so slack cable wanders instead of running straight."""
    q = [pts[0]] + list(pts) + [pts[-1]]
    path = [0.5 * (2 * q[i + 1] + (q[i + 2] - q[i]) * t + (2 * q[i] - 5 * q[i + 1] + 4 * q[i + 2] - q[i + 3]) * t * t
                   + (3 * q[i + 1] - q[i] - 3 * q[i + 2] + q[i + 3]) * t ** 3)
            for i in range(len(pts) - 1) for t in (k / n for k in range(n))] + [pts[-1]]
    K.pipe(name, path, r, material, g, 6, joints=False)


def dressing(g):
    """The realistic pass (Basic only so far): hull plate seams, welded repair patches, a dead solar cell, more lamps,
    and slack cables that hang and wander. Every position is checked against the Basic's parts only."""
    lz, yn = CZ + R + 0.13, MOD_Y - 0.35           # roof deck top; the front roof rail's line
    for k, deg in enumerate((35, 62, 118, 145, 180)):   # plate seams along the hull, clear of portholes, line and ducts
        a = math.radians(deg)
        bx(f"Seam{k}", (LEN - 0.1, 0.014, 0.014), P(0, MOD_Y - (R - 0.004) * math.cos(a), CZ + (R - 0.004) * math.sin(a)), MT["dark"], g).visible_shadow = False
    for k, (x, deg, w) in enumerate(((-1.5, 48, 0.6), (2.65, 40, 0.5))):   # flat plates welded over old damage
        a = math.radians(deg)
        bx(f"Patch{k}", (w, 0.02, 0.42), P(x, MOD_Y - (R + 0.008) * math.cos(a), CZ + (R + 0.008) * math.sin(a)), MT["patch"], g, 0.004, rot=(-a, 0, 0))
    t = math.radians(32)                           # the solar wings' tilt
    bx("DeadCell", (0.5, 0.6, 0.064), P(3.5 - 1.65 + 0.55 * 4.5, 3.9 + BK, MAT_Z + 1.9) + P(0, math.cos(t), math.sin(t)) * 0.45, MT["dead"], g,
       rot=(t, 0, 0)).visible_shadow = False
    # lamps: a bulkhead light by the hatch, status lights on the power box, studs at the mat's corners
    bx("LockLampBase", (0.14, 0.04, 0.2), P(0.72, YF - 0.02, Z0 + 1.62), MT["trim"], g, 0.01)
    bx("LockLamp", (0.09, 0.05, 0.14), P(0.72, YF - 0.06, Z0 + 1.62), MT["bulb"], g, 0.02).visible_shadow = False
    for k, m in enumerate(("led", "bulb")):
        bx(f"PowerLed{k}", (0.05, 0.02, 0.05), P(4.35 + 0.12 * k, 2.22 + BK, MAT_Z + 1.25), MT[m], g).visible_shadow = False
    for k, (x, y) in enumerate(((-5.2, -4.4), (5.2, -4.4), (-5.2, 5.0), (5.2, 5.0))):
        zcyl(f"MatLight{k}", 0.06, MAT_Z, MAT_Z + 0.05, MT["bulb"], g, xy=(x, y), segs=8)
    # festoon work lights: a cable clipped along the front roof rail, sagging between the clips, a bulb at each low point
    fz, fy = lz + 0.88, yn - 0.06
    xs = [-4.1 + 1.15 * i for i in range(7)]
    for i, (x0, x1) in enumerate(zip(xs, xs[1:])):
        K.sagging(f"Festoon{i}", P(x0, fy, fz), P(x1, fy, fz), 0.2, 0.009, MT["cable"], g, n=8)
        zcyl(f"FestoonSocket{i}", 0.022, fz - 0.27, fz - 0.2, MT["dark"], g, xy=((x0 + x1) / 2, fy), segs=6)
        sphere(f"FestoonBulb{i}", 0.05, P((x0 + x1) / 2, fy, fz - 0.31), MT["bulb"], g, 8).visible_shadow = False
    for i, x in enumerate(xs):
        bx(f"FestoonClip{i}", (0.03, 0.09, 0.03), P(x, yn - 0.035, fz), MT["dark"], g)
    wire("FestoonLead", [P(2.48, MOD_Y - 0.255, lz + 0.32), P(2.62, yn, lz + 0.62), P(2.74, fy, lz + 0.8), P(2.8, fy, fz)], 0.009, MT["cable"], g)   # from the roof box, between the rails
    # antenna cable: droops from the mast to a gland high on the hull's back
    mx, my, a = -4.0, 4.3 + BK, math.radians(40)
    end = P(-2.6, MOD_Y + R * math.cos(a), CZ + R * math.sin(a))
    zcyl("CoaxClamp", 0.075, 5.27, 5.33, MT["dark"], g, xy=(mx, my), segs=8)
    K.sagging("Coax", P(mx + 0.06, my - 0.05, 5.3), end, 0.6, 0.012, MT["cable"], g, n=12)
    sphere("CoaxGland", 0.06, end, MT["trim"], g, 8)
    # overhead feed: from the floodlight mast to a post on the airlock roof
    post = P(-0.8, LOCK_Y, Z0 + LOCK_H + 0.1)
    zcyl("FeedPost", 0.025, post.z, post.z + 0.3, MT["steel"], g, xy=(post.x, post.y), segs=6)
    K.sagging("LightFeed", P(-5.11, -3.87, MAT_Z + 4.0), post + P(0, 0, 0.28), 0.45, 0.012, MT["cable"], g, n=12)
    # a loose power cable on the mat, from the power box round the east end to the air unit
    zg = MAT_Z + 0.035
    wire("PowerSnake", [P(5.06, 2.5 + BK, MAT_Z + 0.4), P(5.17, 2.4 + BK, MAT_Z + 0.12), P(5.2, 2.05, zg), P(5.05, 1.0, zg), P(5.22, -0.3, zg),
                        P(5.02, -1.4, zg), P(4.78, -2.1, zg), P(4.5, -2.22, MAT_Z + 0.2), P(4.26, -2.2, MAT_Z + 0.55)], 0.014, MT["cable"], g)
    for k, c in enumerate((P(5.06, 2.5 + BK, MAT_Z + 0.4), P(4.27, -2.2, MAT_Z + 0.55))):
        cylinder(f"SnakeGland{k}", 0.03, 0.05, c, MT["dark"], g, axis="X", segments=8)
    for k in range(3):                            # a spare coil by the steps, one end trailing off
        torus(f"Coil{k}", 0.26, 0.02, (-2.5, -3.5, MAT_Z + 0.03 + 0.04 * k), MT["cable"], g, segs=20)
    wire("CoilTail", [P(-2.24, -3.5, zg + 0.08), P(-2.05, -3.75, zg), P(-2.0, -4.0, zg), P(-2.3, -4.25, zg)], 0.014, MT["cable"], g)


# ---------------------------------------------------------------- damaged versions (--damage, Basic only)
#
# Each builder changes the finished Basic: it cuts holes (boolean cutters that stay outside the root, so they are never
# joined or exported), removes or re-materials parts by name, adds wreckage to the "Damage" piece, lists stains for the
# grime bake (BURNS) and fire / smoke / light for the pictures (FX; the game would use particles).

GREY, TAN, WHITE = (0.03, 0.03, 0.03), (0.55, 0.45, 0.33), (0.88, 0.92, 0.96)
FOCUS = {   # the "close" shot of each damaged version: (camera, target, lens)
    "bombard": ((11.0, -7.0, 5.0), (3.5, 0.3, 2.2), 30), "breach": ((2.2, -8.0, 3.2), (0.0, -2.0, 2.1), 32),
    "electrical": ((9.5, -3.5, 4.0), (4.4, 1.5, 1.2), 30), "airunit": ((6.5, -8.0, 3.5), (3.2, -1.8, 1.5), 30),
    "blowout": ((10.5, -4.0, 3.5), (4.2, 0.5, 2.0), 30), "tank": ((-9.5, -3.5, 4.5), (-4.2, 2.4, 1.4), 30),
    "legs": ((9.0, -10.0, 3.0), (1.5, 0.0, 2.0), 28), "sandstorm": ((-8.0, -13.0, 6.0), (-1.5, 0.0, 1.5), 30),
    "meteor": ((2.5, -9.0, 6.5), (-0.5, -0.3, 3.2), 32), "quake": ((-11.0, -11.0, 8.0), (-3.0, 0.5, 1.0), 28),
    "lightning": ((-14.0, -9.0, 4.0), (-3.5, 3.5, 7.5), 20), "acid": ((5.0, -9.0, 7.5), (0.3, 0.2, 2.6), 28),
    "wildlife": ((-3.5, -9.5, 3.2), (-0.8, -1.2, 1.9), 28)}


def hull_pt(x, deg, out=0.0):
    """A point on the front module's hull at x, `deg` up round it from the front (90 = the crown), and the normal there."""
    a = math.radians(deg)
    n = P(0, -math.cos(a), math.sin(a))
    return P(x, MOD_Y, CZ) + n * (R + out), n


def objs(pattern):
    return [o for o in bpy.data.objects if o.type == "MESH" and re.fullmatch(pattern, o.name)]


def gone(pattern):
    for o in objs(pattern):
        bpy.data.objects.remove(o)


def swap(pattern, key):
    for o in objs(pattern):
        o.data.materials[0] = MT[key]


def cut_with(name, bm, pattern, loc=(0, 0, 0)):
    """Cut the cutter mesh bm out of every part whose name matches; the cut faces come out charred."""
    cut = K.mesh_object(name, bm, MT["burnt"], None, loc)
    cut.hide_render = cut.hide_viewport = True
    for o in objs(pattern):
        m = o.modifiers.new("Cut", "BOOLEAN")
        m.object = cut
        m.material_mode = "TRANSFER"


def breach(name, spots, pattern, rnd, sub=3):
    """Jagged holes: spots = [(centre, radius)] (keep them apart: one cutter mesh)."""
    bm = bmesh.new()
    for c, r in spots:
        for v in bmesh.ops.create_icosphere(bm, subdivisions=sub, radius=r)["verts"]:
            v.co = v.co * rnd.uniform(0.8, 1.12) + c
    cut_with(name, bm, pattern)


def petals(g, name, c, n, r, count, rnd, inward=False, skip=None, mat="hull"):
    """Torn plate curled out of (or punched into) the rim of a hole at c, normal n, radius r."""
    u = n.orthogonal().normalized()
    v = n.cross(u)
    k_ = r / 0.7
    for k in range(count):
        a = math.radians(k * 360 / count + rnd.uniform(-10, 10))
        rad = u * math.cos(a) + v * math.sin(a)
        if skip and skip(rad):
            continue
        d = (rad * rnd.uniform(0.3, 0.9) * (-1 if inward else 1) + n * (-1 if inward else 1)).normalized()
        K.obox(f"{name}{k}", (rnd.uniform(0.2, 0.4) * k_, rnd.uniform(0.3, 0.55) * k_, 0.012), c + rad * r * (0.9 if inward else 1.0) + d * 0.16 * k_, d, MT[mat], g, up=n - rad)


def frames(g, name, c, n, r, count, rnd):
    """Broken frames standing out of a hole."""
    u = n.orthogonal().normalized()
    v = n.cross(u)
    for k in range(count):
        a = math.radians(20 + k * 360 / count)
        rad = u * math.cos(a) + v * math.sin(a)
        beam(f"{name}{k}", c - n * 0.7 * r + rad * 0.2 * r, c + n * rnd.uniform(0.0, 0.35) * r + rad * rnd.uniform(0.3, 0.65) * r, 0.045, MT["burnt"], g)


def cables(g, name, c, n, r, rnd, count=3):
    """Cut cables hanging from the top of a hole."""
    up = (P(0, 0, 1) - n * n.z).normalized()
    side = n.cross(up)
    for k in range(count):
        top = c + up * (r * 0.8) + side * ((k - (count - 1) / 2) * 0.42 * r) - n * 0.1
        drop = rnd.uniform(0.6, 1.1) * r
        wire(f"{name}{k}", [top, top + n * 0.06 - P(0, 0, drop * 0.45), top + n * 0.1 - P(0, 0, drop)], 0.012, MT["cable"], g)


def debris(g, name, x0, y0, z, rnd, cols=3, rows=3, step=0.45, mats=("hull", "burnt", "burnt")):
    """Small plates of wreckage lying on a floor at height z, on a loose grid from (x0, y0)."""
    for k in range(cols * rows):
        sz = rnd.uniform(0.12, 0.4)
        bx(f"{name}{k}", (sz, sz * rnd.uniform(0.4, 1.0), 0.015), P(x0 + (k % cols) * step + rnd.uniform(-0.05, 0.05), y0 + (k // cols) * step * 0.93, z + 0.012 + 0.11 * sz),
           MT[mats[k % len(mats)]], g, rot=(rnd.uniform(-0.15, 0.15), rnd.uniform(-0.15, 0.15), rnd.uniform(0, 3.1)))


def deadcells(g, name, cells, mat="dead"):
    """Plates over solar cells: cells = [(wing 0 west / 1 east, column 0..5, row -1 low / 1 high)]."""
    t = math.radians(32)
    for k, (w, j, row) in enumerate(cells):
        bx(f"{name}{k}", (0.5, 0.6, 0.064), P((-0.6, 3.5)[w] - 1.65 + 0.55 * (j + 0.5), 3.9, MAT_Z + 1.9) + P(0, math.cos(t), math.sin(t)) * 0.45 * row, MT[mat], g,
           rot=(t, 0, 0)).visible_shadow = False


def coals(g, name, c, r, rnd):
    """Glowing coals deep in a hole: a few dim ember lumps round c."""
    for k in range(5):
        K.rock(f"{name}{k}", r * rnd.uniform(0.3, 0.5), c + P(rnd.uniform(-r, r), rnd.uniform(-r, r), rnd.uniform(-r, r)) * 0.6, g, k + 1, MT["ember"])


def move(name, to, old):
    bpy.data.objects[name].location += P(*to) - P(*old)


def tilt(g, deg, pivot):
    """Pitch the module, the airlock and what rides on them about the Y axis through pivot (+ = the east end down)."""
    m = Matrix.Translation(pivot) @ Matrix.Rotation(math.radians(deg), 4, "Y") @ Matrix.Translation(-pivot)
    for c in g.parent.children:
        if c.get("piece") in ("Module", "Airlock"):
            c.matrix_basis = m
    rider = empty("Riders", (0, 0, 0), next(c for c in g.parent.children if c.get("piece") == "Dressing"))
    rider.matrix_basis = m
    for o in objs(r"(Seam|Patch)\d|Festoon.*|CoaxGland|FeedPost"):
        o.parent = rider


def dmg_attack(g, rnd):
    """A weapon hit high on the front: the wall ripped open, on fire."""
    c, n = hull_pt(1.65, 42)
    breach("Breach", [(c, 0.7)], r"Shell|Seam[01]|Rib2|Patch1", rnd)
    gone(r"Port(Rim)?2")
    petals(g, "Petal", c, n, 0.7, 10, rnd, skip=lambda rad: rad.x < -0.55)   # the airlock stands on that side
    frames(g, "BrokenFrame", c, n, 0.7, 4, rnd)
    cables(g, "CutCable", c, n, 0.7, rnd)
    coals(g, "BreachGlow", c - n * 0.45, 0.3, rnd)
    swap(r"FestoonBulb[45]|DoorLamp", "burnt")
    debris(g, "Debris", 1.45, -4.1, MAT_Z, rnd)
    BURNS.extend([(c, 2.2), (c + P(0, 0.3, 0.9), 1.3), (P(1.9, -3.7, MAT_Z), 1.3)])
    FX.extend([("fire", c - n * 0.25 - P(0, 0, 0.25), 0.45, 1.5), ("fire", P(1.9, -3.7, MAT_Z), 0.22, 0.55), ("light", c + n * 1.2, 80, (1.0, 0.45, 0.12)),
               ("smoke", c + n * 0.1, P(0.25, 0.1, 1), 11.0, 0.35, 2.4, GREY, 7.0)])


def dmg_bombard(g, rnd):
    """Bombardment: a near miss blew the east end off; a crater beside the mat."""
    c = P(3.6, MOD_Y, 2.6)
    breach("Breach", [(c, 1.3)], r"Shell|EndCap1|EndRing1|Seam\d", rnd)
    gone(r"Hatch1|Escape(Ring|Disc|Bolt|Recess|Handle|Pack|Rope|Hook|Rung)1\d*")
    n = P(1, 0, 0.3).normalized()
    frames(g, "BrokenFrame", P(3.1, MOD_Y, 2.5), n, 1.2, 6, rnd)
    cables(g, "CutCable", P(2.9, MOD_Y, 2.6), n, 1.0, rnd, 4)
    coals(g, "BreachGlow", P(2.75, MOD_Y, 2.3), 0.4, rnd)
    K.lathe("Crater", [(0.0, 0.02), (1.0, 0.02), (1.5, 0.4), (1.9, 0.3), (2.6, 0.0)], MT["soil"], g, (8.3, -0.6, 0.0), segs=20)
    zcyl("CraterPit", 1.0, 0.02, 0.03, MT["burnt"], g, xy=(8.3, -0.6), segs=16)
    debris(g, "Debris", 3.9, -1.15, MAT_Z, rnd, step=0.4)
    debris(g, "Thrown", 5.9, 1.4, 0.0, rnd, cols=3, rows=2, step=0.8)
    swap(r"MatLight[13]|PowerLed\d", "burnt")
    BURNS.extend([(c, 2.6), (P(5.4, -0.4, MAT_Z), 2.0)])
    FX.extend([("fire", P(2.9, MOD_Y, 1.9), 0.4, 1.2), ("light", P(4.6, -0.6, 2.6), 80, (1.0, 0.45, 0.12)), ("smoke", P(3.0, MOD_Y, 2.8), P(0.3, 0.1, 1), 12.0, 0.6, 2.8, GREY, 7.0),
               ("smoke", P(8.3, -0.6, 0.1), P(0.3, 0.1, 1), 5.0, 0.6, 1.6, GREY, 2.5)])


def dmg_breach(g, rnd):
    """A breaching charge on the airlock: the hatch blown off its seat, the doorway a burnt hole."""
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.scale(bm, vec=(0.8, 0.9, 1.62), verts=bm.verts)
    cut_with("DoorCutter", bm, r"LockBody|LockBand", P(0, YF + 0.3, Z0 + 0.98))
    door = bpy.data.objects["HatchDoor"]                         # hanging open, sagging on one hinge
    door.rotation_euler = (0.0, 0.2, -1.9)
    door.location.z -= 0.08
    swap(r"DoorPort|DoorLamp|DoorPad|LockLamp", "burnt")
    coals(g, "DoorGlow", P(0, YF + 0.5, Z0 + 0.4), 0.2, rnd)
    debris(g, "Debris", -0.45, -3.1, Z0 + 0.005, rnd, cols=3, rows=2, step=0.4)
    BURNS.extend([(P(0, YF, Z0 + 1.0), 1.5), (P(0, YF - 0.8, Z0), 1.0)])
    FX.extend([("smoke", P(0, YF + 0.1, Z0 + 1.6), P(0, -0.35, 1), 6.0, 0.3, 1.4, GREY, 4.0), ("light", P(0, YF - 0.6, Z0 + 1.2), 30, (1.0, 0.45, 0.12))])


def dmg_shrapnel(g, rnd):
    """Shrapnel: the front peppered with small holes, portholes and solar cells broken."""
    spots = []
    for x, deg, r in ((-2.9, 30, 0.1), (-2.3, -5, 0.08), (-2.6, 52, 0.13), (-1.2, 25, 0.09), (-1.1, 5, 0.07), (1.1, 30, 0.12), (1.2, -12, 0.08), (1.85, 50, 0.1),
                      (2.25, -8, 0.12), (3.05, 25, 0.09)):
        spots.append((hull_pt(x, deg)[0], r))
    spots += [(P(0.85, -1.2, 2.6), 0.09), (P(0.85, -1.6, 1.9), 0.07), (P(3.2, -2.86, 0.9), 0.08), (P(3.9, -2.86, 1.15), 0.06)]   # airlock side wall, air unit
    breach("Holes", spots, r"Shell|Seam\d|LockBody|AirUnit|AirGrille", rnd, sub=2)
    BURNS.extend((c, r * 3.5) for c, r in spots)
    swap(r"Port[13]|FestoonBulb[13]", "burnt")
    deadcells(g, "BrokenCell", [(0, 1, 1), (0, 3, -1), (0, 4, 1), (1, 0, -1), (1, 2, 1), (1, 3, -1)])
    debris(g, "Debris", 1.4, -4.1, MAT_Z, rnd)


def dmg_electrical(g, rnd):
    """Electrical fire: the power box burnt out, the cable melted, every light dead."""
    swap(r"PowerSnake.*|SnakeGland\d|BoxFeed0|Junction1|PanelLead1", "burnt")
    gone(r"PowerLed\d")
    lid = bpy.data.objects["PowerDoor"]                          # blown off, face down on the mat
    lid.location, lid.rotation_euler = P(4.6, 1.6, MAT_Z + 0.03), (math.pi / 2, 0.0, 0.25)
    bx("PowerGuts", (0.7, 0.02, 1.0), P(4.6, 2.245, MAT_Z + 0.7), MT["burnt"], g)
    for k in range(4):
        K.rock(f"PowerEmber{k}", 0.05, P(4.35 + 0.17 * k, 2.2, MAT_Z + 0.3 + 0.2 * (k % 2)), g, k + 1, MT["ember"])
    swap(r"FestoonBulb\d|MatLight\d|LockLamp|DoorLamp|DoorPad|LightMastLens0", "dead")
    swap(r"Port\d|DoorPort", "glass")
    BURNS.extend([(P(4.6, 2.5, MAT_Z + 0.8), 1.9), (P(4.3, -2.2, 0.7), 0.8)] + [(P(x, y, MAT_Z), 0.45) for x, y in ((5.2, 2.0), (5.05, 1.0), (5.2, -0.3), (5.02, -1.4), (4.6, -2.2))])
    FX.extend([("fire", P(4.6, 2.6, MAT_Z + 1.2), 0.25, 0.7), ("light", P(4.6, 1.6, 2.0), 40, (1.0, 0.45, 0.12)), ("smoke", P(4.6, 2.6, MAT_Z + 1.4), P(0.2, 0.1, 1), 8.0, 0.3, 1.8, GREY, 6.0)])


def dmg_airunit(g, rnd):
    """The air unit blew up: its top ripped open, the supply duct torn off, the fan thrown onto the mat."""
    c, n = P(3.5, -2.55, MAT_Z + 1.2), P(0, -0.6, 0.8)
    breach("Breach", [(c, 0.6)], r"AirUnit|AirGrille", rnd)
    gone(r"AirFan0|Duct0.*")
    petals(g, "Petal", c, n, 0.6, 8, rnd, mat="panel")
    coals(g, "UnitGlow", c - P(0, -0.1, 0.5), 0.25, rnd)
    bent_pipe("DuctStub", [P(2.9, MOD_Y - R - 0.3, CZ - 0.2), P(2.9, MOD_Y - math.sqrt(R * R - 0.04) + 0.02, CZ - 0.2)], 0.17, MT["panel"], g)
    K.strut("DuctFallen", P(1.6, -3.9, MAT_Z + 0.175), P(2.8, -3.45, MAT_Z + 0.175), 0.17, MT["panel"], g, 16)
    K.strut("FanFallen", P(1.2, -4.0, MAT_Z + 0.01), P(1.2, -4.0, MAT_Z + 0.11), 0.36, MT["dark"], g, 14)
    debris(g, "Debris", 3.1, -4.25, MAT_Z, rnd)
    BURNS.extend([(c, 1.8), (hull_pt(2.9, -5)[0], 1.2), (P(3.4, -3.6, MAT_Z), 1.2)])
    FX.extend([("fire", c - P(0, 0, 0.5), 0.3, 0.8), ("light", c + P(0, -1.0, 0.6), 50, (1.0, 0.45, 0.12)), ("smoke", c, P(0.2, 0.05, 1), 9.0, 0.35, 2.0, GREY, 6.0)])


def dmg_blowout(g, rnd):
    """Pressure blowout: the east end hatch blown out, the inside thrown onto the mat, air venting."""
    x = LEN / 2 + R * 0.4
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, segments=20, radius1=0.47, radius2=0.47, depth=1.2)
    bmesh.ops.rotate(bm, verts=bm.verts, cent=(0, 0, 0), matrix=Matrix.Rotation(math.pi / 2, 3, "Y"))
    cut_with("HatchCutter", bm, r"Hatch1|EndCap1|Shell", P(x - 0.3, MOD_Y, CZ))
    panel = bpy.data.objects["EscapePanel1"]                       # the hatch panel, thrown clear of the mat
    panel.location, panel.rotation_euler = P(7.7, 1.9, 0.07), (0.0, math.radians(84), 0.4)
    bpy.data.objects["EscapeLadder1"].scale = (1, 1, 1)            # the rope ladder, shaken loose
    debris(g, "Debris", 4.42, 0.05, MAT_Z, rnd, cols=2, rows=3, step=0.25, mats=("hull", "panel", "accent"))
    debris(g, "Thrown", 5.9, -0.7, 0.0, rnd, cols=3, rows=2, step=0.7, mats=("hull", "panel", "accent"))
    swap(r"Port\d|DoorPort", "glass")
    BURNS.append((P(x, MOD_Y, CZ), 1.3, (0.8, 0.88, 1.0)))         # frost round the hole
    FX.append(("smoke", P(x + 0.1, MOD_Y, CZ), P(1, 0, 0.12), 5.0, 0.4, 1.6, WHITE, 1.2))


def dmg_tank(g, rnd):
    """The water tank burst: its side split open, the water frozen over the mat."""
    n = P(-0.6, -0.8, 0)
    c = P(-4.1, 2.9, MAT_Z + 1.25) + n * 0.75
    K.mat("ice", "Ice", (0.5, 0.7, 0.86), 0.0, 0.04, coat=1.0)
    breach("Breach", [(c, 0.45)], r"WaterTank|WaterBand", rnd)
    petals(g, "Petal", c, n, 0.45, 7, rnd)
    for k, (x, y, r) in enumerate(((-4.35, 1.75, 1.1), (-3.6, 0.95, 0.85), (-4.6, 0.6, 0.8))):   # pools run together, all on the mat
        K.lathe(f"IceSheet{k}", [(0.0, 0.035), (r * 0.7, 0.035), (r * 0.93, 0.02), (r, 0.0)], MT["ice"], g, (x, y, MAT_Z), segs=40)
    K.strut("IceSpout", c + n * 0.05 - P(0, 0, 0.3), P(c.x + n.x * 0.35, c.y + n.y * 0.35, MAT_Z + 0.02), 0.11, MT["ice"], g, 10)
    a0 = math.atan2(n.y, n.x)
    for k in range(6):
        a = a0 + (k - 2.5) * 0.16
        z1 = c.z - 0.52
        zcyl(f"Icicle{k}", 0.004, z1 - rnd.uniform(0.2, 0.42), z1, MT["ice"], g, xy=(-4.1 + 0.775 * math.cos(a), 2.9 + 0.775 * math.sin(a)), segs=6, radius2=0.035)
    BURNS.extend([(c, 0.9, (0.35, 0.2, 0.1)), (c - P(0, 0, 0.6), 1.0, (0.75, 0.85, 1.0)), (P(-4.7, 1.9, MAT_Z), 2.4, (0.3, 0.32, 0.36))])
    FX.append(("smoke", c, P(-0.3, -0.4, 1), 3.0, 0.3, 1.0, WHITE, 0.8))


def dmg_legs(g, rnd):
    """Support failure: the east cradle's jacks gave way; the module sags east, its ducts and power feed sheared."""
    tilt(g, 7.0, P(0, MOD_Y, CZ - RS))
    gone(r"Saddle2(Pad)?|Jack(Base|Tube|Collar|Screw|Head|Bolt)2.*|Duct[01].*|PowerFeed0.*|HullJunction0|PowerGland0|FeedClamp0\d|LightFeedS\d+")
    K.obox("SaddleFallen", (0.26, 2.0, 0.3), P(2.78, MOD_Y, MAT_Z + 0.16), P(0.15, 1, 0), MT["trim"], g)
    for k, y in enumerate((-0.95, 2.05)):
        K.obox(f"JackFallen{k}", (0.14, 0.24, 0.14), P(2.72, y, MAT_Z + 0.07), P(1, 0.4 - 0.8 * k, 0), MT["hazard"], g)
    K.strut("DuctFallen", P(1.6, -3.9, MAT_Z + 0.175), P(2.8, -3.45, MAT_Z + 0.175), 0.17, MT["panel"], g, 16)
    BURNS.append((P(2.4, MOD_Y, MAT_Z), 1.2, (0.2, 0.18, 0.16)))
    FX.append(("smoke", P(2.5, MOD_Y, 0.3), P(0.3, -0.2, 1), 4.0, 0.8, 2.0, TAN, 0.9))


def dmg_sandstorm(g, rnd):
    """Sandstorm: drifts half-bury the west side, paint blasted off, the dish and half the lamp string gone."""
    K.mat("sand", "Sand", (0.36, 0.27, 0.18), 0.0, 0.95)
    for k, (x, y, r, h) in enumerate(((-5.6, -1.0, 2.8, 1.0), (-4.3, -3.4, 1.9, 0.8), (-5.2, 2.8, 2.4, 1.1), (-3.5, 0.6, 1.7, 1.5), (-2.3, -2.7, 1.3, 0.75), (0.6, -4.7, 1.7, 0.4),
                                      (3.4, -3.4, 1.2, 0.45), (-0.8, 3.6, 1.6, 0.9))):
        K.heap(f"Drift{k}", r, h, P(x, y, 0.0), MT["sand"], g, seed=k + 1)
    gone(r"Dish|Festoon[23]S\d+|FestoonBulb[23]|FestoonSocket[23]|Coil\d|CoilTailS\d+")
    deadcells(g, "SandCell", [(0, 0, -1), (0, 1, -1), (0, 2, -1), (0, 3, -1), (1, 1, -1), (1, 2, -1)], mat="sand")
    BURNS.append((P(-9.0, -1.0, 1.5), 6.5, (0.62, 0.5, 0.36)))
    FX.append(("smoke", P(-7.0, -2.0, 0.2), P(1, 0.1, 0.22), 15.0, 2.5, 4.0, TAN, 0.35))


def dmg_meteor(g, rnd):
    """A meteorite: a hole punched down through the roof, the plate driven inward, small strikes on the mat."""
    c, n = hull_pt(-0.55, 62)
    breach("Breach", [(c, 0.34)], r"Shell|Seam1", rnd)
    petals(g, "Petal", c, n, 0.34, 8, rnd, inward=True)
    K.rock("Meteor", 0.16, c - n * 0.34, g, 5, MT["burnt"])
    coals(g, "MeteorGlow", c - n * 0.2, 0.1, rnd)
    for k, (x, y) in enumerate(((2.0, -3.8), (-3.0, -4.05), (4.7, 0.4))):
        zcyl(f"Pit{k}", 0.12, MAT_Z, MAT_Z + 0.012, MT["burnt"], g, xy=(x, y), segs=10)
        BURNS.append((P(x, y, MAT_Z), 0.6))
    deadcells(g, "BrokenCell", [(0, 2, 1), (1, 1, -1)])
    swap(r"FestoonBulb[23]", "burnt")
    BURNS.append((c, 1.1))
    FX.extend([("smoke", c, P(0.1, 0, 1), 6.0, 0.2, 1.0, (0.2, 0.2, 0.2), 3.0), ("light", c + n * 0.6, 25, (1.0, 0.45, 0.12))])


def dmg_quake(g, rnd):
    """A quake: the mat and the ground cracked, the mast snapped off and fallen west, a crate thrown down."""
    def crack(name, pts, w, z):
        for i, (a, b) in enumerate(zip(pts, pts[1:])):
            a, b = P(*a, z), P(*b, z)
            K.obox(f"{name}{i}", (w, (b - a).length + w, 0.012), (a + b) / 2, b - a, MT["dark"], g).visible_shadow = False
    crack("CrackA", [(-5.5, -2.1), (-4.2, -1.85), (-3.0, -2.3), (-1.9, -1.9), (-1.95, -1.0), (-1.2, 0.0)], 0.24, MAT_Z + 0.004)
    crack("CrackC", [(1.2, -4.7), (1.6, -3.9), (1.3, -3.2), (2.0, -2.6)], 0.2, MAT_Z + 0.004)
    crack("FissureA", [(-9.5, -2.6), (-7.8, -2.2), (-6.4, -2.35), (-5.5, -2.1)], 0.55, 0.004)
    crack("CrackB", [(5.5, 1.4), (4.2, 1.2), (3.2, 1.7), (2.6, 1.2)], 0.24, MAT_Z + 0.004)
    crack("FissureB", [(9.0, 1.0), (7.0, 1.6), (5.5, 1.4)], 0.55, 0.004)
    bx("Heave", (1.5, 1.6, 0.1), P(2.0, -3.9, MAT_Z + 0.1), MT["mat"], g, rot=(0.1, -0.08, 0.05))   # a slab of mat heaved up along the front crack
    gone(r"MastPole|Guy\d|GuyTurnbuckle\d|MastArm|Dish|Whip|CoaxClamp|CoaxS\d+|CoaxGland")
    gone(r"WaterTank|WaterBand|TankLeg1|WaterPipe.*|LightMast(Pole|Arm|Head0|Lens0|Beacon)|LightFeedS\d+")
    K.strut("TankFallen", P(-4.5, 2.65, MAT_Z + 0.76), P(-6.6, 2.95, 0.78), 0.75, MT["hull"], g, 20)   # off its legs, half off the mat
    K.strut("TankFallenBand", P(-5.35, 2.77, 0.84), P(-5.75, 2.83, 0.82), 0.76, MT["water"], g, 20)
    K.strut("LightMastFallen", P(-5.1, -4.15, 0.34), P(-2.4, -7.9, 0.1), 0.1, MT["hull"], g, 10)
    bx("LightHeadFallen", (0.42, 0.26, 0.2), P(-2.3, -8.05, 0.12), MT["dark"], g, 0.02, rot=(0.2, 0.3, 0.9))
    BURNS.append((P(-5.2, 2.2, MAT_Z), 2.2, (0.3, 0.32, 0.36)))                                        # its water over the mat
    zcyl("MastStub", 0.07, MAT_Z, 0.55, MT["steel"], g, xy=(-4.0, 4.3), segs=8)
    K.strut("MastFallen", P(-4.35, 4.33, 0.26), P(-10.6, 4.95, 0.06), 0.06, MT["steel"], g, 8)
    d = K.lathe("DishFallen", [(0, 0.0), (0.2, 0.02), (0.4, 0.09), (0.55, 0.2), (0.56, 0.2), (0.4, 0.07), (0.2, 0.0), (0, -0.02)], MT["hull"], g, (-9.4, 5.7, 0.04), segs=20)
    d.rotation_euler = (0.2, 0.1, 0)
    move("Beacon", (-10.7, 4.96, 0.1), (-4.0, 4.3, 6.66 + MAT_Z))
    move("Crate2", (-3.3, -4.15, MAT_Z + 0.275), (-3.7, -3.05, MAT_Z + 0.275 + 0.9))
    swap(r"FestoonBulb[0-2]", "dead")
    FX.extend([("smoke", P(-7.0, -2.3, 0.0), P(0.2, 0, 1), 3.5, 1.0, 2.2, TAN, 0.5), ("smoke", P(7.2, 1.4, 0.0), P(0.2, 0, 1), 3.0, 0.8, 1.8, TAN, 0.5)])


def dmg_lightning(g, rnd):
    """A lightning strike on the mast: mast, dish and cable burnt, burn tracks over the roof, every light dead."""
    swap(r"MastPole|MastArm|Dish|Whip|Coax.*|Guy\d|RoofBox|Beacon", "burnt")
    swap(r"FestoonBulb\d|LockLamp|DoorLamp|MatLight\d|PowerLed\d", "dead")
    swap(r"Port\d|DoorPort", "glass")
    BURNS.extend([(P(-4.0, 4.3, 6.0), 1.5), (P(-4.0, 4.3, MAT_Z), 1.3), (hull_pt(-2.6, 140)[0], 1.0)])
    for i in range(9):                                           # the track the current burnt across the roof to the roof box
        BURNS.append((hull_pt(-2.6 + i * 0.62 + rnd.uniform(-0.15, 0.15), 140 - i * 6 + rnd.uniform(-6, 6))[0], 0.3))
    BURNS.extend((hull_pt(2.5 + rnd.uniform(-0.1, 0.1), deg)[0], 0.28) for deg in (70, 50, 30, 12))   # and down the front
    top = P(-4.0, 4.3, 6.6)
    bolt = [top + P(1.5, 2.5, 16) * (1 - t) + P(rnd.uniform(-0.8, 0.8), rnd.uniform(-0.8, 0.8), 0) * (t * (1 - t) * 4) for t in (k / 10 for k in range(11))]
    fork = [bolt[5] + P(-2.2, 0.5, -3.5) * t + P(rnd.uniform(-0.4, 0.4), 0, rnd.uniform(-0.3, 0.3)) * (t * (1 - t) * 4) for t in (k / 5 for k in range(6))]
    FX.extend([("bolt", bolt), ("bolt", fork), ("light", top + P(0.3, -0.5, 0.3), 400, (0.7, 0.8, 1.0)), ("fire", P(2.48, MOD_Y, CZ + R + 0.55), 0.15, 0.4),
               ("smoke", top, P(0.2, 0, 1), 5.0, 0.15, 1.0, GREY, 3.0), ("smoke", P(2.48, MOD_Y, CZ + R + 0.6), P(0.2, 0, 1), 5.0, 0.2, 1.0, GREY, 3.0)])


def dmg_acid(g, rnd):
    """Acid rain: the upper surfaces corroded green-brown and eaten into pits, the radiator and solar cells ruined."""
    K.mat("acid", "Acid", (0.45, 0.6, 0.1), 0.0, 0.08, emission=(0.4, 0.6, 0.05), strength=0.6, coat=1.0)
    K.mat("corroded", "Corroded", (0.2, 0.25, 0.12), 0.3, 0.9)
    spots = [(hull_pt(x, deg)[0], r) for x, deg, r in ((-2.7, 56, 0.19), (-1.55, 68, 0.14), (0.35, 54, 0.2), (1.55, 50, 0.19), (2.55, 66, 0.14), (3.08, 52, 0.1), (-0.9, 20, 0.12))]
    spots += [(P(-0.4, -1.5, Z0 + LOCK_H + 0.08), 0.16), (P(0.5, -1.0, Z0 + LOCK_H + 0.08), 0.12), (P(-1.0, MOD_Y + 0.75, CZ + R + 0.48), 0.22), (P(-1.9, MOD_Y + 0.77, CZ + R + 0.23), 0.15)]
    breach("Pits", spots, r"Shell|Seam\d|LockRoof|LockBody|Radiator", rnd, sub=2)
    gone(r"RadFin[234]|Festoon[1245]S\d+|FestoonBulb[1245]|FestoonSocket[1245]")
    swap(r"RoofBox|Dish|Whip|RoofRail.*|Radiator|RadFin\d|PorchRail.*", "corroded")
    deadcells(g, "EatenCell", [(0, 0, 1), (0, 2, -1), (0, 3, 1), (0, 5, -1), (1, 0, 1), (1, 2, -1), (1, 3, 1)], mat="corroded")
    for k, (x, y, r) in enumerate(((2.2, -3.9, 0.4), (-1.3, -4.1, 0.3), (-3.0, -1.9, 0.35), (4.55, -0.6, 0.3), (1.7, -3.0, 0.3))):
        zcyl(f"Puddle{k}", r, MAT_Z, MAT_Z + 0.008, MT["acid"], g, xy=(x, y), segs=14).visible_shadow = False
    BURNS.extend([(P(0, MOD_Y, 5.2), 6.5, (0.16, 0.22, 0.07)), (P(4.5, 3.9, 4.0), 3.5, (0.2, 0.27, 0.09)), (P(-4.1, 2.9, 4.0), 3.0, (0.2, 0.27, 0.09)),
                  (P(0, -1.3, Z0 + LOCK_H + 0.2), 1.6, (0.3, 0.2, 0.07))])


def dmg_wildlife(g, rnd):
    """Wildlife: claw gouges in the hull, the airlock and the air unit, the cable chewed through, tracks on the mat."""
    def claws(name, c, n, slant, pattern):
        u = n.orthogonal().normalized()
        v = n.cross(u)
        d = u * math.cos(math.radians(slant)) + v * math.sin(math.radians(slant))
        side = n.cross(d)
        for i in range(4):
            cut = K.obox(f"{name}Cut{i}", (0.05, rnd.uniform(0.7, 1.0), 0.16), c + side * ((i - 1.5) * 0.13), d, MT["burnt"], None, up=n)
            cut.hide_render = cut.hide_viewport = True
            for o in objs(pattern):
                m = o.modifiers.new(f"Claw{name}{i}", "BOOLEAN")
                m.object = cut
                m.material_mode = "TRANSFER"
    c, n = hull_pt(-1.45, 30)
    claws("Hull", c, n, 55, r"Shell|Seam0|Patch0|PortRim1")
    claws("Lock", P(-LOCK_W / 2, -1.3, 2.6), P(-1, 0, 0), 60, r"LockBody")
    claws("Unit", P(3.5, -2.85, MAT_Z + 0.75), P(0, -1, 0), 50, r"AirUnit")
    gone(r"PowerSnakeS(2\d|3[0-5])|LightFeedS\d+|AirGrille")
    bx("GrilleThrown", (1.1, 0.6, 0.04), P(2.1, -3.9, MAT_Z + 0.1), MT["dark"], g, rot=(0.1, 0.05, 0.6))
    move("Crate2", (-3.3, -4.15, MAT_Z + 0.275), (-3.7, -3.05, MAT_Z + 0.275 + 0.9))
    for k in range(6):                                           # three-toed tracks leading off the mat
        x, y = -1.3 - 0.45 * k + (0.25 if k % 2 else -0.25), -3.6 - 0.9 * k
        z = MAT_Z + 0.008 if y > -4.6 else 0.004
        zcyl(f"Track{k}", 0.16, z, z + 0.004, MT["dark"], g, xy=(x, y), segs=10).visible_shadow = False
        for j, dx in enumerate((-0.17, 0.0, 0.17)):
            zcyl(f"Track{k}Toe{j}", 0.07, z, z + 0.004, MT["dark"], g, xy=(x + dx - 0.06, y - 0.27 + abs(dx) * 0.4), segs=8).visible_shadow = False


def damage(g):
    globals()[f"dmg_{DAMAGE}"](g, random.Random(7))


def volume(name, bm, loc, build):
    """A mesh with no surface, only a volume shader; build(nt, N, L, mr, op, vol) wires the Principled Volume."""
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.remove(nt.nodes["Principled BSDF"])
    N, L = (lambda t: nt.nodes.new("ShaderNode" + t)), nt.links.new

    def mr(src, lo, hi, t0, t1):
        node = N("MapRange")
        for key, val in (("From Min", lo), ("From Max", hi), ("To Min", t0), ("To Max", t1)):
            node.inputs[key].default_value = val
        L(src, node.inputs["Value"])
        return node.outputs["Result"]

    def op(kind, x, y):
        node = N("Math")
        node.operation = kind
        for i, val in enumerate((x, y)):
            if isinstance(val, (int, float)):
                node.inputs[i].default_value = val
            else:
                L(val, node.inputs[i])
        return node.outputs[0]

    vol = N("VolumePrincipled")
    build(N, L, mr, op, vol)
    L(vol.outputs[0], nt.nodes["Material Output"].inputs["Volume"])
    return K.mesh_object(name, bm, m, None, loc)


def flame(name, loc, r0, h):
    """One fire as a glowing volume: a cone r0 wide at the root and h tall, broken into licking tongues by noise,
    yellow at the root and core, red at the tips and edges."""
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, segments=12, radius1=r0 * 1.3, radius2=r0 * 0.5, depth=h)
    bmesh.ops.translate(bm, verts=bm.verts, vec=(0, 0, h / 2))

    def build(N, L, mr, op, vol):
        tc, sep, flat, ln, mp, noise, col = (N(t) for t in ("TexCoord", "SeparateXYZ", "CombineXYZ", "VectorMath", "Mapping", "TexNoise", "Mix"))
        L(tc.outputs["Object"], sep.inputs[0])
        L(sep.outputs["X"], flat.inputs["X"])
        L(sep.outputs["Y"], flat.inputs["Y"])
        ln.operation = "LENGTH"
        L(flat.outputs[0], ln.inputs[0])
        core = mr(op("DIVIDE", ln.outputs["Value"], mr(sep.outputs["Z"], 0.0, h, r0, r0 * 0.08)), 0.15, 1.0, 1.0, 0.0)   # 1 on the axis, 0 at the cone's edge
        mp.inputs["Scale"].default_value = (1.0, 1.0, 0.4)            # stretch the noise upward into tongues
        L(tc.outputs["Object"], mp.inputs["Vector"])
        noise.inputs["Scale"].default_value = 2.2 / r0
        noise.inputs["Detail"].default_value = 5.0
        L(mp.outputs["Vector"], noise.inputs["Vector"])
        mask = op("MULTIPLY", core, mr(noise.outputs["Fac"], 0.38, 0.62, 0.0, 1.0))
        col.data_type = "RGBA"
        L(op("ADD", mr(sep.outputs["Z"], 0.0, h, 0.0, 0.9), op("MULTIPLY", op("SUBTRACT", 1.0, core), 0.5)), col.inputs["Factor"])
        col.inputs[6].default_value = (1.0, 0.62, 0.18, 1.0)
        col.inputs[7].default_value = (1.0, 0.12, 0.01, 1.0)
        L(op("MULTIPLY", mask, 0.6), vol.inputs["Density"])
        L(op("MULTIPLY", mask, 30.0), vol.inputs["Emission Strength"])
        L(col.outputs[2], vol.inputs["Emission Color"])
    volume(name, bm, loc, build)


def smoke(name, base, axis, length, r0, r1, colour, density):
    """A column of smoke, dust or vapour from base along axis: r0 wide at the root, r1 at the end, billowing, thinning out."""
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, segments=16, radius1=r0, radius2=r1, depth=length)
    bmesh.ops.translate(bm, verts=bm.verts, vec=(0, 0, length / 2))

    def build(N, L, mr, op, vol):
        tc, sep, geo, noise = (N(t) for t in ("TexCoord", "SeparateXYZ", "NewGeometry", "TexNoise"))
        vol.inputs["Color"].default_value = (*colour, 1.0)
        noise.inputs["Scale"].default_value = 0.9
        noise.inputs["Detail"].default_value = 8.0
        L(geo.outputs["Position"], noise.inputs["Vector"])
        L(tc.outputs["Object"], sep.inputs[0])
        L(op("MULTIPLY", mr(noise.outputs["Fac"], 0.42, 0.68, 0.0, density), mr(sep.outputs["Z"], 0.0, length, 1.0, 0.08)), vol.inputs["Density"])
    o = volume(name, bm, base, build)
    o.rotation_euler = P(*axis).to_track_quat("Z", "Y").to_euler()


def flames():
    """Pictures only (the game would use particles): what the damage builder listed in FX."""
    for i, (kind, *a) in enumerate(FX):
        if kind == "fire":
            flame(f"Flame{i}", *a)
        elif kind == "smoke":
            smoke(f"Smoke{i}", *a)
        elif kind == "light":
            lt = bpy.data.objects.new(f"FxLight{i}", bpy.data.lights.new(f"FxLight{i}", "POINT"))
            lt.data.energy, lt.data.color, lt.data.shadow_soft_size = a[1], a[2], 0.3
            lt.location = a[0]
            K.link(lt)
        elif kind == "bolt":
            if "bolt" not in MT:
                K.mat("bolt", "Bolt", (0.8, 0.85, 1.0), 0.0, 0.3, emission=(0.75, 0.82, 1.0), strength=60.0)
            K.pipe(f"Bolt{i}", a[0], 0.1, MT["bolt"], None, 6, joints=True)


def interior(ox):
    """Cutaway of the inside (mockup only, never exported), opened from the top: walls cut at 1.9 m, no roof, so the
    back module of the Twin shows too. Mk 0 holds two crew; Mk I a common room in front and quarters behind (four).
    Returns where to stand reference crew figures: [(role, (x, y, z), yaw degrees)]."""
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
    ri, zf, xe, hc = R - 0.08, CZ - 1.05, LEN / 2 - 0.05, 1.9   # liner radius, floor level, bulkhead x, wall cut height
    p0, pc = -math.asin((CZ - zf) / ri), math.asin((zf + hc - CZ) / ri)   # wall angle at the floor and at the cut
    half = ri * math.cos(p0)                                               # floor half width

    def fx(name, x0, x1, y0, y1, h0, h1, mat, bev=0.015, my=MOD_Y):
        """A box by its extents: x along the module, y from the module's axis my (+ = back wall), h above the floor."""
        return bx(name, (x1 - x0, y1 - y0, h1 - h0), P((x0 + x1) / 2, my + (y0 + y1) / 2, zf + (h0 + h1) / 2), mat, g, bev)

    def Y(s, a, b):
        """Offsets a..b from the axis on the back wall (s = 1) or mirrored onto the front wall (s = -1)."""
        return (a, b) if s > 0 else (-b, -a)

    def shell(p, my, gaps_back, gaps_front, escape=()):
        """Floor, the two walls up to the cut (with gaps for tunnel and airlock openings), end bulkheads, hatch rings."""
        fx(f"{p}IntFloor", -xe, xe, -half, half, -0.06, 0, M["floor"], 0, my)
        for s, gaps in ((1, gaps_back), (-1, gaps_front)):
            xs = [-xe] + [v for gap in gaps for v in gap] + [xe]
            phis = [p0 + (pc - p0) * k / 14 for k in range(15)]
            if s < 0:
                phis = [math.pi - f for f in phis]
            for j in range(0, len(xs), 2):
                bm = bmesh.new()
                cols = [[bm.verts.new((x, my + ri * math.cos(f), CZ + ri * math.sin(f))) for f in phis] for x in (xs[j], xs[j + 1])]
                for k in range(len(phis) - 1):
                    bm.faces.new((cols[0][k], cols[1][k], cols[1][k + 1], cols[0][k + 1]))
                K.mesh_object(f"{p}IntWall{s}_{j}", bm, M["wall"], g, smooth=True)
        arc = [p0 + (pc - p0) * k / 14 for k in range(15)]
        for e in (-1, 1):
            bm = bmesh.new()
            bm.faces.new([bm.verts.new((e * xe, my + ri * math.cos(f), CZ + ri * math.sin(f))) for f in arc + [math.pi - f for f in reversed(arc)]])
            K.mesh_object(f"{p}IntBulkhead{e}", bm, M["wall"], g)
            ring = torus(f"{p}IntEndHatch{e}", 0.5, 0.045, (e * (xe - 0.03), my, CZ), M["door"] if e in escape else M["metal"], g, segs=24)
            ring.rotation_euler = (0, math.pi / 2, 0)
            if e in escape:   # emergency exit: red pull handle under the ring
                bx(f"{p}IntEscapeHandle{e}", (0.06, 0.26, 0.05), P(e * (xe - 0.05), my, CZ - 0.62), M["valve"], g, 0.01)

    def bunks(p, x0, x1, s, my):
        """Two bunks stacked against wall s, pillows at the x0 end, ladder at the x1 end."""
        fx(f"{p}BunkBase", x0, x1, *Y(s, 0.5, 1.25), 0, 0.35, M["cab"], my=my)
        for j in range(3):
            fx(f"{p}BunkDrawer{j}", x0 + 0.15 + j * 0.62, x0 + 0.55 + j * 0.62, *Y(s, 0.48, 0.5), 0.15, 0.19, M["metal"], 0.005, my)
        fx(f"{p}BunkMattress0", x0 + 0.03, x1 - 0.03, *Y(s, 0.52, 1.22), 0.35, 0.5, M["cushion"], my=my)
        fx(f"{p}Pillow0", x0 + 0.1, x0 + 0.45, *Y(s, 0.62, 1.12), 0.5, 0.58, M["linen"], 0.03, my)
        fx(f"{p}BunkShelf1", x0, x1, *Y(s, 0.52, 1.3), 1.25, 1.33, M["cab"], my=my)
        fx(f"{p}BunkMattress1", x0 + 0.03, x1 - 0.03, *Y(s, 0.55, 1.26), 1.33, 1.47, M["cushion"], my=my)
        fx(f"{p}Pillow1", x0 + 0.1, x0 + 0.45, *Y(s, 0.66, 1.14), 1.47, 1.55, M["linen"], 0.03, my)
        fx(f"{p}BunkRail", x0 + 0.25, x1 - 0.35, *Y(s, 0.52, 0.56), 1.47, 1.62, M["metal"], 0.005, my)
        for k, x in enumerate((x0 + 0.02, x1 - 0.02)):
            fx(f"{p}BunkPost{k}", x - 0.02, x + 0.02, *Y(s, 0.5, 0.54), 0, 1.33, M["metal"], 0.005, my)
        for j in range(3):
            fx(f"{p}BunkRung{j}", x1 - 0.02, x1 + 0.02, *Y(s, 0.48, 0.75), 0.55 + j * 0.3, 0.58 + j * 0.3, M["metal"], 0.005, my)

    def washroom(p, x0, x1, s, my, door_east=True):
        fx(f"{p}Washroom", x0, x1, *Y(s, 0.25, 0.95), 0, 2.0, M["wall"], my=my)
        xd = x1 if door_east else x0
        fx(f"{p}WashroomDoor", xd - 0.015, xd + 0.015, *Y(s, 0.35, 0.85), 0.05, 1.9, M["door"], 0.005, my)

    def galley(p, x0, x1, s, my):
        fx(f"{p}GalleyBase", x0, x1, *Y(s, 0.62, 1.35), 0, 0.88, M["cab"], my=my)
        fx(f"{p}Worktop", x0 - 0.02, x1 + 0.02, *Y(s, 0.6, 1.37), 0.88, 0.92, M["top"], 0.005, my)
        fx(f"{p}Sink", x0 + 0.2, x0 + 0.6, *Y(s, 0.8, 1.15), 0.9, 0.93, M["metal"], 0.01, my)
        for j in range(2):
            cylinder(f"{p}Hob{j}", 0.1, 0.01, (x1 - 0.6 + j * 0.3, my + s * 0.98, zf + 0.925), M["top"], g, axis="Z", segments=16)
        fx(f"{p}Cupboards", x0, x1, *Y(s, 0.88, 1.16), 1.45, 1.85, M["cab"], my=my)

    def fridge(p, x0, s, my):
        fx(f"{p}Fridge", x0, x0 + 0.45, *Y(s, 0.65, 1.25), 0, 1.7, M["cab"], my=my)
        fx(f"{p}FridgeHandle", x0 + 0.03, x0 + 0.07, *Y(s, 0.62, 0.65), 0.9, 1.4, M["metal"], 0.005, my)

    def table(p, xc, yc, my, seats):
        """A table across the floor; two stools at its ends, or four (two each long side)."""
        w = 0.8 if seats == 2 else 1.1
        fx(f"{p}TableTop", xc - w / 2, xc + w / 2, yc - 0.32, yc + 0.32, 0.72, 0.76, M["top"], 0.01, my)
        fx(f"{p}TableLeg", xc - 0.03, xc + 0.03, yc - 0.03, yc + 0.03, 0, 0.72, M["metal"], 0.005, my)
        spots = [(xc - w / 2 - 0.3, yc), (xc + w / 2 + 0.3, yc)] if seats == 2 else \
                [(xc + dx, yc + dy) for dx in (-0.3, 0.3) for dy in (-0.52, 0.52)]
        for j, (x, y) in enumerate(spots):
            cylinder(f"{p}StoolSeat{j}", 0.17, 0.06, (x, my + y, zf + 0.47), M["cushion"], g, axis="Z", segments=16)
            cylinder(f"{p}StoolLeg{j}", 0.03, 0.44, (x, my + y, zf + 0.22), M["metal"], g, axis="Z", segments=8)

    def desk(p, x0, x1, s, my):
        fx(f"{p}Desk", x0, x1, *Y(s, 0.7, 1.35), 0.72, 0.76, M["top"], 0.005, my)
        fx(f"{p}DeskCabinet", x1 - 0.5, x1, *Y(s, 0.72, 1.33), 0, 0.72, M["cab"], my=my)
        fx(f"{p}DeskLeg", x0 + 0.02, x0 + 0.06, *Y(s, 0.72, 0.76), 0, 0.72, M["metal"], 0.005, my)
        for j in range(2):
            fx(f"{p}Screen{j}", x0 + 0.2 + j * 0.8, x0 + 0.85 + j * 0.8, *Y(s, 1.3, 1.34), 1.0, 1.42, M["screen"], 0.005, my)
        xc = (x0 + x1) / 2 - 0.1
        cylinder(f"{p}ChairSeat", 0.22, 0.06, (xc, my + s * 0.3, zf + 0.47), M["cushion"], g, axis="Z", segments=16)
        cylinder(f"{p}ChairLeg", 0.03, 0.44, (xc, my + s * 0.3, zf + 0.22), M["metal"], g, axis="Z", segments=8)
        fx(f"{p}ChairBack", xc - 0.18, xc + 0.18, *Y(s, 0.08, 0.12), 0.5, 0.95, M["cushion"], my=my)

    def lockers(p, x0, x1, s, my):
        fx(f"{p}Lockers", x0, x1, *Y(s, 0.4, 0.95), 0, 1.85, M["cab"], my=my)
        n = max(1, round((x1 - x0) / 0.3))
        for j in range(1, n):
            x = x0 + j * (x1 - x0) / n
            fx(f"{p}LockerSeam{j}", x - 0.005, x + 0.005, *Y(s, 0.39, 0.4), 0.05, 1.8, M["top"], 0, my)

    def lab(p, x0, x1, s, my):
        fx(f"{p}LabBench", x0, x1, *Y(s, 0.65, 1.32), 0, 0.9, M["cab"], my=my)
        fx(f"{p}LabTop", x0 - 0.02, x1 + 0.02, *Y(s, 0.62, 1.34), 0.9, 0.94, M["top"], 0.005, my)
        fx(f"{p}LabShelf", x0, x1, *Y(s, 1.0, 1.2), 1.4, 1.44, M["metal"], 0.005, my)
        for j, (dx, w, h) in enumerate(((0.2, 0.35, 0.3), (0.75, 0.25, 0.45), (1.3, 0.4, 0.22))):
            if x0 + dx + w < x1:
                fx(f"{p}LabKit{j}", x0 + dx, x0 + dx + w, *Y(s, 0.85, 1.2), 0.94, 0.94 + h, M["screen"] if j == 1 else M["metal"], 0.01, my)

    def airlock_room():
        """In front of the first module, roof off: outer hatch shut, inner hatch open into the lock, bench, suit hooks."""
        yi = MOD_Y - half
        A = lambda y: y - MOD_Y   # noqa: E731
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
        return [("eva", (ox + 0.5, -1.0, zf), 90), ("eva", (ox + 0.5, -1.6, zf), 90)]

    people = airlock_room()
    lock = [(-0.85, 0.85)]
    if not TWIN:   # one module for two: bunks, washroom, galley, table for two, desk, lockers
        shell("", MOD_Y, [], lock, ESCAPE[0])
        bunks("", -3.15, -1.25, 1, MOD_Y)
        washroom("", -3.15, -2.2, -1, MOD_Y)
        galley("", -1.0, 0.7, 1, MOD_Y)
        fridge("", 0.75, 1, MOD_Y)
        table("", 1.45, -0.37, MOD_Y, 2)
        desk("", 1.3, 3.1, 1, MOD_Y)
        lockers("", 2.25, 3.15, -1, MOD_Y)
        return people + [("science", (ox - 0.2, MOD_Y + 0.15, zf), 0), ("colonist", (ox + 2.6, MOD_Y + 0.35, zf), 0)]
    # Mk I: common room in front (airlock in the front wall, tunnel door in the back wall), quarters for four behind
    door = [(-1.0, 1.0)]
    shell("", MOD_Y, door, lock, ESCAPE[0])
    galley("", -3.15, -1.7, 1, MOD_Y)
    fridge("", -1.62, 1, MOD_Y)
    washroom("", -3.15, -2.2, -1, MOD_Y)
    table("", 1.65, -0.3, MOD_Y, 4)
    desk("", 1.25, 3.1, 1, MOD_Y)
    lockers("", 2.55, 3.15, -1, MOD_Y)
    y0, y1 = MOD_Y + half, MY2 - half          # tunnel floor between the two module floors, low walls
    fx("TunnelFloor", -0.8, 0.8, y0 - MOD_Y, y1 - MOD_Y, -0.06, 0, M["floor"], 0)
    for s in (-1, 1):
        fx(f"TunnelWall{s}", min(s * 0.8, s * 0.85), max(s * 0.8, s * 0.85), y0 - MOD_Y, y1 - MOD_Y, 0, 1.2, M["wall"], 0)
    shell("B", MY2, [], door, ESCAPE[1])
    bunks("B1", -3.15, -1.25, 1, MY2)
    bunks("B2", -3.15, -1.25, -1, MY2)
    washroom("B", 2.2, 3.15, -1, MY2, door_east=False)
    if GARDEN:   # six crew: a third bunk stack where the lab was (its work moves to the grow room)
        bunks("B3", -0.95, 0.95, 1, MY2)
    else:
        lab("B", -0.9, 1.7, 1, MY2)
    lockers("B", 2.0, 3.15, 1, MY2)
    people += [("science", (ox - 2.4, MOD_Y + 0.2, zf), 0), ("colonist", (ox + 1.65, MOD_Y - 0.3, zf), 180),
               ("engineer", (ox + 0.4, MY2 + 0.25, zf), 0), ("science", (ox - 1.9, MY2 - 0.05, zf), 90)]
    if not GARDEN:
        return people
    # grow room: deck floor, low walls, tube floor from the front module's east bulkhead, beds, walkway, recycler
    xc, yc, w, ln = (GX0 + GX1) / 2, (GY0 + GY1) / 2, GX1 - GX0, GY1 - GY0
    K.mat("int_plant", "IntPlant", (0.18, 0.46, 0.12), 0.0, 0.75)
    K.mat("int_soil", "IntSoil", (0.2, 0.14, 0.09), 0.0, 0.9)
    bx("GrowFloor", (w, ln, 0.06), P(xc, yc, zf - 0.03), M["floor"], g)
    bx("GrowTubeFloor", (GX0 - xe, 1.0, 0.06), P((xe + GX0) / 2, MOD_Y, zf - 0.03), M["floor"], g)
    for k, (cx, cy, sx, sy) in enumerate(((xc, GY0 + 0.03, w, 0.06), (xc, GY1 - 0.03, w, 0.06), (GX1 - 0.03, yc, 0.06, ln))):
        bx(f"GrowWall{k}", (sx, sy, 1.2), P(cx, cy, zf + 0.6), M["wall"], g)
    for k, (y0_, y1_) in enumerate(((GY0, MOD_Y - 0.5), (MOD_Y + 0.5, GY1))):   # west wall with the tube doorway
        bx(f"GrowWallW{k}", (0.06, y1_ - y0_, 1.2), P(GX0 + 0.03, (y0_ + y1_) / 2, zf + 0.6), M["wall"], g)
    door_wall(g, GX0, zf, {"frame": M["metal"], "leaf": M["cab"], "metal": M["metal"], "valve": M["valve"], "window": M["screen"]}, M["wall"],
              p="Int", opened=90)
    for b, (bx_, ya, yb, n) in enumerate(BEDS(xc)):
        bx(f"IntGrowBed{b}", (0.7, yb - ya, 0.5), P(bx_, (ya + yb) / 2, zf + 0.25), M["cab"], g, 0.02)
        bx(f"IntGrowSoil{b}", (0.62, yb - ya - 0.08, 0.02), P(bx_, (ya + yb) / 2, zf + 0.5), MT["int_soil"], g)
        for j in range(n):
            for k, dx in enumerate((-0.16, 0.16)):
                rr = 0.11 + 0.04 * ((j * 7 + k * 3 + b) % 4) / 3
                sphere(f"IntPlant{b}{j}{k}", rr, (bx_ + dx, ya + 0.2 + j * (yb - ya - 0.4) / (n - 1), zf + 0.5 + rr * 0.7), MT["int_plant"], g, 6)
    zcyl("IntRecycler", 0.32, zf, zf + 1.3, M["metal"], g, xy=(GX1 - 0.45, GY1 - 0.45), segs=14)
    people += [("colonist", (ox + xc, yc - 0.6, zf), 0), ("engineer", (ox + xc, yc + 1.0, zf), 180)]
    if not STACKED:
        return people
    # Mk III upper floor, drawn beside the plan (in front of the airlock) at floor level: bunks for four, a lab,
    # a medbay corner; the shaft down to the common room is marked on both floors
    myu = MOD_Y - 5.4
    shell("U", myu, [], [], ())
    bunks("U1", -3.15, -1.25, 1, myu)
    bunks("U2", -3.15, -1.25, -1, myu)
    lab("U", -0.9, 1.7, 1, myu)
    fx("UMedCot", 0.2, 2.1, *Y(-1, 0.55, 1.2), 0.35, 0.55, M["linen"], my=myu)
    fx("UMedCotBase", 0.25, 2.05, *Y(-1, 0.6, 1.15), 0, 0.35, M["metal"], my=myu)
    fx("UMedCabinet", -1.0, -0.2, *Y(-1, 0.75, 1.25), 0, 1.4, M["cab"], my=myu)
    fx("UMedCross", -0.75, -0.45, *Y(-1, 0.73, 0.75), 1.0, 1.3, M["valve"], 0.0, myu)
    # the way up: in the lower plan the ladder rises its full height (to the upper floor's level) through a hatch
    # ring; in the upper plan the same ladder's top comes up through a floor hatch
    rise = CZ_U - CZ
    K.ladder("IntUpLadder", P(SHAFT_X, MOD_Y + 0.33, zf), zf + rise, (0, -1), g, cage=False, width=0.4)
    for k, (my_, zr) in enumerate(((MOD_Y, zf + rise), (myu, zf + 0.01))):
        ring = torus(f"IntUpHatch{k}", 0.42, 0.04, (SHAFT_X, my_ + 0.15, zr), M["door"], g, segs=24)
        ring.rotation_euler = (0, 0, 0)
    cylinder("IntUpHole", 0.4, 0.02, (SHAFT_X, myu + 0.15, zf + 0.005), M["top"], g, axis="Z", segments=24)
    K.ladder("IntUpLadderTop", P(SHAFT_X, myu + 0.33, zf - 0.6), zf, (0, -1), g, cage=False, width=0.4)
    people += [("science", (ox - 0.2, myu + 0.3, zf), 0), ("colonist", (ox + 1.1, myu - 0.25, zf), 180)]
    if not HABBLOCK:
        return people
    # Mk IV commons dome: floor, a low drum wall with openings east (tunnel) and north (third wing), mess table and
    # benches, a galley counter on the west wall; tunnel floors to the front module and the wing
    cylinder("IntCommonsFloor", DR, 0.06, (DX, DY, zf - 0.03), M["floor"], g, axis="Z", segments=40)
    bm = bmesh.new()
    for k, (a0, a1) in enumerate(((25, 49), (131, 158), (202, 335)) if COMPLEX else ((25, 49), (131, 335))):
        steps = max(2, (a1 - a0) // 8)
        angs = [math.radians(a0 + (a1 - a0) * i / steps) for i in range(steps + 1)]
        rows_ = [[bm.verts.new((DX + rr * math.cos(t), DY + rr * math.sin(t), zf + h)) for t in angs] for rr, h in ((DR, 0), (DR, 1.2), (DR - 0.06, 1.2), (DR - 0.06, 0))]
        for r0, r1 in zip(rows_, rows_[1:] + rows_[:1]):
            for i in range(len(angs) - 1):
                bm.faces.new((r0[i], r0[i + 1], r1[i + 1], r1[i]))
    K.mesh_object("IntCommonsWall", bm, M["wall"], g)
    bx("IntMessTable", (2.2, 0.8, 0.05), P(DX - 0.2, DY, zf + 0.74), M["top"], g, 0.01)
    for j, dx_ in enumerate((-0.9, 0.5)):
        bx(f"IntMessLeg{j}", (0.06, 0.6, 0.72), P(DX + dx_, DY, zf + 0.36), M["metal"], g)
    for j, dy_ in enumerate((-0.75, 0.75)):
        bx(f"IntMessBench{j}", (2.2, 0.32, 0.45), P(DX - 0.2, DY + dy_, zf + 0.225), M["cushion"], g, 0.02)
    if COMPLEX:   # the west wall opens to the fourth wing: the galley moves to the south wall
        bx("IntCommonsGalley", (2.0, 0.6, 0.9), P(DX, DY - DR + 0.55, zf + 0.45), M["cab"], g, 0.02)
    else:
        bx("IntCommonsGalley", (0.6, 2.0, 0.9), P(DX - DR + 0.55, DY, zf + 0.45), M["cab"], g, 0.02)
    bx("IntCommonsTubeFloor", (-xe - (DX + DR), 1.0, 0.06), P((DX + DR - xe) / 2, MOD_Y, zf - 0.03), M["floor"], g)
    bx("IntWingTubeFloor", (1.0, (WY - xe) - (DY + DR) + 0.1, 0.06), P(WX, ((WY - xe) + (DY + DR)) / 2, zf - 0.03), M["floor"], g)
    people += [("colonist", (ox + DX - 0.6, DY - 0.75, zf), 0), ("engineer", (ox + DX + 0.2, DY + 0.75, zf), 180)]
    # third wing: built along x under a frame turned -90 degrees (its east end in the dome): bunks for six, a
    # workbench, lockers
    g_main = g
    g = empty("IntWingFrame", P(WX, WY, 0), g_main)
    g.rotation_euler.z = -math.pi / 2
    shell("C", 0.0, [], [], ESCAPE[2])
    bunks("C1", -3.15, -1.25, 1, 0.0)
    bunks("C2", -3.15, -1.25, -1, 0.0)
    bunks("C3", -0.95, 0.95, 1, 0.0)
    lab("C", -0.9, 1.7, -1, 0.0)
    lockers("C", 1.2, 3.15, 1, 0.0)
    g = g_main
    wing = lambda lx, ly: (ox + WX + ly, WY - lx, zf)   # noqa: E731  wing frame -> world
    people += [("science", wing(-2.2, 0.2), 90), ("engineer", wing(0.4, -0.3), -90)]
    if not COMPLEX:
        return people
    # Mk V fourth wing, west of the dome: bunks for eight, lockers
    g = empty("IntWingDFrame", P(XD, 0, 0), g_main)
    shell("D", DY, [], [], ESCAPE[3])
    for j, (x0, x1, sd) in enumerate(((-3.15, -1.25, 1), (-3.15, -1.25, -1), (-0.95, 0.95, 1), (-0.95, 0.95, -1))):
        bunks(f"D{j + 1}", x0, x1, sd, DY)
    lockers("D", 1.4, 3.15, 1, DY)
    g = g_main
    bx("IntWingDTubeFloor", ((DX - DR + 0.1) - (XD + xe), 1.0, 0.06), P(((DX - DR + 0.1) + (XD + xe)) / 2, DY, zf - 0.03), M["floor"], g)
    return people + [("colonist", (ox + XD - 2.2, DY + 0.1, zf), 0), ("science", (ox + XD + 0.1, DY - 0.2, zf), 180),
                     ("engineer", (ox + XD + 2.2, DY - 0.4, zf), 90)]


BUILDERS = [mat_, cradles, module, airlock, utilities, solar, mast] + ([greenhouse] if GARDEN else []) + ([commons] if HABBLOCK else []) + ([dressing] if WORN else []) + ([damage] if DAMAGE else [])
PIVOTS = {"Masts", "HatchDoor"} | {f"{p}Escape{w}{s}" for p, ends in zip(("", "B", "C", "D"), ESCAPE) for w in ("Panel", "Ladder") for s in ends}
SEPARATE = {"Beacon"}
EMPTIES = {"SparkPoint", "HabLight", "SignFront", "RoofSpot0", "RoofSpot1"} | {f"AddOnSpot{k}" for k in range(5)}
KEEP = PIVOTS | SEPARATE | EMPTIES | {f"Build{k}" for k in range(len(PIECES))}
SIGNS = {"SignFront": ("HABITAT 01", (0.1, 0.1, 0.12))}
PEOPLE = []   # filled by --interior: where reference crew figures stand (the live Blender session places them)


def main():
    if MARK not in (0, 1, 2, 3, 4, 5):
        sys.exit("only --mark 0 (basic) to 5 (Complex) are built so far")
    materials()
    root = K.assemble("prefab_habitat", PIECES, BUILDERS)
    night = [("NDoor", (1.0, 0.85, 0.6), 90, P(0, -3.4, 2.6)), ("NMast", (1.0, 0.95, 0.85), 200, P(-4.8, -3.5, 4.2))]
    if WORN:   # the festoon string
        night += [(f"NFest{k}", (1.0, 0.8, 0.5), 25, P(x, MOD_Y - 0.6, CZ + R + 0.6)) for k, x in enumerate((-3.0, -0.6, 1.8))]
    shots = {"hero": ((6.0, -27.0, 16.0), (-4.5, 3.0, 2.0), 24) if COMPLEX else ((9.5, -21.0, 12.0), (-1.0, 2.5, 2.0), 28) if HABBLOCK else ((12.5, -15.5, 8.5), (0.0, 0.2, 2.0), 32),
             "close": FOCUS.get(DAMAGE, ((4.5, -9.0, 3.4), (0.3, -0.8, 1.9), 26)),
             "night": ((-8.0, -15.5, 8.0), (0.0, 0.2, 2.0), 32),
             "top": ((0, -0.01, 80), (0, 0, 0), "ortho", 17),
             "back": ((-11.0, 14.0, 8.0), (0.0, 0.5, 2.0), 32),
             "inside": ((IN_X - 2.0, -22.0, 30.0), (IN_X - 4.0, 2.5, 1.0), 22) if COMPLEX else ((IN_X + 1.0, -17.0, 24.0), (IN_X - 1.0, 2.5, 1.0), 24) if HABBLOCK else ((IN_X + 5.0, -13.5, 15.0), (IN_X + 2.0, -0.6, 1.0), 26) if STACKED else ((IN_X + 4.5, -8.0, 13.0), (IN_X + 2.0, 2.0, 1.0), 30) if GARDEN else ((IN_X + 2.5, -7.5, 11.5), (IN_X, 2.2 if TWIN else 0.0, 1.0), 30)}

    def cutaway():   # preview-only: the inside beside the model, with crew figures for scale
        if "inside" in CFG["shots"]:
            PEOPLE[:] = interior(IN_X)
            crew(PEOPLE)
        if DAMAGE:
            flames()
    K.finish(root, KEEP, SEPARATE, "HabitatGrime", MAT_Z, wear=1.0 if WORN else 0.0, burns=BURNS, shots=shots, night_lights=night, signs=SIGNS, rover_at=(-8.5, -8.6 if COMPLEX else -5.5, 160),
             extras=cutaway if CFG["preview"] and ("inside" in CFG["shots"] or DAMAGE) else None)
    if "--interior" in K.argv and not PEOPLE:   # mockup cutaway beside the model; after finish, so never joined, baked or exported
        PEOPLE[:] = interior(IN_X)


def crew(spots):
    """Reference crew figures (game/models/crew/<role>.glb) at the cutaway's spots: one hair style each, no props,
    no far stand-ins."""
    folder = os.path.join(K.REPO, "game", "models", "crew")
    hair = ["HairCrop", "HairBun", "HairShort", "HairSwept", "HairCurly"]
    for i, (role, loc, yaw) in enumerate(spots):
        before = set(bpy.data.objects)
        bpy.ops.import_scene.gltf(filepath=os.path.join(folder, f"{role}.glb"))
        for o in set(bpy.data.objects) - before:
            base = o.name.split(".")[0]
            if base.endswith("_far") or base.startswith(("Beard", "Crate", "Scanner", "Tool", "SampleCase", "Icosphere", "HelmetLamp"))                     or (base.startswith("Hair") and base != hair[i % len(hair)]):
                o.hide_render = o.hide_viewport = True
            if o.parent is None:
                o.location = loc
                o.rotation_euler = (0, 0, math.radians(yaw))


main()
