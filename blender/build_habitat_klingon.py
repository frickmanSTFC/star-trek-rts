"""Klingon Prefab Habitat (`prefab_habitat_klingon`), Dawn of Warp era. MOCKUP stage: marks 0 to 5.

The Klingon counterpart of build_habitat.py: the same rooms, crew counts and supply numbers (Claude Doc "Habitat
Supplies & Marks"), in Klingon shapes. Warriors' longhouses on raised dark-stone daises: long modules with pointed
prow ends, walls leaning in, steep ridged roofs with rows of swept-back spikes and blade fins over the prows; red-glowing
slit windows; a heavy angular airlock porch with a slab door and a spiked canopy; braziers either side of the steps,
war banners, a blade rack, an angular water tank, a generator with exhaust stacks, a spiked antenna mast; a small
hatch in a prow as each bunk house's escape route. Original designs: no canon emblems.

Marks (beds 2 / 4 / 6 / 10 / 16 / 24, as the human habitat), the houses forming a keep round a central corridor:
  0 Basic      the front longhouse F.
  I Twin       + a back longhouse B behind it, joined by a covered corridor.
  II Garden    + a glass-roofed grow-house G east of the corridor's middle (grow beds, a recycler); B gets two more beds.
  III Stacked  + an upper storey U on F (F's roof becomes a flat deck with a spiked parapet; a ladder up inside);
               red visor plates over the slits.
  IV Hab block + a great hall H west of the corridor (feast table, hearth) and a bunk house C beyond it; bolted armour
               plates; a spiked iron fence with a gate.
  V Complex    + a bunk house D behind B; the great hall's roof becomes a glazed atrium with trees; a blast-door housing
               on the porch; a crenellated stone curtain wall outside the fence; a spiked watch tower.

Frame (building_kit.py): Blender +Z up, front toward -Y (= Godot +Z); 1 unit = 1 world unit.

Run:
  blender -b --factory-startup --python blender/build_habitat_klingon.py -- --mark 0 --preview <dir> --shots hero,close,game,inside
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
CFG = K.setup("prefab_habitat_klingon")
CFG["id"] = f"prefab_habitat_klingon-mk{MARK}"

CY = 0.8                      # the front longhouse's centre y
DAIS = 0.5                    # the stone daises' top = the ground floor


class House:
    """A longhouse: centre c, rot 0 = along x / 1 = along y; body length L between the prows, width W at the foot and
    TOPW at the eaves, PROW past the body at each end, walls `wall` high from `floor`; roof 'ridge', 'glass' or
    'flat'; doors = [(side, local x)] on the long walls (side -1 the local front (-y), +1 the back)."""

    def __init__(self, name, c, rot=0, L=6.4, W=4.2, topw=2.8, prow=1.2, wall=2.4, floor=DAIS, roof="ridge", doors=(), hatch=False):
        self.name, self.c, self.rot, self.L, self.W, self.topw, self.prow = name, c, rot, L, W, topw, prow
        self.wall, self.floor, self.roof, self.doors, self.hatch = wall, floor, roof, list(doors), hatch
        self.zw = floor + wall
        self.zr = self.zw + 1.2 * W / 4.2

    def to_world(self, lx, ly):
        return (self.c[0] + lx, self.c[1] + ly) if self.rot == 0 else (self.c[0] - ly, self.c[1] + lx)

    def outline(self, zrel, inset=0.0):
        """The plan at height floor + zrel as six local points (west prow, then counter-clockwise)."""
        f = zrel / self.wall
        hw = (self.W + (self.topw - self.W) * f) / 2 - inset
        hl = self.L / 2 - 0.25 * f - inset * 0.5
        pr = hl + self.prow * (1 - 0.35 * f) - inset * 1.2
        z = self.floor + zrel
        return [P(-pr, 0, z), P(-hl, -hw, z), P(hl, -hw, z), P(pr, 0, z), P(hl, hw, z), P(-hl, hw, z)]

    def tilt(self):
        return math.atan(((self.W - self.topw) / 2) / self.wall)

    def on_wall(self, side, x, zrel, out=0.0):
        hw = (self.W + (self.topw - self.W) * zrel / self.wall) / 2
        t = self.tilt()
        return P(x, side * hw, self.floor + zrel) + P(0, side * math.cos(t), math.sin(t)) * out

    def door_at(self, side, x):
        return any(s == side and abs(x - dx) < 1.3 for s, dx in self.doors)


# ---------------------------------------------------------------- layout per mark
F = House("F", (0.0, CY), roof="flat" if MARK >= 3 else "ridge", doors=[(-1, 0.0)] + ([(1, 0.0)] if MARK >= 1 else []), hatch=True)
HOUSES = [F]
CORR = []                     # (name, (x0, y0), (x1, y1)): a covered corridor between two wall-foot points (world)
JY = CY + 3.25                # the junction: the middle of the F-B corridor
if MARK >= 1:
    B = House("B", (0.0, CY + 6.5), doors=[(-1, 0.0)] + ([(1, 0.0)] if MARK >= 5 else []), hatch=True)
    HOUSES.append(B)
    CORR.append(("FB", (0.0, CY + 2.1), (0.0, CY + 4.4)))
if MARK >= 2:
    G = House("G", (7.0, JY), rot=1, roof="glass", doors=[(1, 0.0)])
    HOUSES.append(G)
    CORR.append(("JG", (1.0, JY), (4.9, JY)))
if MARK >= 3:
    U = House("U", (0.0, CY), L=3.6, W=3.0, topw=2.2, prow=0.8, wall=2.2, floor=F.zw, roof="ridge")
    HOUSES.append(U)
if MARK >= 4:
    H = House("H", (-8.6, JY), rot=1, L=7.0, W=6.0, topw=4.2, prow=1.4, wall=2.8, roof="glass" if MARK >= 5 else "ridge", doors=[(-1, 0.0), (1, 0.0)])
    C = House("C", (-16.0, JY), rot=1, doors=[(-1, 0.0)], hatch=True)
    HOUSES += [H, C]
    CORR += [("JH", (-1.0, JY), (-5.6, JY)), ("HC", (-11.6, JY), (-13.9, JY))]
if MARK >= 5:
    D = House("D", (0.0, CY + 13.0), doors=[(-1, 0.0)], hatch=True)
    HOUSES.append(D)
    CORR.append(("BD", (0.0, CY + 8.6), (0.0, CY + 10.9)))
HMAP = {h.name: h for h in HOUSES}

BACK_Y = max(h.c[1] for h in HOUSES if h.rot == 0 and h.floor == DAIS)   # the northernmost x-house (the mast goes behind it)
XS = [x for h in HOUSES for x in (h.c[0] - (h.L / 2 + h.prow + 1.6 if h.rot == 0 else h.W / 2 + 1.6), h.c[0] + (h.L / 2 + h.prow + 1.6 if h.rot == 0 else h.W / 2 + 1.6))]
YS = [y for h in HOUSES for y in (h.c[1] - (h.W / 2 + 1.6 if h.rot == 0 else h.L / 2 + h.prow + 1.6), h.c[1] + (h.W / 2 + 1.6 if h.rot == 0 else h.L / 2 + h.prow + 1.6))]
BB = (min(XS + [-8.0]) - 1.0, max(XS + [7.6]) + 1.0, min(YS + [CY - 6.0]) - 0.6, max(YS) + 1.0)   # incl. yard and utilities
IN_X = BB[1] + 6.0 - BB[0]                    # the inside cutaway's offset: its west edge 6 m past the model's east
PIECES = ["Dais", "Houses", "Corridors", "Entry", "Yard", "Utilities", "Mast"] + (["Defence"] if MARK >= 4 else [])


def materials():
    K.materials()
    for key, colour in (("hull", (0.13, 0.12, 0.12)), ("panel", (0.2, 0.19, 0.19)), ("accent", (0.09, 0.006, 0.006))):
        MT[key].node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (*colour, 1.0)
        MT[key]["colour"] = colour
    MT["hull"].node_tree.nodes["Principled BSDF"].inputs["Metallic"].default_value = 0.6
    K.mat("bronze", "Bronze", (0.45, 0.3, 0.15), 0.85, 0.35, textured=True)
    K.mat("blood", "BloodRed", (0.09, 0.006, 0.006), 0.3, 0.45, textured=True)
    K.mat("stone", "DarkStone", (0.17, 0.16, 0.15), 0.0, 0.85, textured=True)
    K.mat("redglow", "RedGlow", (0.5, 0.05, 0.02), 0.0, 0.4, emission=(1.0, 0.06, 0.01), strength=2.5)
    K.mat("fire", "Fire", (1.0, 0.3, 0.04), 0.0, 0.5, emission=(1.0, 0.28, 0.03), strength=3.0)
    K.mat("cloth", "Banner", (0.09, 0.006, 0.006), 0.0, 0.85, cull=False)
    K.mat("black", "BannerBlack", (0.03, 0.03, 0.03), 0.0, 0.8, cull=False)
    K.mat("blade", "Blade", (0.6, 0.62, 0.64), 0.95, 0.2)
    K.mat("fur", "Fur", (0.3, 0.22, 0.15), 0.0, 1.0)
    K.mat("plant", "Plant", (0.14, 0.3, 0.08), 0.0, 0.75)
    K.mat("soil", "Soil", (0.16, 0.1, 0.07), 0.0, 0.9)
    m = bpy.data.materials.new("KlingonGlass")   # smoky see-through glazing (not grimed)
    m.use_nodes = True
    p = m.node_tree.nodes["Principled BSDF"]
    p.inputs["Base Color"].default_value = (0.75, 0.6, 0.55, 1.0)
    p.inputs["Roughness"].default_value = 0.05
    p.inputs["Alpha"].default_value = 0.25
    m.use_backface_culling = False
    m.surface_render_method = "BLENDED"
    m["colour"] = (0.75, 0.6, 0.55)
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


def frame(h, g, prefix=""):
    """An empty at the house's centre, turned to its axis: everything of the house is built in its local frame."""
    e = empty(f"{prefix}{h.name}Frame", P(h.c[0], h.c[1], 0), g)
    e.rotation_euler.z = h.rot * math.pi / 2
    return e


def G_BEDS(h):  # noqa: N802
    """The grow-house's beds as (local y, x from, x to): the front row whole, the back row split round the door."""
    e = h.L / 2 - 0.4
    return [(-0.9, -e, e), (0.85, -e, -1.2), (0.85, 1.2, e)]   # clear of the corridor's end (2 m wide, 0.9 m in)


def slit_xs(h):
    n = max(1, int((h.L - 1.0) / 1.4) + 1)
    span = 1.4 * (n - 1)
    return [-span / 2 + 1.4 * i for i in range(n)]


# ---------------------------------------------------------------- builders
def dais(g):
    """A dark stone dais under every ground-floor house, a plinth and steps in front of F's porch, the add-on spots."""
    for h in HOUSES:
        if h.floor != DAIS:
            continue
        hf = frame(h, g, "Dais")
        ring0 = [P(p.x, p.y, 0.0) for p in h.outline(0, -0.9)]
        loft(f"{h.name}Dais", [ring0, h.outline(0, -0.75)], MT["stone"], hf)
    y1 = CY - F.W / 2 - 1.6
    yd = CY - F.W / 2 - 0.75
    bx("PorchPlinth", (2.6, yd - (y1 - 0.15) + 0.2, DAIS), P(0, (yd + 0.2 + y1 - 0.15) / 2, DAIS / 2), MT["stone"], g, 0.01)
    for j in range(3):
        z = DAIS * (j + 1) / 4
        bx(f"Step{j}", (2.6, 0.35, z), P(0, y1 - 0.15 - 0.35 * (3 - j) + 0.175, z / 2), MT["stone"], g, 0.01)
    for k, (x, y) in enumerate(((BB[0] + 1, BB[2] + 1), (BB[1] - 1, BB[2] + 1), (BB[0] + 1, BB[3] - 1), (BB[1] - 1, BB[3] - 1), (0.0, BB[3] - 0.5))):
        K.point(f"AddOnSpot{k}", P(x, y, 0), g)


def houses(g):
    for h in HOUSES:
        house(h, g)


def house(h, g):
    """Walls (leaning in, pointed prows), a blood-red band under the eaves, red slits on the long walls (Mk III: red
    visor plates; Mk IV: bolted armour plates between), the escape hatch on the east prow, the roof."""
    hf = frame(h, g)
    n = h.name
    loft(f"{n}Walls", [h.outline(0), h.outline(h.wall)], MT["hull"], hf)
    loft(f"{n}EaveBand", [h.outline(h.wall - 0.25, -0.03), h.outline(h.wall, -0.03)], MT["blood"], hf, cap_bottom=False, cap_top=False)
    t = h.tilt()
    zs = 1.55 / 2.4 * h.wall                      # slit centre above the floor
    for side in (-1, 1):
        if h.roof == "glass":
            break
        xs = [x for x in slit_xs(h) if not h.door_at(side, x)]
        for k, x in enumerate(xs):
            c = h.on_wall(side, x, zs, 0.02)
            bx(f"{n}SlitFrame{side}{k}", (0.22, 0.06, 0.8), c, MT["bronze"], hf, rot=(side * t, 0, 0))
            bx(f"{n}Slit{side}{k}", (0.1, 0.05, 0.65), c + P(0, side * 0.02, 0), MT["redglow"], hf, rot=(side * t, 0, 0)).visible_shadow = False
            if MARK >= 3:
                v = h.on_wall(side, x, zs + 0.5, 0.12)
                bx(f"{n}Visor{side}{k}", (0.4, 0.04, 0.22), v, MT["blood"], hf, 0.01, rot=(side * (t + math.radians(35)), 0, 0))
        if MARK >= 4:
            for k, x in enumerate(xs[:-1]):
                xm = (x + xs[k + 1]) / 2
                if abs(xs[k + 1] - x) > 2.0:
                    continue
                c = h.on_wall(side, xm, zs, 0.03)
                bx(f"{n}Armour{side}{k}", (0.75, 0.04, 1.3), c, MT["panel"], hf, 0.02, rot=(side * t, 0, 0))
                for j, dz in enumerate((-0.5, 0.5)):
                    bx(f"{n}Bolt{side}{k}{j}", (0.06, 0.05, 0.06), c + P(0, side * 0.03, dz), MT["bronze"], hf, rot=(side * t, 0, 0))
    if h.hatch:
        pr = h.outline(1.2 / 2.4 * h.wall)
        a, b = pr[2], pr[3]
        mid = (a + b) / 2
        d = (b - a).normalized()
        nn = P(d.y, -d.x, 0)
        if mid.dot(nn) < 0:
            nn = -nn
        K.obox(f"{n}EscapeHatch", (0.04, 0.9, 1.1), mid + nn * 0.03, d, MT["panel"], hf, up=P(0, 0, 1))
        K.obox(f"{n}EscapeStripe", (0.05, 0.92, 0.1), mid + nn * 0.05 + P(0, 0, 0.45), d, MT["blood"], hf, up=P(0, 0, 1))
        K.obox(f"{n}EscapeBar", (0.06, 0.5, 0.05), mid + nn * 0.08 - P(0, 0, 0.2), d, MT["bronze"], hf, up=P(0, 0, 1))
    if h.roof == "flat":
        flat_roof(h, hf)
    else:
        roof(h, hf)


def roof(h, hf):
    """A steep roof from the overhanging eaves to a ridge. 'ridge': swept-back spikes, bronze capping and a blade fin
    over each prow; 'glass': the same shape glazed, with blood-red frame ribs (and, in the hall, trees under it)."""
    n = h.name
    eav = h.outline(h.wall, -0.3)
    rl = h.L / 2 - 0.6
    rw, re = P(-rl, 0, h.zr), P(rl, 0, h.zr)
    bm = bmesh.new()
    e = [bm.verts.new(p) for p in eav]
    vw, ve = bm.verts.new(rw), bm.verts.new(re)
    for f_ in ((e[0], e[1], vw), (e[1], e[2], ve, vw), (e[2], e[3], ve), (e[3], e[4], ve), (e[4], e[5], vw, ve), (e[5], e[0], vw)):
        bm.faces.new(f_)
    if h.roof != "glass":
        bm.faces.new(list(reversed(e)))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    glass = h.roof == "glass"
    o = K.mesh_object(f"{n}Roof", bm, MT["glass"] if glass else MT["panel"], hf)
    o.visible_shadow = not glass
    beam(f"{n}RidgeCap", rw, re, 0.12, MT["bronze"], hf)
    if glass:   # frame ribs: across the body every ~1.2 m, and the hips
        k_n = max(2, int(2 * rl / 1.2))
        for k in range(k_n + 1):
            x = -rl + 2 * rl * k / k_n
            for side in (-1, 1):
                hw = (h.topw / 2 + 0.3)
                beam(f"{n}GlassRib{k}{side}", P(x * (h.L / 2 - 0.25 + 0.15) / rl, side * hw, h.zw), P(x, 0, h.zr), 0.07, MT["blood"], hf)
        for i, k in enumerate((0, 1, 2, 3, 4, 5)):
            beam(f"{n}GlassHip{i}", eav[k], rw if k in (0, 1, 5) else re, 0.08, MT["blood"], hf)
        if n == "H":   # the atrium: trees in planters
            for k, (x, y) in enumerate(((-1.6, -0.8), (0.2, 1.0), (1.8, -0.6))):
                zcyl(f"HPlanter{k}", 0.45, h.floor, h.floor + 0.4, MT["bronze"], hf, xy=(x, y), segs=12)
                zcyl(f"HTrunk{k}", 0.07, h.floor + 0.4, h.floor + 1.8, MT["soil"], hf, xy=(x, y), segs=8)
                sphere(f"HTree{k}", 0.65, (x, y, h.floor + 2.2), MT["plant"], hf, 12)
        if n == "G":   # grow beds along the house (the back row split for the door)
            for j, (y, x0, x1) in enumerate(G_BEDS(h)):
                bx(f"GBed{j}", (x1 - x0, 0.7, 0.45), P((x0 + x1) / 2, y, h.floor + 0.225), MT["hull"], hf, 0.02)
                bx(f"GSoil{j}", (x1 - x0 - 0.1, 0.62, 0.02), P((x0 + x1) / 2, y, h.floor + 0.46), MT["soil"], hf)
                m = max(2, int((x1 - x0) / 0.55))
                for i in range(m):
                    sphere(f"GPlant{j}{i}", 0.16, (x0 + 0.3 + i * (x1 - x0 - 0.6) / (m - 1), y, h.floor + 0.58), MT["plant"], hf, 6)
            zcyl("GRecycler", 0.3, h.floor, h.floor + 1.3, MT["bronze"], hf, xy=(h.L / 2 + 0.3, 0), segs=10)
        return
    for k in range(7):
        x = -rl + 2 * rl * (k + 0.5) / 7
        base = P(x, 0, h.zr + 0.04)
        K.strut(f"{n}RidgeSpike{k}", base, base + P(0, 0.35, 0.55), 0.07, MT["hull"], hf, 6)
    for s in (-1, 1):
        x0 = s * (rl - 0.1)
        sc = h.W / 4.2
        bm = bmesh.new()
        pts = [P(x0, -0.06, h.zr - 0.3 * sc), P(x0 + s * 1.9 * sc, -0.06, h.zw - 0.2), P(x0 + s * 1.1 * sc, -0.06, h.zr + 1.3 * sc),
               P(x0, 0.06, h.zr - 0.3 * sc), P(x0 + s * 1.9 * sc, 0.06, h.zw - 0.2), P(x0 + s * 1.1 * sc, 0.06, h.zr + 1.3 * sc)]
        v = [bm.verts.new(p) for p in pts]
        bm.faces.new((v[0], v[1], v[2]))
        bm.faces.new((v[3], v[5], v[4]))
        for i in range(3):
            j = (i + 1) % 3
            bm.faces.new((v[i], v[i + 3], v[j + 3], v[j]))
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        K.mesh_object(f"{n}Fin{s}", bm, MT["blood"], hf)
        beam(f"{n}FinEdge{s}", pts[1] + P(0, 0.06, 0), pts[2] + P(0, 0.06, 0), 0.06, MT["bronze"], hf)
    if (MARK < 3 and n == "F") or n == "U":
        K.point("RoofSpot0", P(-1.0, 0, h.zr) + P(h.c[0], h.c[1], 0), hf.parent)
        K.point("RoofSpot1", P(1.0, 0, h.zr) + P(h.c[0], h.c[1], 0), hf.parent)
        K.point("SparkPoint", P(h.c[0], h.c[1], h.zr + 0.6), hf.parent)


def flat_roof(h, hf):
    """Mk III: F's roof is a flat deck under the upper storey, edged by a spiked parapet."""
    loft(f"{h.name}Deck", [h.outline(h.wall, -0.2), [P(p.x, p.y, p.z + 0.12) for p in h.outline(h.wall, -0.2)]], MT["panel"], hf)
    ring = h.outline(h.wall, -0.15)
    k = 0
    for a, b in zip(ring, ring[1:] + ring[:1]):
        d = b - a
        m = max(1, int(d.length / 0.7))
        for i in range(m):
            p = a + d * ((i + 0.5) / m) + P(0, 0, 0.12)
            K.strut(f"{h.name}Parapet{k}", p, p + P(0, 0, 0.55), 0.06, MT["hull"], hf, 5)
            k += 1
        beam(f"{h.name}ParapetRail{k}", a + P(0, 0, 0.5), b + P(0, 0, 0.5), 0.05, MT["bronze"], hf)


def corridors(g):
    """Covered corridors between the houses: a trapezoid section (2.0 wide at the floor, 1.4 at the top, 2.3 high)
    on a stone plinth, a blood-red band, a row of short spikes; both ends run 0.9 m into the walls they meet."""
    for name, (x0, y0), (x1, y1) in CORR:
        a, b = P(x0, y0, 0), P(x1, y1, 0)
        u = (b - a).normalized()
        a, b = a - u * 0.9, b + u * 0.9
        s = P(-u.y, u.x, 0)
        sec = [(-1.0, 0.0), (1.0, 0.0), (0.7, 2.3), (-0.7, 2.3)]
        rings = [[q + s * o + P(0, 0, DAIS + z) for o, z in sec] for q in (a, b)]
        loft(f"Corridor{name}", rings, MT["hull"], g)
        bandr = [[q + s * o * 0.99 + P(0, 0, DAIS + z) for o, z in ((-0.75, 2.05), (0.75, 2.05), (0.71, 2.25), (-0.71, 2.25))] for q in (a + u * 0.85, b - u * 0.85)]
        loft(f"CorridorBand{name}", [[p + s * 0.0 for p in r] for r in bandr], MT["blood"], g)
        pa, pb = P(x0, y0, 0), P(x1, y1, 0)
        mid = (pa + pb) / 2
        K.obox(f"CorridorPlinth{name}", (2.4, (pb - pa).length + 1.2, DAIS), mid + P(0, 0, DAIS / 2), u, MT["stone"], g)
        n = max(1, int((pb - pa).length / 0.8))
        for i in range(n):
            p = pa + (pb - pa) * ((i + 0.5) / n) + P(0, 0, DAIS + 2.3)
            K.strut(f"CorridorSpike{name}{i}", p, p + P(0, 0, 0.4), 0.05, MT["bronze"], g, 5)


def entry(g):
    """F's airlock porch: an angular block narrowing upward, a slab door in a blood-red frame with bronze bands and a
    red glow strip, a spiked canopy, the sign; Mk V: a blast-door housing over the canopy and channels down the door."""
    yw = CY - F.W / 2
    y1 = yw - 1.6
    h = 2.6
    loft("Porch", [[P(-1.1, yw + 0.4, DAIS), P(1.1, yw + 0.4, DAIS), P(1.1, y1, DAIS), P(-1.1, y1, DAIS)],
                   [P(-0.85, yw + 0.4, DAIS + h), P(0.85, yw + 0.4, DAIS + h), P(0.85, y1 + 0.25, DAIS + h), P(-0.85, y1 + 0.25, DAIS + h)]],
         MT["hull"], g)
    t = math.atan(0.25 / h)
    cf = P(0, y1 + 0.12, DAIS + 1.0)
    bx("DoorFrame", (1.3, 0.08, 2.0), cf + P(0, -0.04, 0), MT["blood"], g, 0.01, rot=(-t, 0, 0))
    bx("Door", (1.0, 0.08, 1.85), cf + P(0, -0.07, -0.05), MT["panel"], g, 0.01, rot=(-t, 0, 0))
    for j in range(3):
        bx(f"DoorBand{j}", (1.02, 0.03, 0.06), cf + P(0, -0.12, -0.6 + j * 0.55), MT["bronze"], g, rot=(-t, 0, 0))
    bx("DoorGlow", (0.9, 0.05, 0.08), cf + P(0, -0.08, 1.12), MT["redglow"], g, rot=(-t, 0, 0)).visible_shadow = False
    bx("Canopy", (2.6, 1.1, 0.12), P(0, y1 - 0.2, DAIS + h + 0.05), MT["blood"], g, 0.02, rot=(math.radians(-12), 0, 0))
    for k, x in enumerate((-1.1, -0.4, 0.4, 1.1)):
        K.strut(f"CanopySpike{k}", P(x, y1 - 0.72, DAIS + h - 0.05), P(x, y1 - 1.15, DAIS + h - 0.25), 0.05, MT["hull"], g, 6)
    K.marker("SignFront", P(0, y1 - 0.05, DAIS + h - 0.35), (math.radians(90), 0, 0), 1.6, 0.16, g)
    K.point("HabLight", P(0, y1 - 1.4, DAIS + 2.0), g)
    if MARK >= 5:
        bx("BlastHousing", (2.0, 0.6, 0.45), P(0, y1 + 0.25, DAIS + h + 0.35), MT["hull"], g, 0.03)
        K.stripes("BlastStripes", P(-0.95, y1 - 0.04), P(0.95, y1 - 0.04), 0.16, DAIS + h + 0.578, g)
        for s in (-1, 1):
            bx(f"BlastChannel{s}", (0.08, 0.08, 2.3), P(s * 0.75, y1 + 0.18, DAIS + 1.15), MT["panel"], g, rot=(-t, 0, 0))


def yard(g):
    """In front: two braziers flanking the steps, two war banners, a blade rack."""
    yf = CY - F.W / 2 - 1.6 - 1.4
    for k, s in enumerate((-1, 1)):
        x = s * 2.2
        for j in range(3):
            a = math.radians(90 + 120 * j)
            beam(f"BrazierLeg{k}{j}", P(x + 0.35 * math.cos(a), yf + 0.35 * math.sin(a), 0.0), P(x, yf, 0.9), 0.05, MT["hull"], g)
        K.lathe(f"Brazier{k}", [(0, 0.0), (0.2, 0.02), (0.38, 0.14), (0.42, 0.3), (0.38, 0.3), (0.34, 0.16), (0.18, 0.06), (0, 0.06)],
                MT["bronze"], g, (x, yf, 0.85), segs=14)
        zcyl(f"Flame{k}", 0.26, 1.12, 1.75, MT["fire"], g, xy=(x, yf), segs=9, radius2=0.02).visible_shadow = False
    for k, s in enumerate((-1, 1)):
        x, y = s * 3.9, CY - F.W / 2 - 0.55
        zcyl(f"BannerPole{k}", 0.05, DAIS, DAIS + 4.2, MT["hull"], g, xy=(x, y), segs=8)
        K.strut(f"BannerSpike{k}", P(x, y, DAIS + 4.2), P(x, y, DAIS + 4.65), 0.05, MT["bronze"], g, 6)
        beam(f"BannerArm{k}", P(x, y, DAIS + 4.0), P(x + s * -0.9, y, DAIS + 4.0), 0.04, MT["bronze"], g)
        xb = x - s * 0.45
        bx(f"Banner{k}", (0.85, 0.02, 2.2), P(xb, y, DAIS + 2.85), MT["cloth"], g)
        bm = bmesh.new()
        pts = [P(xb - 0.3, y - 0.02, DAIS + 3.4), P(xb, y - 0.02, DAIS + 2.95), P(xb + 0.3, y - 0.02, DAIS + 3.4),
               P(xb + 0.3, y - 0.02, DAIS + 3.15), P(xb, y - 0.02, DAIS + 2.7), P(xb - 0.3, y - 0.02, DAIS + 3.15)]
        bm.faces.new([bm.verts.new(p) for p in pts])
        K.mesh_object(f"BannerMark{k}", bm, MT["black"], g)
    rx, ry = -4.4, yf + 0.4
    for k, dx in enumerate((-0.6, 0.6)):
        zcyl(f"RackPost{k}", 0.05, 0.0, 1.5, MT["hull"], g, xy=(rx + dx, ry), segs=6)
    beam("RackBar", P(rx - 0.65, ry, 1.35), P(rx + 0.65, ry, 1.35), 0.06, MT["bronze"], g)
    for k in range(4):
        x = rx - 0.45 + k * 0.3
        K.obox(f"RackBlade{k}", (0.02, 0.12, 1.2), P(x, ry - 0.06, 0.78), P(0, 0, 1), MT["blade"], g, up=P(0, -1, 0))


def utilities(g):
    """An angular water tank with a red band and a pipe into F's wall; a generator with exhaust stacks and its cable
    into F's wall. Mk 0: behind F; from Mk I (B stands there) out at F's front corners."""
    if MARK == 0:
        tx, ty, gx, gy = -4.6, CY + 3.0, 3.6, CY + 3.75
    else:
        tx, ty, gx, gy = -6.5, CY - 3.6, 6.3, CY - 3.4
    loft("Tank", [[P(tx + 0.75 * math.cos(math.radians(22.5 + 45 * k)), ty + 0.75 * math.sin(math.radians(22.5 + 45 * k)), z) for k in range(8)] for z in (0.0, 2.2)],
         MT["hull"], g)
    zcyl("TankBand", 0.78, 1.2, 1.45, MT["blood"], g, xy=(tx, ty), segs=8)
    zcyl("TankCap", 0.35, 2.2, 2.4, MT["bronze"], g, xy=(tx, ty), segs=8)
    bx("Generator", (1.8, 1.1, 1.2), P(gx, gy, 0.6), MT["panel"], g, 0.04)
    gs = 1 if MARK == 0 else -1                     # the generator's grille faces F
    bx("GeneratorGrille", (1.2, 0.04, 0.6), P(gx, gy - gs * 0.56 if MARK == 0 else gy + 0.56, 0.65), MT["redglow"], g).visible_shadow = False
    for k, dx in enumerate((-0.5, 0.5)):
        zcyl(f"Exhaust{k}", 0.1, 1.2, 2.3, MT["hull"], g, xy=(gx + dx, gy + gs * 0.25), segs=8)
        zcyl(f"ExhaustCap{k}", 0.15, 2.3, 2.38, MT["bronze"], g, xy=(gx + dx, gy + gs * 0.25), segs=8)
    if MARK == 0:
        a = F.on_wall(1, -2.0, 0.5)
        bent_pipe("TankPipe", [P(tx + 0.7, ty, 1.0), P(-2.0, ty, 1.0), P(-2.0, CY + a.y + 0.02, a.z)], 0.06, MT["bronze"], g, segs=10)
        cx = gx - 0.75
        b = F.on_wall(1, cx, 0.5)
        yo = CY + F.W / 2 + 0.08
        bent_pipe("GenCable", [P(cx, gy - 0.53, DAIS + 0.05), P(cx, yo, DAIS + 0.05), P(cx, yo, b.z), P(cx, CY + b.y + 0.01, b.z)],
                  0.035, MT["cable"], g, bend=4, segs=6, flange=False, welds=False)
        return
    a = F.on_wall(-1, -3.0, 0.5)
    bent_pipe("TankPipe", [P(tx + 0.7, ty, 1.0), P(-3.0, ty, 1.0), P(-3.0, CY + a.y - 0.02, a.z)], 0.06, MT["bronze"], g, segs=10)
    b = F.on_wall(-1, 3.0, 0.5)
    yd = CY - F.W / 2 - 0.85
    bent_pipe("GenCable", [P(gx - 0.75, gy + 0.53, 0.03), P(gx - 0.75, yd - 0.05, 0.03), P(3.0, yd - 0.05, 0.03), P(3.0, yd - 0.05, DAIS + 0.05),
                           P(3.0, CY - F.W / 2 - 0.08, DAIS + 0.05), P(3.0, CY - F.W / 2 - 0.08, b.z), P(3.0, CY + b.y - 0.01, b.z)],
              0.035, MT["cable"], g, bend=4, segs=6, flange=False, welds=False)


def mast(g):
    """A spiked antenna mast on the dais behind the northernmost house, a small dish (the pivot the game may turn), the
    red beacon."""
    mx, my = -2.8, BACK_Y + F.W / 2 + 0.55
    piv = empty("Masts", P(mx, my, DAIS), g)
    zcyl("MastPole", 0.07, 0, 5.2, MT["hull"], piv, segs=8, radius2=0.04)
    for k, z in enumerate((2.0, 3.0, 4.0)):
        for s in (-1, 1):
            K.strut(f"MastSpike{k}{s}", P(0, 0, z), P(s * 0.45, 0, z + 0.35), 0.03, MT["bronze"], piv, 5)
    d = K.lathe("Dish", [(0, 0.0), (0.2, 0.02), (0.36, 0.08), (0.45, 0.17), (0.46, 0.17), (0.36, 0.06), (0.2, 0.0), (0, -0.02)], MT["hull"], piv,
                (0.3, 0.2, 4.6), segs=16)
    d.rotation_euler = (math.radians(55), 0, math.radians(-30))
    sphere("Beacon", 0.08, P(mx, my, DAIS + 5.28), MT["beacon"], g, 10)


def defence(g):
    """Mk IV: a spiked iron fence round the keep with a gate in front; Mk V: a crenellated stone curtain wall outside
    it and a spiked watch tower."""
    if MARK < 4:
        return
    x0, x1, y0, y1 = BB
    gate = 2.8
    pts = [(-gate, y0), (x0, y0), (x0, y1), (x1, y1), (x1, y0), (gate, y0)]
    k = 0
    for (ax_, ay_), (bx_, by_) in zip(pts, pts[1:]):
        a_, b_ = P(ax_, ay_, 0), P(bx_, by_, 0)
        n = max(1, round((b_ - a_).length / 0.6))
        for i in range(n + 1):
            q = a_.lerp(b_, i / n)
            zcyl(f"FenceBar{k}", 0.03, 0.0, 2.0, MT["hull"], g, xy=(q.x, q.y), segs=5)
            K.strut(f"FenceTip{k}", P(q.x, q.y, 2.0), P(q.x, q.y, 2.3), 0.05, MT["bronze"], g, 4)
            k += 1
        for j, z in enumerate((0.3, 1.7)):
            beam(f"FenceRail{k}_{j}", a_ + P(0, 0, z), b_ + P(0, 0, z), 0.05, MT["hull"], g)
    for s in (-1, 1):
        bx(f"GatePier{s}", (0.6, 0.6, 2.8), P(s * gate, y0, 1.4), MT["stone"], g, 0.03)
        zcyl(f"GateFire{s}", 0.2, 2.8, 3.3, MT["fire"], g, xy=(s * gate, y0), segs=8, radius2=0.02).visible_shadow = False
    if MARK < 5:
        return
    e = 1.6
    runs = [((-gate - 0.6, y0 - e), (x0 - e, y0 - e)), ((x0 - e, y0 - e), (x0 - e, y1 + e)), ((x0 - e, y1 + e), (x1 + e, y1 + e)),
            ((x1 + e, y1 + e), (x1 + e, y0 - e)), ((x1 + e, y0 - e), (gate + 0.6, y0 - e))]
    for i, ((ax_, ay_), (bx_, by_)) in enumerate(runs):
        a_, b_ = P(ax_, ay_, 0), P(bx_, by_, 0)
        u = (b_ - a_).normalized()
        L = (b_ - a_).length + 1.0
        mid = (a_ + b_) / 2
        K.obox(f"CurtainWall{i}", (0.9, L, 2.4), mid + P(0, 0, 1.2), u, MT["stone"], g)
        m = int(L / 1.2)
        for j in range(m):
            p = a_ - u * 0.5 + u * (1.2 * j + 0.6)
            if j % 2 == 0:
                K.obox(f"Merlon{i}_{j}", (0.9, 0.6, 0.5), p + P(0, 0, 2.65), u, MT["stone"], g)
            else:
                K.strut(f"WallSpike{i}_{j}", p + P(0, 0, 2.4), p + P(0, 0, 2.95), 0.06, MT["hull"], g, 5)
    tx, ty, zd = x1 - 2.0, y0 + 2.0, 7.0
    loft("TowerShaft", [[P(tx + r * math.cos(math.radians(45 + 90 * k)), ty + r * math.sin(math.radians(45 + 90 * k)), z) for k in range(4)]
                        for r, z in ((1.3, 0.0), (0.8, zd))], MT["hull"], g)
    loft("TowerCabin", [[P(tx + r * math.cos(math.radians(45 + 90 * k)), ty + r * math.sin(math.radians(45 + 90 * k)), z) for k in range(4)]
                        for r, z in ((1.0, zd), (1.4, zd + 1.3))], MT["blood"], g)
    loft("TowerRoof", [[P(tx + r * math.cos(math.radians(45 + 90 * k)), ty + r * math.sin(math.radians(45 + 90 * k)), z) for k in range(4)]
                       for r, z in ((1.5, zd + 1.3), (0.05, zd + 2.6))], MT["hull"], g)
    for k in range(4):
        a3 = math.radians(45 + 90 * k)
        p = P(tx + 1.45 * math.cos(a3), ty + 1.45 * math.sin(a3), zd + 1.3)
        K.strut(f"TowerSpike{k}", p, p + P(math.cos(a3), math.sin(a3), 0.6) * 0.8, 0.07, MT["hull"], g, 5)
        bx(f"TowerSlit{k}", (0.6, 0.05, 0.18), P(tx + 1.2 * math.cos(math.radians(90 * k)), ty + 1.2 * math.sin(math.radians(90 * k)), zd + 0.85),
           MT["redglow"], g, rot=(0, 0, math.radians(90 * k) + math.pi / 2)).visible_shadow = False
    sphere("TowerBeacon", 0.12, (tx, ty, zd + 2.7), MT["beacon"], g, 8)


# ---------------------------------------------------------------- inside cutaway (mockup only)
def interior(ox):
    """Every house cut at 1.9 m, drawn beside the model (Mk III's upper storey beside that), with the corridors' floors.
    F: two slab beds, a long table with benches, a hearth, a blade wall, a washroom in the prow; B, C, D: slab beds
    (C and D two-tier); G: grow beds; H: the feast table and a great hearth. Returns where crew figures stand."""
    K.mat("int_wall", "IntWallKlingon", (0.2, 0.18, 0.17), 0.4, 0.6, cull=False)
    K.mat("int_floor", "IntFloorKlingon", (0.14, 0.12, 0.11), 0.2, 0.8)
    root = empty("prefab_habitat_klingon_interior", P(ox, 0, 0))
    hc = 1.9
    people = []

    def room(h, g, inset=0.15):
        zf = h.floor
        ring = h.outline(0, inset)
        loft(f"Int{h.name}Floor", [[P(p.x, p.y, zf - 0.05) for p in ring], [P(p.x, p.y, zf) for p in ring]], MT["int_floor"], g)
        for k in range(6):
            a, b = ring[k], ring[(k + 1) % 6]
            d = b - a
            u = d.normalized()
            side = -1 if k == 1 else (1 if k == 4 else 0)
            gaps = [dx for s, dx in h.doors if s == side]
            cuts = [(0.0, d.length)]
            for dx in gaps:   # the door's local x, measured along this wall from a
                t0 = abs(dx - a.x) if side else 0
                cuts = [(s0, s1) for s0, s1 in [(c0, min(c1, t0 - 0.6)) for c0, c1 in cuts] + [(max(c0, t0 + 0.6), c1) for c0, c1 in cuts] if s1 - s0 > 0.05]
            for j, (s0, s1) in enumerate(cuts):
                c = a + u * ((s0 + s1) / 2)
                K.obox(f"Int{h.name}Wall{k}{j}", (0.1, s1 - s0, hc), c + P(0, 0, zf + hc / 2), u, MT["int_wall"], g, up=P(0, 0, 1))

    def slab(name, g, x, y, zf, two=False):
        bx(name, (1.95, 0.85, 0.45), P(x, y, zf + 0.225), MT["stone"], g, 0.02)
        bx(f"{name}Fur", (1.8, 0.8, 0.08), P(x, y, zf + 0.49), MT["fur"], g, 0.03)
        if two:
            bx(f"{name}Upper", (1.95, 0.85, 0.1), P(x, y, zf + 1.3), MT["stone"], g, 0.01)
            bx(f"{name}UpperFur", (1.8, 0.8, 0.08), P(x, y, zf + 1.39), MT["fur"], g, 0.03)
            for s in (-1, 1):
                bx(f"{name}Post{s}", (0.08, 0.08, 1.35), P(x + s * 0.93, y - 0.38, zf + 0.675), MT["hull"], g)

    def world(h, lx, ly):
        wx, wy = h.to_world(lx, ly)
        return (ox + wx, wy, h.floor)

    for h in HOUSES:
        if h.name == "U":
            continue
        g = frame(h, root, "Int")
        room(h, g)
        zf, yb, yfr = h.floor, h.W / 2 - 0.15 - 0.55, -(h.W / 2 - 0.15 - 0.55)
        if h.name == "F":
            xs = (-1.7, 0.5) if MARK == 0 else (-2.1, 2.1)
            for k, x in enumerate(xs):
                slab(f"IntFBed{k}", g, x, yb, zf)
            bx("IntTable", (2.2, 0.8, 0.08), P(-0.6, -0.4, zf + 0.75), MT["bronze"], g, 0.01)
            bx("IntTableBase", (1.6, 0.3, 0.72), P(-0.6, -0.4, zf + 0.36), MT["hull"], g)
            for k, dy in enumerate((-0.75, 0.55)):
                bx(f"IntBench{k}", (2.0, 0.3, 0.45), P(-0.6, -0.4 + dy, zf + 0.225), MT["panel"], g, 0.01)
            K.lathe("IntHearth", [(0, 0.0), (0.3, 0.0), (0.45, 0.25), (0.4, 0.3), (0, 0.3)], MT["bronze"], g, (2.4, -0.2, zf), segs=12)
            zcyl("IntHearthFire", 0.22, zf + 0.28, zf + 0.8, MT["fire"], g, xy=(2.4, -0.2), segs=9, radius2=0.02)
            bx("IntBladeWall", (1.4, 0.06, 1.0), P(2.4 if MARK == 0 else 2.1, h.W / 2 - 0.23, zf + 1.3), MT["hull"], g)
            bx("IntWashroom", (0.9, 1.2, hc), P(-3.3, 0, zf + hc / 2), MT["int_wall"], g)
            if MARK >= 3:   # the ladder up to the upper storey
                K.ladder("IntUpLadder", P(1.0, -0.6, zf), F.zw, (0, -1), g, cage=False, width=0.4)
            people += [("engineer", world(h, 1.0, -1.3), 30), ("security", world(h, 1.6, 0.4), 200)]
        elif h.name in ("B", "C", "D"):
            two = h.name in ("C", "D")
            beds = {"B": 2 if MARK == 1 else 4, "C": 6, "D": 8}[h.name]   # B single slabs; C, D two-tier at the back
            back = [x for x in (-2.2, 0.0, 2.2) if not h.door_at(1, x)]
            if h.name == "B" and MARK == 1:
                back = [-2.2, 2.2]
            front = [x for x in (-2.2, 2.2) if not h.door_at(-1, x)]
            for k, x in enumerate(back):
                if beds <= 0:
                    break
                slab(f"Int{h.name}Bed{k}", g, x, yb, zf, two)
                beds -= 2 if two else 1
            for k, x in enumerate(front):
                if beds <= 0:
                    break
                slab(f"Int{h.name}FrontBed{k}", g, x, yfr, zf, False)
                beds -= 1
            people.append(("security", world(h, 0.6, 0.0), 90))
        elif h.name == "G":
            for j, (y, x0, x1) in enumerate(G_BEDS(h)):
                bx(f"IntGBed{j}", (x1 - x0, 0.7, 0.45), P((x0 + x1) / 2, y, zf + 0.225), MT["hull"], g, 0.02)
                m = max(2, int((x1 - x0) / 0.55))
                for i in range(m):
                    sphere(f"IntGPlant{j}{i}", 0.16, (x0 + 0.3 + i * (x1 - x0 - 0.6) / (m - 1), y, zf + 0.58), MT["plant"], g, 6)
            people.append(("science", world(h, 0.0, 0.0), 0))
        elif h.name == "H":
            for t_, x in enumerate((-2.0, 2.0)):   # two feast tables either side of the door-to-door path
                bx(f"IntFeastTable{t_}", (2.2, 1.1, 0.08), P(x, 0, zf + 0.75), MT["bronze"], g, 0.01)
                bx(f"IntFeastBase{t_}", (1.6, 0.4, 0.72), P(x, 0, zf + 0.36), MT["hull"], g)
                for k, dy in enumerate((-0.85, 0.85)):
                    bx(f"IntFeastBench{t_}{k}", (2.1, 0.35, 0.45), P(x, dy, zf + 0.225), MT["panel"], g, 0.01)
            K.lathe("IntGreatHearth", [(0, 0.0), (0.5, 0.0), (0.7, 0.35), (0.65, 0.4), (0, 0.4)], MT["bronze"], g, (-4.0, 0, zf), segs=14)
            zcyl("IntGreatFire", 0.35, zf + 0.35, zf + 1.1, MT["fire"], g, xy=(-4.0, 0), segs=9, radius2=0.03)
            people += [("engineer", world(h, -2.0, -1.3), 0), ("security", world(h, 2.0, 1.3), 180)]
    for name, (x0, y0), (x1, y1) in CORR:
        a, b = P(x0, y0, 0), P(x1, y1, 0)
        u = (b - a).normalized()
        K.obox(f"IntCorridor{name}", (1.2, (b - a).length + 0.6, 0.05), (a + b) / 2 + P(0, 0, DAIS - 0.025), u, MT["int_floor"], root)
    yw, y1 = CY - F.W / 2, CY - F.W / 2 - 1.6
    bx("IntPorchFloor", (2.0, yw + 0.4 - y1, 0.05), P(0, (yw + 0.4 + y1) / 2, DAIS - 0.025), MT["int_floor"], root)
    for s in (-1, 1):
        bx(f"IntPorchSide{s}", (0.08, yw + 0.4 - y1, hc), P(s * 1.0, (yw + 0.4 + y1) / 2, DAIS + hc / 2), MT["int_wall"], root)
        bx(f"IntPorchFront{s}", (0.45, 0.08, hc), P(s * 0.75, y1 + 0.04, DAIS + hc / 2), MT["int_wall"], root)
    bx("IntPorchDoor", (1.0, 0.06, 1.85), P(0, y1 + 0.03, DAIS + 0.92), MT["panel"], root)
    if MARK >= 3:   # the upper storey, drawn beside (south of the porch) at ground level
        ud = House("U", (0.0, CY - 10.0), L=3.6, W=3.0, topw=2.2, prow=0.8, wall=2.2, floor=DAIS)
        g = frame(ud, root, "IntDrawn")
        room(ud, g)
        for k, x in enumerate((-0.95, 0.95)):   # four beds: two two-tier slabs along the back
            slab(f"IntUBed{k}", g, x, 0.55, DAIS, True)
        bx("IntUHole", (0.8, 0.8, 0.02), P(1.0, -0.6, DAIS + 0.01), MT["hull"], g)
        K.ladder("IntUpLadderTop", P(1.0, -0.6, DAIS - 0.6), DAIS, (0, -1), g, cage=False, width=0.4)
        people.append(("engineer", (ox + 0.0, CY - 10.0 + 0.0, DAIS), 0))
    return people


BUILDERS = [dais, houses, corridors, entry, yard, utilities, mast] + ([defence] if MARK >= 4 else [])
PIVOTS = {"Masts"}
SEPARATE = {"Beacon"}
EMPTIES = {"SparkPoint", "HabLight", "SignFront", "RoofSpot0", "RoofSpot1"} | {f"AddOnSpot{k}" for k in range(5)}
KEEP = PIVOTS | SEPARATE | EMPTIES | {f"Build{k}" for k in range(len(PIECES))}
SIGNS = {"SignFront": ("HOUSE 01", (0.85, 0.6, 0.3))}
PEOPLE = []   # filled by --interior: where reference crew figures stand


def crew(spots):
    """Reference crew figures at the cutaway's spots (skin tinted a darker Klingon tone)."""
    folder = os.path.join(K.REPO, "game", "models", "crew")
    hair = ["HairCurly", "HairSwept", "HairShort", "HairBun", "HairCrop"]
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
                p.inputs["Base Color"].default_value = (0.32, 0.18, 0.12, 1.0)


def main():
    if MARK not in range(6):
        sys.exit("--mark takes 0 (basic) to 5 (complex)")
    materials()
    root = K.assemble("prefab_habitat_klingon", PIECES, BUILDERS)
    night = [("NBrazier0", (1.0, 0.5, 0.2), 80, P(-2.2, CY - 5.0, 1.4)), ("NBrazier1", (1.0, 0.5, 0.2), 80, P(2.2, CY - 5.0, 1.4))]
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
    K.finish(root, KEEP, SEPARATE, "KlingonHabitatGrime", DAIS, shots=shots, night_lights=night, signs=SIGNS,
             extras=cutaway if CFG["preview"] and {"inside", "crew"} & set(CFG["shots"]) else None)
    if "--interior" in K.argv and not PEOPLE:   # mockup cutaway beside the model, never joined, baked or exported
        PEOPLE[:] = interior(IN_X)


main()
