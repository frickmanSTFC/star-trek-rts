"""Cardassian Prefab Habitat (`prefab_habitat_cardassian`), Dawn of Warp era. MOCKUP stage: marks 0 to 5.

The Cardassian counterpart of build_habitat.py: the same rooms, crew counts and supply numbers (Claude Doc "Habitat
Supplies & Marks"), in the Cardassian kit's look (blender/factions/cardassian.md): occupation quarters, heavy and a
little menacing. Rounded "stadium" pods (straight sides, half-round ends) on stepped two-tier stone platforms; tan walls
battered inward, ringed by brown-grey ribs; a dark-red Owner band under the eaves; narrow amber slit windows; a roof of
three stepped carapace plates with a spine; ribbed, arched corridors; a ribbed vestibule with an oval amber portal under
a forward-swept crescent hood and cheek fins; amber floodlight pylons; Owner banners on forked poles; a ribbed water
tank, a finned power unit, a forked antenna with a fan-vane sensor; an escape hatch in each bunk pod's east end.
Original designs: no canon emblems.

Marks (beds 2 / 4 / 6 / 10 / 16 / 24, as the human habitat), the pods forming a compound round a central corridor:
  0 Basic      the front pod F.
  I Twin       + a back pod B behind it, joined by a ribbed corridor; the tank and power unit move to the front corners.
  II Garden    + a glass-roofed grow pod G east of the corridor's middle (grow beds, a recycler); B gets two more beds.
  III Stacked  + an upper pod U on F (F's roof becomes a flat deck with a ribbed parapet; a ladder up inside); dark
               visor hoods over the slits.
  IV Hab block + an assembly hall H west of the corridor (long tables, a state broadcast screen) and a bunk pod C beyond
               it; carapace armour plates under the slits; a ribbed security barrier with lit gate pylons.
  V Complex    + a bunk pod D behind B; the hall's roof becomes a glazed atrium with trees; a blast-door housing on the
               vestibule; a high battered outer wall with buttresses; a ribbed guard tower with a forked crown.

Frame (building_kit.py): Blender +Z up, front toward -Y (= Godot +Z); 1 unit = 1 world unit.

Run:
  blender -b --factory-startup --python blender/build_habitat_cardassian.py -- --mark 0 --preview <dir> --shots hero,close,game,inside
"""
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import building_kit as K  # noqa: E402
from building_kit import MT, P, bx, zcyl, sphere, empty, bent_pipe, beam  # noqa: E402
import bmesh  # noqa: E402
import bpy  # noqa: E402

MARK = int(K.arg("--mark", "0"))
CFG = K.setup("prefab_habitat_cardassian")
CFG["id"] = f"prefab_habitat_cardassian-mk{MARK}"

CY = 0.8                      # the front pod's centre y
DAIS = 0.5                    # the platforms' top = the ground floor
SEG = 8                       # segments in each half-round end


class Pod:
    """A stadium pod: centre c, rot 0 = along x / 1 = along y; overall length L, width W at the foot and topw at the
    eaves (the walls lean in), straight sides 2a long between half-round ends; walls `wall` high from `floor`; roof
    'shell' (stepped carapace plates), 'glass' or 'flat' (a deck with a parapet); doors = [(side, local x)] on the
    straight sides (-1 the local front (-y))."""

    def __init__(self, name, c, rot=0, L=8.8, W=4.2, topw=3.4, wall=2.4, floor=DAIS, roof="shell", doors=(), hatch=False, margin=(0.8, 0.5)):
        self.name, self.c, self.rot, self.L, self.W, self.topw = name, c, rot, L, W, topw
        self.wall, self.floor, self.roof, self.doors, self.hatch, self.margin = wall, floor, roof, list(doors), hatch, margin
        self.a = L / 2 - W / 2
        self.zw = floor + wall
        self.zr = self.zw + 1.11

    def to_world(self, lx, ly):
        return (self.c[0] + lx, self.c[1] + ly) if self.rot == 0 else (self.c[0] - ly, self.c[1] + lx)

    def hw(self, zrel):
        return (self.W + (self.topw - self.W) * zrel / self.wall) / 2

    def ring(self, hw, z):
        """The stadium at half-width hw, height z: east end -90..90 deg, then west end 90..270 deg (2 * (SEG + 1)
        points; edge SEG -> SEG + 1 is the back side, the closing edge the front side)."""
        pts = []
        for s, t0 in ((1, -math.pi / 2), (-1, math.pi / 2)):
            for k in range(SEG + 1):
                t = t0 + math.pi * k / SEG
                pts.append(P(s * self.a + hw * math.cos(t), hw * math.sin(t), z))
        return pts

    def outline(self, zrel, inset=0.0):
        return self.ring(self.hw(zrel) - inset, self.floor + zrel)

    def tilt(self):
        return math.atan(((self.W - self.topw) / 2) / self.wall)

    def on_wall(self, side, x, zrel, out=0.0):
        t = self.tilt()
        return P(x, side * self.hw(zrel), self.floor + zrel) + P(0, side * math.cos(t), math.sin(t)) * out

    def door_at(self, side, x, half=1.25):
        return any(s == side and abs(x - dx) < half for s, dx in self.doors)


# ---------------------------------------------------------------- layout per mark
F = Pod("F", (0.0, CY), roof="flat" if MARK >= 3 else "shell", doors=[(-1, 0.0)] + ([(1, 0.0)] if MARK >= 1 else []), hatch=True, margin=(1.0, 0.7))
HOUSES = [F]
CORR = []                     # (name, (x0, y0), (x1, y1)): a covered corridor between two wall-foot points (world)
JY = CY + 3.25                # the junction: the middle of the F-B corridor
if MARK >= 1:
    B = Pod("B", (0.0, CY + 6.5), doors=[(-1, 0.0)] + ([(1, 0.0)] if MARK >= 5 else []), hatch=True)
    HOUSES.append(B)
    CORR.append(("FB", (0.0, CY + 2.1), (0.0, CY + 4.4)))
if MARK >= 2:
    G = Pod("G", (8.4, JY), rot=1, L=7.6, roof="glass", doors=[(1, 0.0)])
    HOUSES.append(G)
    CORR.append(("JG", (1.0, JY), (6.3, JY)))
if MARK >= 3:
    U = Pod("U", (0.0, CY), L=4.6, W=3.0, topw=2.4, wall=2.2, floor=F.zw + 0.12)
    HOUSES.append(U)
if MARK >= 4:
    H = Pod("H", (-9.4, JY), rot=1, L=9.0, W=6.0, topw=4.6, wall=2.8, roof="glass" if MARK >= 5 else "shell", doors=[(-1, 0.0), (1, 0.0)])
    C = Pod("C", (-16.8, JY), rot=1, doors=[(-1, 0.0)], hatch=True)
    HOUSES += [H, C]
    CORR += [("JH", (-1.0, JY), (-6.4, JY)), ("HC", (-12.4, JY), (-14.7, JY))]
if MARK >= 5:
    D = Pod("D", (0.0, CY + 13.0), doors=[(-1, 0.0)], hatch=True)
    HOUSES.append(D)
    CORR.append(("BD", (0.0, CY + 8.6), (0.0, CY + 10.9)))
HMAP = {h.name: h for h in HOUSES}
BACK = max((h for h in HOUSES if h.rot == 0 and h.floor == DAIS), key=lambda h: h.c[1])   # the mast stands behind it

XS = [x for h in HOUSES for x in (h.c[0] - (h.L / 2 + 1.6 if h.rot == 0 else h.W / 2 + 1.6), h.c[0] + (h.L / 2 + 1.6 if h.rot == 0 else h.W / 2 + 1.6))]
YS = [y for h in HOUSES for y in (h.c[1] - (h.W / 2 + 1.6 if h.rot == 0 else h.L / 2 + 1.6), h.c[1] + (h.W / 2 + 1.6 if h.rot == 0 else h.L / 2 + 1.6))]
BB = (min(XS + [-8.0]) - 1.0, max(XS + [7.6]) + 1.0, min(YS + [CY - 6.0]) - 0.6, max(YS) + 1.0)   # incl. yard and utilities
IN_X = BB[1] + 6.0 - BB[0]                    # the inside cutaway's offset: its west edge 6 m past the model's east
PIECES = ["Platform", "Pods", "Corridors", "Entry", "Yard", "Utilities", "Mast"] + (["Defence"] if MARK >= 4 else [])

YW = CY - F.W / 2             # F's front wall foot
Y1 = YW - 1.6                 # the vestibule's front face (at its foot)
PH = 2.3                      # the vestibule's height (under F's eaves)


def materials():
    K.materials()
    for key, colour in (("hull", (0.43, 0.28, 0.11)), ("panel", (0.25, 0.14, 0.06)), ("accent", (0.1, 0.008, 0.006)),
                        ("trim", (0.13, 0.11, 0.08)), ("dark", (0.11, 0.07, 0.033)), ("owner", (0.1, 0.008, 0.006))):
        MT[key].node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (*colour, 1.0)
        MT[key]["colour"] = colour
    MT["hull"].node_tree.nodes["Principled BSDF"].inputs["Metallic"].default_value = 0.35
    MT["beacon"].node_tree.nodes["Principled BSDF"].inputs["Emission Color"].default_value = (1.0, 0.45, 0.05, 1.0)
    K.mat("plinth", "CardassianStone", (0.11, 0.1, 0.09), 0.0, 0.85, textured=True)
    K.mat("amber", "AmberGlow", (0.6, 0.2, 0.02), 0.0, 0.4, emission=(1.0, 0.24, 0.015), strength=4.0)
    K.mat("cloth", "BannerCardassian", (0.1, 0.008, 0.006), 0.0, 0.85, cull=False)
    K.mat("emblem", "BannerEmblem", (0.43, 0.28, 0.11), 0.3, 0.5, cull=False)
    K.mat("blanket", "Blanket", (0.3, 0.17, 0.06), 0.0, 0.95)
    K.mat("plant", "Plant", (0.12, 0.26, 0.07), 0.0, 0.75)
    K.mat("soil", "Soil", (0.14, 0.09, 0.06), 0.0, 0.9)
    m = bpy.data.materials.new("CardassianGlass")   # amber-tinted see-through glazing (not grimed)
    m.use_nodes = True
    p = m.node_tree.nodes["Principled BSDF"]
    p.inputs["Base Color"].default_value = (0.8, 0.62, 0.4, 1.0)
    p.inputs["Roughness"].default_value = 0.05
    p.inputs["Alpha"].default_value = 0.25
    m.use_backface_culling = False
    m.surface_render_method = "BLENDED"
    m["colour"] = (0.8, 0.62, 0.4)
    MT["glass"] = m


# ---------------------------------------------------------------- helpers
def loft(name, rings, mat, g, cap_bottom=True, cap_top=True):
    """A solid between point rings (each the same count, bottom first)."""
    bm = bmesh.new()
    vs = [[bm.verts.new(p) for p in ring] for ring in rings]
    n = len(rings[0])
    for a, b in zip(vs, vs[1:]):
        for k in range(n):
            bm.faces.new((a[k], a[(k + 1) % n], b[(k + 1) % n], b[k]))
    if cap_bottom:
        bm.faces.new(list(reversed(vs[0])))
    if cap_top:
        bm.faces.new(vs[-1])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return K.mesh_object(name, bm, mat, g)


def tube(name, rings, mat, g):
    """A closed ring-shaped solid: faces between consecutive rings and from the last back to the first."""
    bm = bmesh.new()
    vs = [[bm.verts.new(p) for p in ring] for ring in rings]
    n = len(rings[0])
    for i in range(len(vs)):
        a, b = vs[i], vs[(i + 1) % len(vs)]
        for k in range(n):
            bm.faces.new((a[k], a[(k + 1) % n], b[(k + 1) % n], b[k]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return K.mesh_object(name, bm, mat, g)


def frame(h, g, prefix=""):
    """An empty at the pod's centre, turned to its axis: everything of the pod is built in its local frame."""
    e = empty(f"{prefix}{h.name}Frame", P(h.c[0], h.c[1], 0), g)
    e.rotation_euler.z = h.rot * math.pi / 2
    return e


def ellipse(rx, rz, y, segs=24):
    """An ellipse in the local XZ plane at depth y."""
    return [P(rx * math.cos(2 * math.pi * k / segs), y, rz * math.sin(2 * math.pi * k / segs)) for k in range(segs)]


def oval_ring(name, rx, rz, w, d, mat, g, y0=0.0):
    """A flat oval frame in the local XZ plane between ellipses (rx, rz) and (rx - w, rz - w), from y0 out to y0 - d."""
    return tube(name, [ellipse(sx, sz, y) for sx, sz, y in ((rx, rz, y0), (rx, rz, y0 - d), (rx - w, rz - w, y0 - d), (rx - w, rz - w, y0))], mat, g)


def crescent(name, half, z, back, front, droop, thick, mat, g, horn=1.1, sweep=0.35, n=12):
    """A forward-swept crescent plate: middle from y back to y front, the horns at x = +-half swept forward to a point
    and drooping by `droop`."""
    ts = [-1 + 2 * i / n for i in range(n + 1)]
    fr = [P(half * t, front - sweep * t * t, z - droop * t * t) for t in ts]
    bk = [P(half * t, back - horn * t * t, z - droop * t * t) for t in reversed(ts[1:-1])]
    ring = fr + bk
    return loft(name, [ring, [p + P(0, 0, thick) for p in ring]], mat, g)


def rib_xs(h):
    n = max(2, int(2 * h.a / 0.9) + 1)
    return [-h.a + 2 * h.a * i / (n - 1) for i in range(n)]


def slit_xs(h):
    r = rib_xs(h)
    return [(a + b) / 2 for a, b in zip(r, r[1:])]


def G_BEDS(h):  # noqa: N802
    """The grow pod's beds as (local y, x from, x to): the front row whole, the back row split round the door."""
    e = h.a + 0.9
    return [(-0.9, -e, e), (0.85, -e, -1.2), (0.85, 1.2, e)]


def into_wall(h, side, x, r, zrel):
    """A ground run's end: from the platform's outer foot up over both tiers to the wall foot, up the wall, into it.
    Local to the pod's frame; r = the pipe's radius."""
    m0, m1 = h.margin
    y0, y1, yo = h.W / 2 + m0 + r + 0.02, h.W / 2 + m1 + r + 0.05, h.W / 2 + r + 0.05
    z0, z1 = 0.25 + r + 0.01, DAIS + r + 0.01
    b = h.on_wall(side, x, zrel)
    return [P(x, side * y0, r + 0.005), P(x, side * y0, z0), P(x, side * y1, z0), P(x, side * y1, z1), P(x, side * yo, z1),
            P(x, side * yo, b.z), P(x, b.y - side * 0.01 + 0.0, b.z)]


# ---------------------------------------------------------------- builders
def platform(g):
    """A stepped two-tier stone platform under every ground-floor pod, a plinth and steps in front of the vestibule,
    the add-on spots."""
    for h in HOUSES:
        if h.floor != DAIS:
            continue
        hf = frame(h, g, "Platform")
        m0, m1 = h.margin
        loft(f"{h.name}Platform0", [h.ring(h.W / 2 + m0, 0.0), h.ring(h.W / 2 + m0 - 0.05, 0.25)], MT["plinth"], hf)
        loft(f"{h.name}Platform1", [h.ring(h.W / 2 + m1, 0.25), h.ring(h.W / 2 + m1 - 0.05, DAIS)], MT["plinth"], hf)
    yd = YW - 0.65
    bx("VestibulePlinth", (2.8, yd - (Y1 - 0.15) + 0.2, DAIS), P(0, (yd + 0.2 + Y1 - 0.15) / 2, DAIS / 2), MT["plinth"], g, 0.01)
    for j in range(3):
        z = DAIS * (j + 1) / 4
        bx(f"Step{j}", (2.8, 0.35, z), P(0, Y1 - 0.15 - 0.35 * (3 - j) + 0.175, z / 2), MT["plinth"], g, 0.01)
    for k, (x, y) in enumerate(((BB[0] + 1, BB[2] + 1), (BB[1] - 1, BB[2] + 1), (BB[0] + 1, BB[3] - 1), (BB[1] - 1, BB[3] - 1), (0.0, BB[3] - 0.5))):
        K.point(f"AddOnSpot{k}", P(x, y, 0), g)


def pods(g):
    for h in HOUSES:
        pod(h, g)


def pod(h, g):
    """Battered walls, a dark skirt band, brown-grey ribs round the pod, a dark-red Owner band under the eaves, amber
    slits between the ribs on the straight sides (Mk III: dark visor hoods over them; Mk IV: carapace armour plates
    under them), the escape hatch in the east end, the roof."""
    hf = frame(h, g)
    n = h.name
    loft(f"{n}Walls", [h.outline(0), h.outline(h.wall)], MT["hull"], hf, cap_top=h.roof != "glass")   # glass pods: open to the roof
    loft(f"{n}Skirt", [h.outline(0, -0.04), h.outline(0.35, -0.04)], MT["dark"], hf, cap_bottom=False, cap_top=False)
    loft(f"{n}OwnerBand", [h.outline(h.wall - 0.22, -0.03), h.outline(h.wall, -0.03)], MT["owner"], hf, cap_bottom=False, cap_top=False)
    t = h.tilt()
    z0, z1 = 0.35, h.wall - 0.22                     # ribs run between the skirt and the Owner band
    k = 0
    for side in (-1, 1):                              # ribs on the straight sides
        for x in rib_xs(h):
            if h.door_at(side, x):
                continue
            beam(f"{n}Rib{k}", h.on_wall(side, x, z0, 0.05), h.on_wall(side, x, z1, 0.05), 0.14, MT["trim"], hf)
            k += 1
    for s in (-1, 1):                                 # and round the ends
        for i in range(1, SEG):
            ang = -math.pi / 2 + math.pi * i / SEG
            if h.hatch and s == 1 and abs(ang) < 0.01:
                continue
            c, sn = math.cos(ang), math.sin(ang)
            foot = P(s * (h.a + (h.hw(z0) + 0.05) * c), (h.hw(z0) + 0.05) * sn, h.floor + z0)
            top = P(s * (h.a + (h.hw(z1) + 0.05) * c), (h.hw(z1) + 0.05) * sn, h.floor + z1)
            beam(f"{n}Rib{k}", foot, top, 0.14, MT["trim"], hf)
            k += 1
    zs = 1.6 / 2.4 * h.wall
    for side in (-1, 1):
        if h.roof == "glass":
            break
        for j, x in enumerate(x for x in slit_xs(h) if not h.door_at(side, x, 1.4)):
            c = h.on_wall(side, x, zs, 0.02)
            bx(f"{n}SlitFrame{side}{j}", (0.62, 0.06, 0.2), c, MT["dark"], hf, rot=(side * t, 0, 0))
            bx(f"{n}Slit{side}{j}", (0.5, 0.05, 0.08), c + P(0, side * 0.02, 0), MT["amber"], hf, rot=(side * t, 0, 0)).visible_shadow = False
            if MARK >= 3:
                v = h.on_wall(side, x, zs + 0.2, 0.11)
                bx(f"{n}Visor{side}{j}", (0.7, 0.04, 0.2), v, MT["dark"], hf, 0.01, rot=(side * (t + math.radians(40)), 0, 0))
            if MARK >= 4:
                c = h.on_wall(side, x, 0.95 * h.wall / 2.4, 0.04)   # under the slit, over the skirt
                bx(f"{n}Armour{side}{j}", (0.66, 0.05, 0.9 * h.wall / 2.4), c, MT["panel"], hf, 0.02, rot=(side * t, 0, 0))
                for q, dz in enumerate((-0.32 * h.wall / 2.4, 0.32 * h.wall / 2.4)):
                    bx(f"{n}Bolt{side}{j}{q}", (0.06, 0.05, 0.06), c + P(0, side * 0.03, dz), MT["trim"], hf, rot=(side * t, 0, 0))
    if h.hatch:                                       # flat on the east end's apex, leaning with the wall
        zh = 1.2 / 2.4 * h.wall
        c = P(h.a + h.hw(zh) + 0.03, 0, h.floor + zh)
        up = P(-math.sin(t), 0, math.cos(t))
        K.obox(f"{n}EscapeHatch", (0.04, 0.9, 1.1), c, P(0, 1, 0), MT["panel"], hf, up=up)
        K.obox(f"{n}EscapeStripe", (0.05, 0.92, 0.1), c + P(0.02, 0, 0) + up * 0.45, P(0, 1, 0), MT["owner"], hf, up=up)
        K.obox(f"{n}EscapeBar", (0.06, 0.5, 0.05), c + P(0.05, 0, 0) - up * 0.2, P(0, 1, 0), MT["trim"], hf, up=up)
    {"flat": flat_roof, "glass": glass_roof}.get(h.roof, roof)(h, hf)


def roof_spots(h, hf, z):
    if (MARK < 3 and h.name == "F") or h.name == "U":
        K.point("RoofSpot0", P(h.c[0] - 1.0, h.c[1], z), hf.parent)
        K.point("RoofSpot1", P(h.c[0] + 1.0, h.c[1], z), hf.parent)
        K.point("SparkPoint", P(h.c[0], h.c[1], z + 0.6), hf.parent)


def roof(h, hf):
    """Three stepped carapace plates (each a lip and a slope, smaller and higher than the one under it) and a spine."""
    n = h.name
    hw, z = h.hw(h.wall) + 0.3, h.zw
    step = min(0.6, (hw - 0.2) / 3)
    for k in range(3):
        rings = [h.ring(hw - step / 2, z), h.ring(hw, z), h.ring(hw, z + 0.12), h.ring(hw - step / 2, z + 0.37)]
        loft(f"{n}Plate{k}", rings, MT["panel"] if k % 2 == 0 else MT["hull"], hf)
        hw, z = hw - step, z + 0.37
    beam(f"{n}Spine", P(-(h.a + 0.3), 0, z + 0.06), P(h.a + 0.3, 0, z + 0.06), 0.16, MT["dark"], hf)
    roof_spots(h, hf, z)


def flat_roof(h, hf):
    """Mk III: F's roof is a flat deck under the upper pod, edged by a ribbed parapet."""
    n = h.name
    hw = h.hw(h.wall) + 0.2
    loft(f"{n}Deck", [h.ring(hw, h.zw), h.ring(hw, h.zw + 0.12)], MT["panel"], hf)
    z0 = h.zw + 0.12
    tube(f"{n}Parapet", [h.ring(hw, z0), h.ring(hw, z0 + 0.6), h.ring(hw - 0.15, z0 + 0.6), h.ring(hw - 0.15, z0)], MT["hull"], hf)
    ring = h.ring(hw + 0.04, z0)
    for k, p in enumerate(ring):
        if k % 2:
            continue
        beam(f"{n}ParapetRib{k}", p + P(0, 0, 0.02), p + P(0, 0, 0.62), 0.1, MT["trim"], hf)


def glass_roof(h, hf):
    """A glazed carapace from the eaves to a spine, with brown-grey frame ribs; the grow pod's beds (or, Mk V, the
    hall's atrium trees) show under it."""
    n = h.name
    hw0 = h.hw(h.wall) + 0.3
    prof = [(hw0, 0.0), (hw0 - 0.25, 0.45), (hw0 - 0.8, 0.85), (hw0 - 1.5, 1.1)]
    o = loft(f"{n}Roof", [h.ring(r, h.zw + dz) for r, dz in prof], MT["glass"], hf, cap_bottom=False)
    o.visible_shadow = False
    loft(f"{n}Eave", [h.ring(hw0 + 0.03, h.zw - 0.05), h.ring(hw0 + 0.03, h.zw + 0.08)], MT["trim"], hf, cap_bottom=False, cap_top=False)
    rings = [h.ring(r, h.zw + dz) for r, dz in prof]
    idx = [2, 4, 6, SEG + 3, SEG + 5, SEG + 7]       # meridians round the ends
    k = 0
    for side in (-1, 1):                              # frame hoops across the straight part
        for x in rib_xs(h):
            pts = [P(x, side * r, h.zw + dz) for r, dz in prof]
            for a, b in zip(pts, pts[1:]):
                beam(f"{n}GlassRib{k}", a, b, 0.07, MT["trim"], hf)
                k += 1
    for i in idx:
        for a, b in zip(rings, rings[1:]):
            beam(f"{n}GlassRib{k}", a[i], b[i], 0.07, MT["trim"], hf)
            k += 1
    beam(f"{n}Spine", P(-(h.a + 0.3), 0, h.zw + 1.14), P(h.a + 0.3, 0, h.zw + 1.14), 0.12, MT["dark"], hf)
    if n == "G":
        for j, (y, x0, x1) in enumerate(G_BEDS(h)):
            bx(f"GBed{j}", (x1 - x0, 0.7, 0.45), P((x0 + x1) / 2, y, h.floor + 0.225), MT["dark"], hf, 0.02)
            bx(f"GSoil{j}", (x1 - x0 - 0.1, 0.62, 0.02), P((x0 + x1) / 2, y, h.floor + 0.46), MT["soil"], hf)
            m = max(2, int((x1 - x0) / 0.55))
            for i in range(m):
                sphere(f"GPlant{j}{i}", 0.16, (x0 + 0.3 + i * (x1 - x0 - 0.6) / (m - 1), y, h.floor + 0.58), MT["plant"], hf, 6)
        zcyl("GRecycler", 0.3, h.floor, h.floor + 1.3, MT["trim"], hf, xy=(h.a + 1.25, 0), segs=10)
    if n == "H":   # the atrium: trees in planters, clear of the door-to-door path
        for k, (x, y) in enumerate(((-2.6, 0.0), (2.6, 0.0), (-1.4, -1.0))):
            zcyl(f"HPlanter{k}", 0.45, h.floor, h.floor + 0.4, MT["panel"], hf, xy=(x, y), segs=12)
            zcyl(f"HTrunk{k}", 0.07, h.floor + 0.4, h.floor + 1.8, MT["soil"], hf, xy=(x, y), segs=8)
            sphere(f"HTree{k}", 0.65, (x, y, h.floor + 2.2), MT["plant"], hf, 12)


def corridors(g):
    """Ribbed, arched corridors between the pods (2.0 wide at the floor, 2.35 high) on a stone plinth; hoop ribs every
    metre; both ends run 0.9 m into the walls they meet."""
    sec = [(-1.0, 0.0), (1.0, 0.0), (0.88, 1.5), (0.6, 2.1), (0.0, 2.35), (-0.6, 2.1), (-0.88, 1.5)]
    for name, (x0, y0), (x1, y1) in CORR:
        pa, pb = P(x0, y0, 0), P(x1, y1, 0)
        u = (pb - pa).normalized()
        s = P(-u.y, u.x, 0)
        a, b = pa - u * 0.9, pb + u * 0.9
        z = DAIS - 0.02

        def section(q, scale=1.0, zs=1.0):
            return [q + s * (o * scale) + P(0, 0, z + h * zs) for o, h in sec]
        loft(f"Corridor{name}", [section(a), section(b)], MT["hull"], g)
        L = (pb - pa).length
        n = max(1, int((L - 0.8) / 1.0) + 1)
        for i in range(n):
            q = pa + u * (0.4 + (L - 0.8) * (i / (n - 1) if n > 1 else 0.5))
            loft(f"CorridorRib{name}{i}", [section(q - u * 0.08, 1.06, 1.03), section(q + u * 0.08, 1.06, 1.03)], MT["trim"], g)
        K.obox(f"CorridorPlinth{name}", (2.2, L + 1.2, z), (pa + pb) / 2 + P(0, 0, z / 2), u, MT["plinth"], g)


def entry(g):
    """F's vestibule: a ribbed block narrowing upward, an oval portal (dark frame, amber glow ring, the ochre door
    with a split and bands) on its sloped face, a forward-swept crescent hood over it, cheek fins at its corners;
    Mk V: a blast-door housing behind the hood and channels down the face."""
    yb = YW + 0.4
    loft("Vestibule", [[P(-1.1, yb, DAIS), P(1.1, yb, DAIS), P(1.1, Y1, DAIS), P(-1.1, Y1, DAIS)],
                       [P(-0.85, yb, DAIS + PH), P(0.85, yb, DAIS + PH), P(0.85, Y1 + 0.25, DAIS + PH), P(-0.85, Y1 + 0.25, DAIS + PH)]],
         MT["hull"], g)
    for s in (-1, 1):                                 # two ribs down each side
        for j, y in enumerate((Y1 + 0.55, YW - 0.35)):
            beam(f"VestibuleRib{s}{j}", P(s * 1.14, y, DAIS + 0.05), P(s * 0.89, y, DAIS + PH - 0.05), 0.12, MT["trim"], g)
    t = math.atan(0.25 / PH)
    zc = DAIS + 1.02
    pf = empty("Portal", P(0, Y1 + 0.25 * 1.02 / PH, zc), g)
    pf.rotation_euler.x = -t
    oval_ring("PortalFrame", 0.75, 1.0, 0.15, 0.1, MT["dark"], pf, y0=0.02)
    oval_ring("PortalGlow", 0.595, 0.845, 0.05, 0.06, MT["amber"], pf, y0=0.0).visible_shadow = False
    loft("Door", [ellipse(0.54, 0.79, 0.0), ellipse(0.54, 0.79, -0.05)], MT["panel"], pf)
    bx("DoorSplit", (0.03, 0.02, 1.55), P(0, -0.06, 0), MT["dark"], pf)
    for j, dz in enumerate((-0.4, 0.4)):
        bx(f"DoorBand{j}", (0.9, 0.02, 0.06), P(0, -0.06, dz), MT["trim"], pf)
    crescent("Hood", 1.6, DAIS + PH, Y1 + 0.3, Y1 - 0.45, 0.35, 0.1, MT["panel"], g)
    for s in (-1, 1):                                 # cheek fins on the vestibule's front corners, swept forward
        def corner(zr):
            return P(s * (1.1 - 0.25 * zr / PH), Y1 + 0.25 * zr / PH, DAIS + zr)
        a, b = corner(0.3), corner(2.1)
        tip = P(s * 1.35, Y1 - 0.6, DAIS + 1.1)
        bm = bmesh.new()
        pts = [a, tip, b, a + P(s * 0.08, 0, 0), tip + P(s * 0.08, 0, 0), b + P(s * 0.08, 0, 0)]
        v = [bm.verts.new(p) for p in pts]
        bm.faces.new((v[0], v[1], v[2]))
        bm.faces.new((v[3], v[5], v[4]))
        for i in range(3):
            j = (i + 1) % 3
            bm.faces.new((v[i], v[i + 3], v[j + 3], v[j]))
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        K.mesh_object(f"CheekFin{s}", bm, MT["panel"], g)
    K.marker("SignFront", P(0, Y1 + 0.25 * (2.66 - DAIS) / PH - 0.03, 2.66), (math.radians(90) - t, 0, 0), 1.2, 0.13, g)
    K.point("HabLight", P(0, Y1 - 1.4, DAIS + 2.0), g)
    if MARK >= 5:
        bx("BlastHousing", (1.6, 0.6, 0.4), P(0, Y1 + 0.62, DAIS + PH + 0.2), MT["dark"], g, 0.03)
        K.stripes("BlastStripes", P(-0.75, Y1 + 0.31), P(0.75, Y1 + 0.31), 0.14, DAIS + PH + 0.401, g)
        for s in (-1, 1):
            beam(f"BlastChannel{s}", P(s * 0.8, Y1 - 0.02, DAIS + 0.05), P(s * 0.8, Y1 + 0.25 * 2.2 / PH - 0.02, DAIS + 2.25), 0.08, MT["trim"], g)


def yard(g):
    """In front: two amber floodlight pylons flanking the steps, two Owner banners on forked poles, supply crates."""
    yf = Y1 - 0.15 - 1.05 - 0.7
    for k, s in enumerate((-1, 1)):
        x = s * 2.2

        def sq(r, z):
            return [P(x + r * math.cos(math.radians(45 + 90 * i)), yf + r * math.sin(math.radians(45 + 90 * i)), z) for i in range(4)]
        loft(f"Pylon{k}", [sq(0.32, 0.0), sq(0.12, 2.5)], MT["hull"], g)
        for j, z in enumerate((0.6, 1.3)):          # bands flush with the taper, 2 cm proud
            loft(f"PylonBand{k}{j}", [sq(0.34 - 0.08 * z, z), sq(0.34 - 0.08 * (z + 0.12), z + 0.12)], MT["trim"], g)
        head = empty(f"PylonHead{k}", P(x, yf, 2.55), g)
        head.rotation_euler = (math.radians(-35), 0, math.radians(-s * 25))
        bx(f"PylonLampBox{k}", (0.5, 0.3, 0.3), P(0, 0, 0), MT["dark"], head, 0.02)
        bx(f"PylonLamp{k}", (0.4, 0.04, 0.2), P(0, 0.16, 0), MT["amber"], head).visible_shadow = False
    for k, s in enumerate((-1, 1)):
        x, y = s * 4.4, CY - 3.4
        zcyl(f"BannerPole{k}", 0.05, 0.0, 4.4, MT["dark"], g, xy=(x, y), segs=8)
        for j in (-1, 1):                             # the forked top, amber tips
            K.strut(f"BannerFork{k}{j}", P(x, y, 4.4), P(x + j * 0.28, y, 4.95), 0.035, MT["dark"], g, 6)
            sphere(f"BannerTip{k}{j}", 0.06, (x + j * 0.28, y, 4.97), MT["amber"], g, 8)
        beam(f"BannerArm{k}", P(x, y, 4.1), P(x - s * 0.95, y, 4.1), 0.05, MT["dark"], g)
        xb = x - s * 0.5
        bx(f"Banner{k}", (0.8, 0.02, 2.6), P(xb, y, 2.75), MT["cloth"], g)
        loft(f"BannerEmblem{k}", [[q + P(xb, y - 0.012, 3.3) for q in ellipse(0.22, 0.38, 0.0)],
                                  [q + P(xb, y - 0.022, 3.3) for q in ellipse(0.22, 0.38, 0.0)]], MT["emblem"], g)
        bx(f"BannerBar{k}", (0.06, 0.005, 1.0), P(xb, y - 0.025, 2.3), MT["emblem"], g)
    for k, (x, y, z, w) in enumerate(((5.7, CY - 2.0, 0.0, 1.0), (6.9, CY - 1.8, 0.0, 1.0), (6.3, CY - 1.9, 0.84, 0.9))):
        bx(f"Crate{k}", (w, 0.8, 0.8), P(x, y, z + 0.4), MT["panel"], g, 0.03)
        for j, dx in enumerate((-0.3, 0.3)):
            bx(f"CrateRib{k}{j}", (0.08, 0.84, 0.84), P(x + dx * w, y, z + 0.4), MT["trim"], g)


def utilities(g):
    """A ribbed water tank with a domed cap and its pipe into F; a finned power unit with a stack and its cable into
    F. Mk 0: behind F; from Mk I (B stands there) out at F's front corners, both running low over the platform."""
    if MARK == 0:
        tx, ty, gx, gy, gs = -3.0, CY + 4.4, 2.6, CY + 4.3, 1
    else:
        tx, ty, gx, gy, gs = -6.5, CY - 3.9, 6.3, CY - 3.9, -1
    zcyl("Tank", 0.7, 0.0, 2.0, MT["hull"], g, xy=(tx, ty), segs=20)
    for j, z in enumerate((0.3, 1.0, 1.7)):
        zcyl(f"TankRib{j}", 0.74, z, z + 0.12, MT["trim"], g, xy=(tx, ty), segs=20)
    K.lathe("TankCap", [(0.7, 2.0), (0.62, 2.3), (0.4, 2.52), (0.0, 2.58)], MT["panel"], g, (tx, ty, 0), segs=20)
    bx("PowerUnit", (1.8, 1.1, 1.2), P(gx, gy, 0.6), MT["panel"], g, 0.04)
    for j in range(5):
        bx(f"PowerFin{j}", (0.06, 0.95, 0.25), P(gx - 0.75 + j * 0.3, gy, 1.32), MT["trim"], g)
    bx("PowerVent", (1.1, 0.04, 0.3), P(gx, gy - gs * 0.56, 0.7), MT["amber"], g).visible_shadow = False
    zcyl("PowerStack", 0.1, 1.2, 2.2, MT["dark"], g, xy=(gx + 0.7, gy + gs * 0.3), segs=8)   # beside the fins
    if MARK == 0:
        a = F.on_wall(1, -1.8, 0.75)                   # between the tank's middle and top ribs
        bent_pipe("TankPipe", [P(tx + 0.68, ty, a.z), P(-1.8, ty, a.z), P(-1.8, CY + a.y + 0.02, a.z)], 0.06, MT["trim"], g, segs=10)
        cx = 1.8
        b = F.on_wall(1, cx, 0.5)
        y_t1, y_t2, yo = CY + F.W / 2 + 1.0 + 0.05, CY + F.W / 2 + 0.7 + 0.06, CY + F.W / 2 + 0.08
        bent_pipe("PowerCable", [P(cx, gy - 0.56, 0.03), P(cx, y_t1, 0.03), P(cx, y_t1, 0.29), P(cx, y_t2, 0.29), P(cx, y_t2, DAIS + 0.04),
                                 P(cx, yo, DAIS + 0.04), P(cx, yo, b.z), P(cx, CY + b.y - 0.01, b.z)],
                  0.035, MT["cable"], g, bend=4, segs=6, flange=False, welds=False)
        return
    run = [P(p.x, p.y + CY, p.z) for p in into_wall(F, -1, -1.9, 0.06, 0.42)]
    bent_pipe("TankPipe", [P(tx + 0.68, ty, 0.065), P(-1.9, ty, 0.065)] + run, 0.06, MT["trim"], g, segs=10)
    run = [P(p.x, p.y + CY, p.z) for p in into_wall(F, -1, 1.9, 0.035, 0.42)]
    bent_pipe("PowerCable", [P(gx - 0.92, gy, 0.04), P(1.9, gy, 0.04)] + run, 0.035, MT["cable"], g, bend=4, segs=6, flange=False, welds=False)


def mast(g):
    """A forked antenna on the platform behind the northernmost pod, a fan-vane sensor (the pivot the game may turn)
    and the beacon."""
    mx, my = -1.0, BACK.c[1] + BACK.W / 2 + (0.45 if BACK is F else 0.35)
    piv = empty("Masts", P(mx, my, DAIS), g)
    zcyl("MastPole", 0.08, 0, 4.8, MT["dark"], piv, segs=8, radius2=0.05)
    for j, z in enumerate((1.6, 3.0)):
        zcyl(f"MastCollar{j}", 0.12, z, z + 0.15, MT["trim"], piv, segs=8)
    for s in (-1, 1):
        K.strut(f"MastFork{s}", P(0, 0, 4.8), P(s * 0.35, 0, 5.5), 0.04, MT["dark"], piv, 6)
        sphere(f"MastTip{s}", 0.07, (s * 0.35, 0, 5.53), MT["amber"], piv, 8)
    bx("DishHub", (0.12, 0.18, 0.12), P(0, -0.08, 3.7), MT["trim"], piv)
    vane = empty("Dish", P(0, -0.12, 3.7), piv)
    vane.rotation_euler.x = math.radians(90)
    crescent("DishVane", 0.6, 0.0, 0.18, -0.2, 0.0, 0.05, MT["panel"], vane, horn=0.35, sweep=0.25)
    sphere("Beacon", 0.08, P(mx, my, DAIS + 4.88), MT["beacon"], g, 10)


def defence(g):
    """Mk IV: a ribbed security barrier round the compound with lit gate pylons in front; Mk V: a high battered outer
    wall with buttresses and a ribbed guard tower with a crescent-hooded cabin and a forked crown."""
    x0, x1, y0, y1 = BB
    gate = 2.8

    def wall_run(name, a_, b_, sec, mat):
        u = (b_ - a_).normalized()
        s = P(-u.y, u.x, 0)
        return loft(name, [[q + s * o + P(0, 0, z) for o, z in sec] for q in (a_, b_)], mat, g)

    low = [(-0.35, 0.0), (0.35, 0.0), (0.2, 1.4), (-0.2, 1.4)]
    pts = [(-gate, y0), (x0, y0), (x0, y1), (x1, y1), (x1, y0), (gate, y0)]
    k = 0
    for i, ((ax_, ay_), (bx_, by_)) in enumerate(zip(pts, pts[1:])):
        a_, b_ = P(ax_, ay_, 0), P(bx_, by_, 0)
        u = (b_ - a_).normalized()
        wall_run(f"Barrier{i}", a_ - u * (0.35 if i else 0.0), b_ + u * (0.35 if i < 4 else 0.0), low, MT["hull"])
        n = max(1, round((b_ - a_).length / 2.4))
        for j in range(1, n):
            q = a_.lerp(b_, j / n)
            K.obox(f"BarrierRib{k}", (0.8, 0.14, 1.44), q + P(0, 0, 0.72), u, MT["trim"], g)
            k += 1
    for s in (-1, 1):
        x = s * gate
        loft(f"GatePylon{s}", [[P(x + r * math.cos(math.radians(45 + 90 * i)), y0 + r * math.sin(math.radians(45 + 90 * i)), z) for i in range(4)]
                               for r, z in ((0.55, 0.0), (0.3, 3.2))], MT["hull"], g)
        bx(f"GateLampBox{s}", (0.5, 0.5, 0.25), P(x, y0, 3.3), MT["dark"], g, 0.02)
        bx(f"GateLamp{s}", (0.4, 0.4, 0.06), P(x, y0, 3.45), MT["amber"], g).visible_shadow = False
    if MARK < 5:
        return
    e = 1.6
    high = [(-0.5, 0.0), (0.5, 0.0), (0.3, 2.6), (-0.3, 2.6)]
    runs = [((-gate - 0.6, y0 - e), (x0 - e, y0 - e)), ((x0 - e, y0 - e), (x0 - e, y1 + e)), ((x0 - e, y1 + e), (x1 + e, y1 + e)),
            ((x1 + e, y1 + e), (x1 + e, y0 - e)), ((x1 + e, y0 - e), (gate + 0.6, y0 - e))]
    k = 0
    for i, ((ax_, ay_), (bx_, by_)) in enumerate(runs):
        a_, b_ = P(ax_, ay_, 0), P(bx_, by_, 0)
        u = (b_ - a_).normalized()
        wall_run(f"OuterWall{i}", a_ - u * (0.5 if i else 0.0), b_ + u * (0.5 if i < 4 else 0.0), high, MT["plinth"])
        wall_run(f"OuterCap{i}", a_ - u * (0.5 if i else 0.0), b_ + u * (0.5 if i < 4 else 0.0), [(-0.34, 2.45), (0.34, 2.45), (0.34, 2.7), (-0.34, 2.7)], MT["dark"])
        n = max(1, round((b_ - a_).length / 3.0))
        out = P(-u.y, u.x, 0)                         # the runs go clockwise (inside on the right), so this points outward
        for j in range(1, n):
            q = a_.lerp(b_, j / n)
            bm = bmesh.new()
            ps = [q + out * 0.45 + u * -0.2, q + out * 1.2 + u * -0.2, q + out * 0.3 + u * -0.2 + P(0, 0, 2.3),
                  q + out * 0.45 + u * 0.2, q + out * 1.2 + u * 0.2, q + out * 0.3 + u * 0.2 + P(0, 0, 2.3)]
            v = [bm.verts.new(p) for p in ps]
            bm.faces.new((v[0], v[1], v[2]))
            bm.faces.new((v[3], v[5], v[4]))
            for a in range(3):
                b = (a + 1) % 3
                bm.faces.new((v[a], v[a + 3], v[b + 3], v[b]))
            bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
            K.mesh_object(f"Buttress{k}", bm, MT["plinth"], g)
            k += 1
    for s in (-1, 1):
        bx(f"OuterGatePier{s}", (1.2, 1.2, 3.0), P(s * (gate + 0.6), y0 - e, 1.5), MT["plinth"], g, 0.03)
        bx(f"OuterGateLamp{s}", (0.6, 0.06, 0.25), P(s * (gate + 0.6), y0 - e - 0.62, 2.5), MT["amber"], g).visible_shadow = False
    tx, ty, zd = x1 - 2.0, y0 + 2.0, 7.0

    def sq(r, z):
        return [P(tx + r * math.cos(math.radians(45 + 90 * i)), ty + r * math.sin(math.radians(45 + 90 * i)), z) for i in range(4)]
    loft("TowerShaft", [sq(1.3, 0.0), sq(0.8, zd)], MT["hull"], g)
    for i in range(4):
        a, b = sq(1.33, 0.2)[i], sq(0.83, zd - 0.1)[i]
        beam(f"TowerRib{i}", a, b, 0.16, MT["trim"], g)
    loft("TowerCabin", [sq(1.0, zd), sq(1.35, zd + 1.3)], MT["panel"], g)
    loft("TowerSlitBand", [sq(1.2, zd + 0.65), sq(1.29, zd + 0.85)], MT["amber"], g).visible_shadow = False
    loft("TowerRoof0", [sq(1.55, zd + 1.3), sq(1.55, zd + 1.42), sq(1.2, zd + 1.62)], MT["dark"], g)
    loft("TowerRoof1", [sq(1.0, zd + 1.62), sq(1.0, zd + 1.72), sq(0.6, zd + 1.95)], MT["panel"], g)
    zcyl("TowerCrown", 0.07, zd + 1.95, zd + 2.6, MT["dark"], g, xy=(tx, ty), segs=8)
    for s in (-1, 1):
        K.strut(f"TowerFork{s}", P(tx, ty, zd + 2.6), P(tx + s * 0.4, ty, zd + 3.3), 0.05, MT["dark"], g, 6)
        sphere(f"TowerTip{s}", 0.08, (tx + s * 0.4, ty, zd + 3.34), MT["amber"], g, 8)
    sphere("TowerBeacon", 0.12, (tx, ty, zd + 2.68), MT["beacon"], g, 8)


# ---------------------------------------------------------------- inside cutaway (mockup only)
def interior(ox):
    """Every pod cut at 1.9 m, drawn beside the model (Mk III's upper pod beside that), with the corridors' floors.
    F: bunks, a table, a galley, an amber wall screen, a washroom; B, C, D: bunks (two-tier in C and D); G: grow beds;
    H: two long tables with benches and a state broadcast screen. Returns where crew figures stand."""
    K.mat("int_wall", "IntWallCardassian", (0.3, 0.22, 0.13), 0.3, 0.6, cull=False)
    K.mat("int_floor", "IntFloorCardassian", (0.12, 0.09, 0.06), 0.2, 0.8)
    root = empty("prefab_habitat_cardassian_interior", P(ox, 0, 0))
    hc = 1.9
    people = []

    def room(h, g, inset=0.15):
        zf = h.floor
        ring = h.outline(0, inset)
        m = len(ring)
        loft(f"Int{h.name}Floor", [[P(p.x, p.y, zf - 0.05) for p in ring], [P(p.x, p.y, zf) for p in ring]], MT["int_floor"], g)
        for k in range(m):
            a, b = ring[k], ring[(k + 1) % m]
            d = b - a
            u = d.normalized()
            side = 1 if k == SEG else (-1 if k == m - 1 else 0)
            cuts = [(0.0, d.length)]
            for dx in [dx for s, dx in h.doors if s == side]:   # the door's local x, measured along this wall from a
                t0 = abs(dx - a.x)
                cuts = [(s0, s1) for s0, s1 in [(c0, min(c1, t0 - 0.6)) for c0, c1 in cuts] + [(max(c0, t0 + 0.6), c1) for c0, c1 in cuts] if s1 - s0 > 0.05]
            for j, (s0, s1) in enumerate(cuts):
                c = a + u * ((s0 + s1) / 2)
                K.obox(f"Int{h.name}Wall{k}_{j}", (0.1, s1 - s0 + 0.04, hc), P(c.x, c.y, zf + hc / 2), u, MT["int_wall"], g, up=P(0, 0, 1))

    def bunk(name, g, x, y, zf, two=False, along_y=False, length=1.95):
        lx, ly = (0.85, length) if along_y else (length, 0.85)
        bx(name, (lx, ly, 0.45), P(x, y, zf + 0.225), MT["dark"], g, 0.02)
        bx(f"{name}Blanket", (lx - 0.05 if along_y else lx - 0.15, ly - 0.15 if along_y else ly - 0.05, 0.08), P(x, y, zf + 0.49), MT["blanket"], g, 0.03)
        hx, hy = (x, y - (length / 2 - 0.04)) if along_y else (x - (length / 2 - 0.04), y)
        bx(f"{name}Head", (0.85, 0.08, 0.5) if along_y else (0.08, 0.85, 0.5), P(hx, hy, zf + 0.7), MT["trim"], g, 0.01)
        if two:
            bx(f"{name}Upper", (lx, ly, 0.1), P(x, y, zf + 1.3), MT["dark"], g, 0.01)
            bx(f"{name}UpperBlanket", (lx - 0.05 if along_y else lx - 0.15, ly - 0.15 if along_y else ly - 0.05, 0.08), P(x, y, zf + 1.39), MT["blanket"], g, 0.03)
            for s in (-1, 1):
                px, py = (x - 0.38, y + s * (length / 2 - 0.04)) if along_y else (x + s * (length / 2 - 0.04), y - 0.38)
                bx(f"{name}Post{s}", (0.08, 0.08, 1.35), P(px, py, zf + 0.675), MT["trim"], g)

    def world(h, lx, ly):
        wx, wy = h.to_world(lx, ly)
        return (ox + wx, wy, h.floor)

    for h in HOUSES:
        if h.name == "U":
            continue
        g = frame(h, root, "Int")
        room(h, g)
        zf, yb = h.floor, h.W / 2 - 0.15 - 0.55
        ex = h.a + 0.75                               # bunks along y in the round ends
        if h.name == "F":
            if MARK == 0:
                for k, x in enumerate((-1.5, 0.6)):
                    bunk(f"IntFBed{k}", g, x, yb, zf)
                bx("IntTable", (1.6, 0.8, 0.06), P(-0.6, -0.5, zf + 0.75), MT["panel"], g, 0.02)
                zcyl("IntTableLeg", 0.08, zf, zf + 0.72, MT["dark"], g, xy=(-0.6, -0.5), segs=8)
                for k, dx in enumerate((-1.2, 0.0)):
                    zcyl(f"IntStool{k}", 0.2, zf, zf + 0.45, MT["trim"], g, xy=(-0.6 + dx, -1.1), segs=10)
                bx("IntGalley", (0.6, 1.6, 0.9), P(3.0, 0, zf + 0.45), MT["panel"], g, 0.02)
                bx("IntGalleyTop", (0.64, 1.64, 0.04), P(3.0, 0, zf + 0.92), MT["trim"], g)
                bx("IntScreen", (0.9, 0.04, 0.55), P(1.6, h.W / 2 - 0.15 - 0.08, zf + 1.45), MT["amber"], g)
                bx("IntWashroom", (0.9, 1.2, hc), P(-3.3, 0, zf + hc / 2), MT["int_wall"], g)
                people += [("engineer", world(h, 1.0, -1.2), 30), ("security", world(h, 1.7, 0.2), 200)]
            else:                                     # front and back doors: bunks in the ends, the rest by the walls
                for k, s in enumerate((-1, 1)):
                    bunk(f"IntFBed{k}", g, s * ex, 0.0, zf, along_y=True)
                bx("IntWashroom", (1.0, 1.0, hc), P(-1.7, -1.35, zf + hc / 2), MT["int_wall"], g)
                bx("IntGalley", (1.0, 0.6, 0.9), P(1.7, -1.55, zf + 0.45), MT["panel"], g, 0.02)
                bx("IntGalleyTop", (1.04, 0.64, 0.04), P(1.7, -1.55, zf + 0.92), MT["trim"], g)
                bx("IntTable", (1.2, 0.7, 0.06), P(-1.6, 0.9, zf + 0.75), MT["panel"], g, 0.02)
                zcyl("IntTableLeg", 0.08, zf, zf + 0.72, MT["dark"], g, xy=(-1.6, 0.9), segs=8)
                zcyl("IntStool0", 0.2, zf, zf + 0.45, MT["trim"], g, xy=(-1.6, 0.25), segs=10)
                bx("IntScreen", (0.9, 0.04, 0.55), P(1.6, h.W / 2 - 0.15 - 0.08, zf + 1.45), MT["amber"], g)
                if MARK >= 3:   # the ladder up through the deck to the upper pod
                    K.ladder("IntUpLadder", P(-0.45, -0.8, zf), F.zw + 0.12, (0, -1), g, cage=False, width=0.4)
                people += [("engineer", world(h, 0.6, -0.6), 30), ("security", world(h, 0.9, 0.9), 200)]
        elif h.name in ("B", "C", "D"):
            two_back = h.name in ("C", "D")
            back = [] if h.door_at(1, 0.0) else [-1.1, 1.1]
            for k, x in enumerate(back):
                bunk(f"Int{h.name}Bed{k}", g, x, yb, zf, two_back)
            ends = {"B": 0 if MARK == 1 else 2, "C": 2, "D": 2}[h.name]
            two_end = h.name == "D" or (h.name == "B" and not back)
            for k, s in enumerate((-1, 1)[:ends]):
                bunk(f"Int{h.name}EndBed{k}", g, s * ex, 0.0, zf, two_end, along_y=True)
            people.append(("security", world(h, 0.0, -0.4), 90))
        elif h.name == "G":
            for j, (y, x0, x1) in enumerate(G_BEDS(h)):
                bx(f"IntGBed{j}", (x1 - x0, 0.7, 0.45), P((x0 + x1) / 2, y, zf + 0.225), MT["dark"], g, 0.02)
                m = max(2, int((x1 - x0) / 0.55))
                for i in range(m):
                    sphere(f"IntGPlant{j}{i}", 0.16, (x0 + 0.3 + i * (x1 - x0 - 0.6) / (m - 1), y, zf + 0.58), MT["plant"], g, 6)
            zcyl("IntGRecycler", 0.3, zf, zf + 1.3, MT["trim"], g, xy=(h.a + 1.25, 0), segs=10)
            people.append(("science", world(h, 0.0, 0.0), 0))
        elif h.name == "H":
            for t_, x in enumerate((-2.3, 2.3)):     # two long tables either side of the door-to-door path
                bx(f"IntHallTable{t_}", (1.0, 3.0, 0.06), P(x, 0, zf + 0.75), MT["panel"], g, 0.02)
                bx(f"IntHallTableBase{t_}", (0.3, 2.4, 0.72), P(x, 0, zf + 0.36), MT["dark"], g)
                for k, dx in enumerate((-0.75, 0.75)):
                    bx(f"IntHallBench{t_}{k}", (0.35, 2.8, 0.45), P(x + dx, 0, zf + 0.225), MT["trim"], g, 0.01)
            bx("IntBroadcast", (0.1, 2.0, 1.1), P(-3.9, 0, zf + 1.35), MT["amber"], g)
            bx("IntBroadcastFrame", (0.12, 2.2, 1.3), P(-3.95, 0, zf + 1.35), MT["dark"], g)
            for s in (-1, 1):
                bx(f"IntBroadcastPost{s}", (0.1, 0.1, 0.7), P(-3.95, s * 0.95, zf + 0.35), MT["dark"], g)
            people += [("engineer", world(h, 1.0, -1.6), 0), ("security", world(h, -1.0, 1.6), 180)]
    for name, (x0, y0), (x1, y1) in CORR:
        a, b = P(x0, y0, 0), P(x1, y1, 0)
        u = (b - a).normalized()
        K.obox(f"IntCorridor{name}", (1.6, (b - a).length + 0.6, 0.05), (a + b) / 2 + P(0, 0, DAIS - 0.025), u, MT["int_floor"], root)
    yb, y1 = YW + 0.4, Y1
    bx("IntPorchFloor", (2.0, yb - y1, 0.05), P(0, (yb + y1) / 2, DAIS - 0.025), MT["int_floor"], root)
    for s in (-1, 1):
        bx(f"IntPorchSide{s}", (0.08, yb - y1, hc), P(s * 1.0, (yb + y1) / 2, DAIS + hc / 2), MT["int_wall"], root)
        bx(f"IntPorchFront{s}", (0.4, 0.08, hc), P(s * 0.78, y1 + 0.04, DAIS + hc / 2), MT["int_wall"], root)
    bx("IntPorchDoor", (1.1, 0.06, 1.7), P(0, y1 + 0.03, DAIS + 0.85), MT["panel"], root)
    if MARK >= 3:   # the upper pod, drawn beside (south of the vestibule) at ground level
        ud = Pod("U", (0.0, CY - 10.0), L=4.6, W=3.0, topw=2.4, wall=2.2, floor=DAIS)
        g = frame(ud, root, "IntDrawn")
        room(ud, g)
        for k, s in enumerate((-1, 1)):               # four beds: two two-tier bunks along y in the ends
            bunk(f"IntUBed{k}", g, s * 1.25, 0.0, DAIS, True, along_y=True, length=1.6)
        bx("IntUHole", (0.7, 0.7, 0.02), P(-0.45, -0.8, DAIS + 0.01), MT["dark"], g)
        K.ladder("IntUpLadderTop", P(-0.45, -0.8, DAIS - 0.6), DAIS, (0, -1), g, cage=False, width=0.4)
        people.append(("engineer", (ox + 0.3, CY - 10.0 + 0.5, DAIS), 0))
    return people


BUILDERS = [platform, pods, corridors, entry, yard, utilities, mast] + ([defence] if MARK >= 4 else [])
PIVOTS = {"Masts"}
SEPARATE = {"Beacon"}
EMPTIES = {"SparkPoint", "HabLight", "SignFront", "RoofSpot0", "RoofSpot1"} | {f"AddOnSpot{k}" for k in range(5)}
KEEP = PIVOTS | SEPARATE | EMPTIES | {f"Build{k}" for k in range(len(PIECES))}
SIGNS = {"SignFront": ("QUARTERS 01", (0.95, 0.6, 0.25))}
PEOPLE = []   # filled by --interior: where reference crew figures stand


def crew(spots):
    """Reference crew figures at the cutaway's spots (skin tinted a grey Cardassian tone)."""
    folder = os.path.join(K.REPO, "game", "models", "crew")
    hair = ["HairSwept", "HairCrop", "HairShort", "HairBun", "HairCurly"]
    for i, (role, loc, yaw) in enumerate(spots):
        before = set(bpy.data.objects)
        bpy.ops.import_scene.gltf(filepath=os.path.join(folder, f"{role}.glb"))
        for o in set(bpy.data.objects) - before:
            base = o.name.split(".")[0]
            if base.endswith("_far") or base.startswith(("Crate", "Scanner", "Tool", "SampleCase", "Icosphere", "HelmetLamp")) \
                    or (base.startswith("Hair") and base != hair[i % len(hair)]):
                o.hide_render = o.hide_viewport = True
            if o.parent is None:
                o.location = loc
                o.rotation_euler = (0, 0, math.radians(yaw))
    tint_skin()


def tint_skin():
    for m in bpy.data.materials:
        if m.name.startswith("Skin") and m.node_tree:
            p = m.node_tree.nodes.get("Principled BSDF")
            if p is not None and not p.inputs["Base Color"].is_linked:
                p.inputs["Base Color"].default_value = (0.3, 0.28, 0.24, 1.0)


def main():
    if MARK not in range(6):
        sys.exit("--mark takes 0 (basic) to 5 (complex)")
    materials()
    root = K.assemble("prefab_habitat_cardassian", PIECES, BUILDERS)
    yf = Y1 - 0.15 - 1.05 - 0.7
    night = [("NPylon0", (1.0, 0.55, 0.15), 120, P(-2.2, yf + 0.6, 2.4)), ("NPylon1", (1.0, 0.55, 0.15), 120, P(2.2, yf + 0.6, 2.4))]
    cx, cy = (BB[0] + BB[1]) / 2, (BB[2] + BB[3]) / 2
    size = max(BB[1] - BB[0], BB[3] - BB[2])
    if MARK == 0:
        hero, inside = ((12.5, -15.5, 8.5), (0.0, 0.0, 1.8), 32), ((IN_X + 2.0, -9.0, 12.0), (IN_X, -0.4, 0.8), 30)
    else:
        hero = ((cx + 0.55 * size, cy - 0.95 * size, 0.55 * size), (cx, cy, 1.5), 30)
        inside = ((IN_X + cx + 0.15 * size, cy - 0.85 * size, 1.15 * size), (IN_X + cx, cy, 0.8), 28)
    shots = {"hero": hero,
             "close": ((5.0, -11.0, 2.8), (0.0, -3.0, 1.8), 26),
             "crew": ((IN_X + 1.2, -2.2, 3.4), (IN_X + 0.2, CY - 0.4, 1.0), 30),
             "night": ((cx - 0.5 * size, cy - 0.95 * size, 0.55 * size), (cx, cy, 1.5), 30),
             "top": ((cx, cy - 0.01, 80), (cx, cy, 0), "ortho", size + 4),
             "back": ((cx - 0.6 * size, cy + 0.9 * size, 0.55 * size), (cx, cy, 1.5), 30),
             "inside": inside}

    def cutaway():
        PEOPLE[:] = interior(IN_X)
        crew(PEOPLE)
    K.finish(root, KEEP, SEPARATE, "CardassianHabitatGrime", DAIS, shots=shots, night_lights=night, signs=SIGNS,
             extras=cutaway if CFG["preview"] and {"inside", "crew"} & set(CFG["shots"]) else None)
    if "--interior" in K.argv and not PEOPLE:   # mockup cutaway beside the model, never joined, baked or exported
        PEOPLE[:] = interior(IN_X)


main()
