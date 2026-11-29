"""Orion Prefab Habitat (`prefab_habitat_orion`), Dawn of Warp era. MOCKUP stage: marks 0 to 5.

The Orion counterpart of build_habitat.py: the same rooms, crew counts and supply numbers (Claude Doc "Habitat
Supplies & Marks"), in Orion shapes. A trader's hideout of low hexagonal modules in dark gunmetal with brass trim,
bermed in earth, joined face to face by buried cargo-container passages; the front module's entrance is a rust-red
container airlock under a maroon market awning (crates, barrels, a trade table, green lanterns); a water cistern, a
dark solar fan, a whip antenna and a hidden smuggler's hatch in the ground (the escape route).

Marks (beds 2 / 4 / 6 / 10 / 16 / 24, as the human habitat):
  0 Basic      the front module F.
  I Twin       + a back module B (bunks), a second cistern and solar fan.
  II Garden    + a glazed hex greenhouse G east of F; B gets a third bunk stack.
  III Stacked  + an upper storey U on F (a ledge with a rail round it, a ladder up inside), brass louvres over the
               window slits, a second lantern post.
  IV Hab block + a bazaar hall H (tent roof on a brass pole) west of F and a module C beyond it; riveted scrap
               armour on the walls; a spiked scrap palisade with a gate.
  V Complex    + a module D south of C; the hall's roof becomes a glazed atrium with trees; a blast-door housing on
               the entrance; an earth rampart outside the palisade; a crow's-nest watch tower.

Frame (building_kit.py): Blender +Z up, front toward -Y (= Godot +Z); 1 unit = 1 world unit.

Run:
  blender -b --factory-startup --python blender/build_habitat_orion.py -- --mark 0 --preview <dir> --shots hero,close,game,inside
"""
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import building_kit as K  # noqa: E402
from building_kit import MT, P, bx, zcyl, sphere, empty, bent_pipe, beam, cylinder, torus, railing  # noqa: E402
import bmesh  # noqa: E402
import bpy  # noqa: E402

MARK = int(K.arg("--mark", "0"))
CFG = K.setup("prefab_habitat_orion")
CFG["id"] = f"prefab_habitat_orion-mk{MARK}"

CY = 0.6                      # front module centre y
R0, R1 = 3.3, 3.05            # module hex corner radius at the foot and at the wall top (battered walls)
Z0, ZW, ZR = 0.15, 2.7, 3.5   # floor, wall top, roof apex
BERM_H = 1.2                  # berm height at the wall
AP = R0 * math.cos(math.radians(30))   # module apothem at the foot
GAP = 1.6                     # face-to-face gap a container passage spans
RG, RH = 2.6, 4.0             # greenhouse and hall corner radii
FRONT = 4                     # the side facing -Y (sides k: outward normal at 30 + 60 k degrees)


def nrm(k):
    th = math.radians(30 + 60 * k)
    return P(math.cos(th), math.sin(th), 0)


def ap(r):
    return r * math.cos(math.radians(30))


# ---------------------------------------------------------------- layout per mark
F = (0.0, CY)
MODS = {"F": (F, R0, "module")}
CORR = []                                       # (a, side of a, b, side of b): a container passage
if MARK >= 1:
    b = P(*F, 0) + nrm(1) * (2 * AP + GAP)
    MODS["B"] = ((b.x, b.y), R0, "module")
    CORR.append(("F", 1, "B", 4))
if MARK >= 2:
    gg = P(*F, 0) + nrm(5) * (AP + GAP + ap(RG))
    MODS["G"] = ((gg.x, gg.y), RG, "greenhouse")
    CORR.append(("F", 5, "G", 2))
if MARK >= 4:
    h = P(*F, 0) + nrm(3) * (AP + GAP + ap(RH))
    MODS["H"] = ((h.x, h.y), RH, "hall")
    c = h + nrm(2) * (ap(RH) + GAP + AP)
    MODS["C"] = ((c.x, c.y), R0, "module")
    CORR += [("F", 3, "H", 0), ("H", 2, "C", 5)]
if MARK >= 5:
    d = P(*MODS["C"][0], 0) + nrm(3) * (2 * AP + GAP)
    MODS["D"] = ((d.x, d.y), R0, "module")
    CORR.append(("C", 3, "D", 0))
DOORS = {m: {FRONT} if m == "F" else set() for m in MODS}   # sides with a door (no berm, no window)
for a_, ka, b_, kb in CORR:
    DOORS[a_].add(ka)
    DOORS[b_].add(kb)

XS = [c[0] + s * (r + 4.0) for c, r, _ in MODS.values() for s in (-1, 1)]
YS = [c[1] + s * (r + 4.0) for c, r, _ in MODS.values() for s in (-1, 1)] + [CY - 8.0]
BB = (min(XS), max(XS), min(YS), max(YS))       # everything, with a margin: fence, shots, inside offset
IN_X = BB[1] + 6.0 - BB[0]                      # the inside cutaway's offset: its west edge 6 m past the model's east
PIECES = ["Apron", "Modules", "Berms", "Entry", "Market", "Utilities", "Mast"] + (["Annex"] if MARK >= 2 else []) + \
         (["Defence"] if MARK >= 3 else [])


def materials():
    K.materials()
    for key, colour in (("hull", (0.2, 0.21, 0.22)), ("panel", (0.28, 0.29, 0.3)), ("accent", (0.72, 0.52, 0.22))):
        MT[key].node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (*colour, 1.0)
        MT[key]["colour"] = colour
    MT["hull"].node_tree.nodes["Principled BSDF"].inputs["Metallic"].default_value = 0.55
    K.mat("brass", "Brass", (0.72, 0.52, 0.22), 0.9, 0.3, textured=True)
    K.mat("rust", "ContainerRust", (0.42, 0.17, 0.09), 0.3, 0.6, textured=True)
    K.mat("earth", "Earth", (0.2, 0.15, 0.1), 0.0, 0.95, textured=True)
    K.mat("stone", "Flagstone", (0.3, 0.29, 0.27), 0.0, 0.85, textured=True)
    K.mat("cloth", "AwningCloth", (0.26, 0.05, 0.06), 0.0, 0.85, cull=False)
    K.mat("net", "CamoNet", (0.22, 0.25, 0.13), 0.0, 0.95, cull=False)
    K.mat("greenlamp", "GreenLamp", (0.1, 0.5, 0.2), 0.0, 0.4, emission=(0.25, 1.0, 0.45), strength=6.0)
    K.mat("solar", "Solar", (0.03, 0.05, 0.08), 0.6, 0.2, coat=1.0)
    K.mat("wood", "Crate", (0.4, 0.3, 0.18), 0.0, 0.8, textured=True)
    K.mat("scrap", "ScrapPlate", (0.3, 0.24, 0.2), 0.6, 0.6, textured=True)
    K.mat("plant", "Plant", (0.16, 0.42, 0.1), 0.0, 0.75)
    K.mat("soil", "Soil", (0.18, 0.12, 0.08), 0.0, 0.9)
    m = bpy.data.materials.new("OrionGlass")   # see-through glazing (not grimed)
    m.use_nodes = True
    p = m.node_tree.nodes["Principled BSDF"]
    p.inputs["Base Color"].default_value = (0.8, 0.95, 0.85, 1.0)
    p.inputs["Roughness"].default_value = 0.05
    p.inputs["Alpha"].default_value = 0.22
    m.use_backface_culling = False
    m.surface_render_method = "BLENDED"
    m["colour"] = (0.8, 0.95, 0.85)
    MT["glass"] = m


# ---------------------------------------------------------------- geometry helpers
def hexpt(k, r, z=0.0, c=F):
    a = math.radians(60 * k)
    return P(c[0] + r * math.cos(a), c[1] + r * math.sin(a), z)


def r_at(z, r0=R0, r1=R1):
    """A battered wall's corner radius at height z (from r0 at the floor to r1 at the wall top)."""
    return r0 + (r1 - r0) * (z - Z0) / (ZW - Z0)


def on_face(k, z, c=F, r0=R0, r1=R1, inset=0.0):
    """Centre of side k's wall face at height z, its outward normal and the yaw that turns local +Y onto it."""
    n = nrm(k)
    return P(c[0], c[1], z) + n * (ap(r_at(z, r0, r1)) - inset), n, math.radians(30 + 60 * k) - math.pi / 2


def hex_prism(name, r_bot, r_top, z0, z1, mat, g, c=F, caps=True):
    bm = bmesh.new()
    lo = [bm.verts.new(hexpt(k, r_bot, z0, c)) for k in range(6)]
    hi = [bm.verts.new(hexpt(k, r_top, z1, c)) for k in range(6)]
    for k in range(6):
        bm.faces.new((lo[k], lo[(k + 1) % 6], hi[(k + 1) % 6], hi[k]))
    if caps:
        bm.faces.new(list(reversed(lo)))
        bm.faces.new(hi)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return K.mesh_object(name, bm, mat, g)


def hex_pyramid(name, r, z0, z1, mat, g, c=F):
    bm = bmesh.new()
    base = [bm.verts.new(hexpt(k, r, z0, c)) for k in range(6)]
    apex = bm.verts.new(P(c[0], c[1], z1))
    for k in range(6):
        bm.faces.new((base[k], base[(k + 1) % 6], apex))
    bm.faces.new(list(reversed(base)))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return K.mesh_object(name, bm, mat, g)


def clear_of_modules(x, y, margin):
    return all(math.hypot(x - c[0], y - c[1]) > r + margin for c, r, _ in MODS.values())


# ---------------------------------------------------------------- builders
def apron(g):
    """Dark flagstone aprons round every module, a few rocks, the hidden smuggler's hatch, the add-on spots."""
    for i, (m, (c, r, kind)) in enumerate(MODS.items()):
        hex_prism(f"{m}Apron", r + 3.3, r + 3.2, 0.0, 0.06 + 0.002 * i, MT["stone"], g, c)
    rocks = [(-5.6, -2.6, 0.45), (5.9, -1.9, 0.35), (-2.4, 5.5, 0.5), (4.6, 4.6, 0.3), (-5.2, -3.4, 0.25), (6.8, 6.5, 0.4), (-6.5, 9.0, 0.35)]
    for k, (x, y, r) in enumerate((x, y, r) for x, y, r in rocks if clear_of_modules(x, y, 2.2)):
        K.rock(f"Rock{k}", r, (x, y, 0.06 + r * 0.3), g, k + 3, MT["stone"])
    hx, hy = (-4.75, -3.1) if clear_of_modules(-4.75, -3.1, 2.4) else (3.3, CY - 7.6)
    bx("SmugglerHatch", (0.9, 0.9, 0.04), P(hx, hy, 0.08), MT["rust"], g, 0.01)
    bx("SmugglerHatchRim", (1.02, 1.02, 0.02), P(hx, hy, 0.065), MT["dark"], g)
    torus("SmugglerRing", 0.1, 0.015, (hx, hy - 0.3, 0.11), MT["brass"], g, segs=12)
    spots = [(BB[0] + 1.0, BB[2] + 1.0), (BB[1] - 1.0, BB[2] + 1.0), (BB[0] + 1.0, BB[3] - 1.0), (BB[1] - 1.0, BB[3] - 1.0), (0.0, BB[3] - 0.5)]
    for k, (x, y) in enumerate(spots):
        K.point(f"AddOnSpot{k}", P(x, y, 0), g)


def modules(g):
    for m, (c, r, kind) in MODS.items():
        if kind == "module":
            module_at(g, m, c)
        elif kind == "hall":
            hall(g, m, c)
        elif kind == "greenhouse":
            greenhouse(g, m, c)
    for a_, ka, b_, kb in CORR:
        passage(g, a_, ka, b_)
    if MARK >= 3:
        upper(g)
    else:
        roof_top(g, F, ZR)


def module_at(g, m, c):
    """A hex module: foundation slab, battered gunmetal walls, brass band, a shallow hex roof (F's in Mk III is a
    flat ledge under the upper storey), brass ridges, green window slits on its free sides; Mk IV adds riveted scrap
    plates; camouflage net over F's back before Mk III."""
    hex_prism(f"{m}Foundation", R0 + 0.15, R0 + 0.15, 0.06, Z0, MT["concrete"], g, c)
    hex_prism(f"{m}Walls", R0, R1, Z0, ZW, MT["hull"], g, c)
    hex_prism(f"{m}BrassBand", R1 + 0.04, R1 + 0.04, ZW - 0.14, ZW + 0.02, MT["brass"], g, c)
    if m == "F" and MARK >= 3:
        hex_prism("FLedge", R1 + 0.25, R1 + 0.25, ZW, ZW + 0.1, MT["panel"], g, c)
    else:
        hex_pyramid(f"{m}Roof", R1 + 0.25, ZW, ZR, MT["panel"], g, c)
        for k in range(6):
            beam(f"{m}RoofRidge{k}", hexpt(k, R1 + 0.25, ZW + 0.03, c), P(c[0], c[1], ZR + 0.03), 0.08, MT["brass"], g)
        if m != "F":
            hex_prism(f"{m}RoofVent", 0.35, 0.3, ZR - 0.3, ZR + 0.3, MT["dark"], g, c)
    free = [k for k in range(6) if k not in DOORS[m]]
    for k in free:
        if k == 0 and m in ("F", "B") or m == "F" and k == 1:
            continue                    # the cistern pipes (F, B) and F's net / vent stack
        cc, n, yaw = on_face(k, 1.7, c, inset=0.03)
        bx(f"{m}WindowFrame{k}", (1.55, 0.08, 0.38), cc, MT["brass"], g, 0.01, rot=(0, 0, yaw))
        bx(f"{m}Window{k}", (1.4, 0.06, 0.24), cc + n * 0.03, MT["greenlamp"], g, rot=(0, 0, yaw)).visible_shadow = False
        if MARK >= 3:   # brass louvres over the slit
            for j in range(3):
                bx(f"{m}Louvre{k}{j}", (1.5, 0.05, 0.03), cc + n * 0.1 + P(0, 0, -0.08 + j * 0.08), MT["brass"], g, rot=(math.radians(35), 0, yaw))
        if MARK >= 4:   # riveted scrap plates on the wall either side of the slit, above the berm
            for j, s in enumerate((-1, 1)):
                t = P(-n.y, n.x, 0)
                pc, _, _ = on_face(k, 2.0, c, inset=-0.02)
                bx(f"{m}Scrap{k}{j}", (0.55, 0.04, 0.9), pc + t * s * 1.05, MT["scrap"], g, 0.01, rot=(0, 0, yaw))
    if m == "F" and MARK < 3:
        net(g)


def roof_top(g, c, z_apex):
    """The top of the hideout: a hex chimney lantern with green slits, its brass cap, the roof spots."""
    hex_prism("Chimney", 0.45, 0.42, z_apex - 0.4, z_apex + 0.45, MT["dark"], g, c)
    hex_prism("ChimneyCap", 0.6, 0.3, z_apex + 0.45, z_apex + 0.65, MT["brass"], g, c)
    for k in range(6):
        th = math.radians(30 + 60 * k)
        bx(f"ChimneySlit{k}", (0.32, 0.03, 0.1), P(c[0] + 0.39 * math.cos(th), c[1] + 0.39 * math.sin(th), z_apex + 0.25), MT["greenlamp"], g,
           rot=(0, 0, th - math.pi / 2)).visible_shadow = False
    K.point("RoofSpot0", P(c[0] - 0.9, c[1] - 0.6, z_apex - 0.25), g)
    K.point("RoofSpot1", P(c[0] + 0.9, c[1] - 0.6, z_apex - 0.25), g)
    K.point("SparkPoint", P(c[0], c[1], z_apex + 0.7), g)
    ROOF_TOP[:] = [c, z_apex]


ROOF_TOP = [F, ZR]
ZU, ZUW, ZUR, RU = ZW + 0.1, ZW + 2.3, ZW + 3.0, 2.4   # Mk III upper storey: floor, wall top, apex, corner radius


def upper(g):
    """Mk III: an upper storey on F: smaller battered hex walls on F's ledge, green slits with louvres, a brass band,
    its own roof and the chimney; a rail round the ledge."""
    hex_prism("UWalls", RU, RU - 0.15, ZU, ZUW, MT["hull"], g, F)
    hex_prism("UBrassBand", RU - 0.11, RU - 0.11, ZUW - 0.12, ZUW + 0.02, MT["brass"], g, F)
    hex_pyramid("URoof", RU + 0.15, ZUW, ZUR, MT["panel"], g, F)
    for k in range(6):
        beam(f"URoofRidge{k}", hexpt(k, RU + 0.15, ZUW + 0.03), P(F[0], F[1], ZUR + 0.03), 0.07, MT["brass"], g)
        if k == 1:
            continue
        n, yaw = nrm(k), math.radians(30 + 60 * k) - math.pi / 2
        cc = P(F[0], F[1], ZU + 1.2) + n * (ap(RU - 0.15 * 1.2 / 2.2) - 0.03)
        bx(f"UWindowFrame{k}", (1.2, 0.08, 0.34), cc, MT["brass"], g, 0.01, rot=(0, 0, yaw))
        bx(f"UWindow{k}", (1.05, 0.06, 0.2), cc + n * 0.03, MT["greenlamp"], g, rot=(0, 0, yaw)).visible_shadow = False
        for j in range(3):
            bx(f"ULouvre{k}{j}", (1.15, 0.05, 0.03), cc + n * 0.1 + P(0, 0, -0.07 + j * 0.07), MT["brass"], g, rot=(math.radians(35), 0, yaw))
    railing("LedgeRail", [hexpt(k, R1 + 0.12) for k in range(6)], ZW + 0.1, g, h=0.9, post=0.9, closed=True)
    roof_top(g, F, ZUR)


def hall(g, m, c):
    """Mk IV: the bazaar hall: battered corrugated scrap walls, a brass band, a cloth tent roof on a brass centre pole
    with a valance (Mk V: a glazed atrium roof with trees); its free sides carry slits like the modules."""
    hex_prism(f"{m}Foundation", RH + 0.15, RH + 0.15, 0.06, Z0, MT["concrete"], g, c)
    hex_prism(f"{m}Walls", RH, RH - 0.2, Z0, ZW, MT["rust"], g, c, caps=False)   # open-topped: the atrium shows in
    for k in range(6):
        if k in DOORS[m]:
            continue
        for j in range(7):
            t = (j - 3) / 3.5
            cc, n, yaw = on_face(k, (Z0 + ZW) / 2 + 0.3, c, RH, RH - 0.2, inset=-0.02)
            tg = P(-n.y, n.x, 0)
            bx(f"{m}Rib{k}{j}", (0.06, 0.05, 1.5), cc + tg * t * 1.8, MT["rust"], g, rot=(0, 0, yaw))
    hex_prism(f"{m}BrassBand", RH - 0.16, RH - 0.16, ZW - 0.14, ZW + 0.02, MT["brass"], g, c, caps=False)
    apex = ZW + 1.9
    if MARK >= 5:   # glazed atrium roof, a brass frame, trees in planters
        hex_pyramid(f"{m}Atrium", RH + 0.1, ZW, apex, MT["glass"], g, c).visible_shadow = False
        for k, (dx, dy) in enumerate(((-1.2, -0.8), (1.1, -0.5), (0.0, 1.4))):
            x, y = c[0] + dx, c[1] + dy
            zcyl(f"{m}Planter{k}", 0.45, Z0, Z0 + 0.4, MT["brass"], g, xy=(x, y), segs=14)
            zcyl(f"{m}Trunk{k}", 0.07, Z0 + 0.4, Z0 + 1.6, MT["soil"], g, xy=(x, y), segs=8)
            sphere(f"{m}Tree{k}", 0.6, (x, y, Z0 + 2.0), MT["plant"], g, 12)
    else:
        hex_pyramid(f"{m}Tent", RH + 0.4, ZW - 0.1, apex, MT["cloth"], g, c)
        for k in (k for k in range(6) if k not in DOORS[m]):   # valance (not over the passages)
            a_, b_ = hexpt(k, RH + 0.4, ZW - 0.1, c), hexpt(k + 1, RH + 0.4, ZW - 0.1, c)
            K.obox(f"{m}Valance{k}", (0.02, (b_ - a_).length, 0.25), (a_ + b_) / 2 - P(0, 0, 0.12), b_ - a_, MT["cloth"], g)
    for k in range(6):
        beam(f"{m}Ridge{k}", hexpt(k, RH + (0.1 if MARK >= 5 else 0.4), ZW + (0.0 if MARK >= 5 else -0.08), c), P(c[0], c[1], apex + 0.02), 0.07, MT["brass"], g)
    zcyl(f"{m}Pole", 0.08, apex - 0.3, apex + 0.9, MT["brass"], g, xy=c, segs=10)
    sphere(f"{m}Finial", 0.14, (c[0], c[1], apex + 0.95), MT["brass"], g, 10)


def greenhouse(g, m, c):
    """Mk II: a glazed hex greenhouse on a stone curb at floor height, a brass frame, grow beds, a recycler."""
    hex_prism(f"{m}Curb", RG + 0.1, RG + 0.1, 0.06, Z0, MT["stone"], g, c)
    hex_prism(f"{m}Glass", RG, RG, Z0, Z0 + 2.2, MT["glass"], g, c, caps=False).visible_shadow = False
    hex_pyramid(f"{m}GlassRoof", RG, Z0 + 2.2, Z0 + 3.1, MT["glass"], g, c).visible_shadow = False
    for k in range(6):
        p0 = hexpt(k, RG, Z0, c)
        zcyl(f"{m}Post{k}", 0.05, Z0, Z0 + 2.2, MT["brass"], g, xy=(p0.x, p0.y), segs=6)
        beam(f"{m}Eave{k}", hexpt(k, RG, Z0 + 2.2, c), hexpt(k + 1, RG, Z0 + 2.2, c), 0.06, MT["brass"], g)
        beam(f"{m}Hip{k}", hexpt(k, RG, Z0 + 2.2, c), P(c[0], c[1], Z0 + 3.1), 0.05, MT["brass"], g)
    for j, dy in enumerate((-0.75, 0.75)):
        y = c[1] + dy
        bx(f"{m}Bed{j}", (2.6, 0.6, 0.45), P(c[0] + 0.25, y, Z0 + 0.225), MT["dark"], g, 0.02)
        bx(f"{m}Soil{j}", (2.5, 0.52, 0.02), P(c[0] + 0.25, y, Z0 + 0.46), MT["soil"], g)
        for i in range(8):
            sphere(f"{m}Plant{j}{i}", 0.14, (c[0] - 0.8 + i * 0.3, y, Z0 + 0.55), MT["plant"], g, 6)
    zcyl(f"{m}Recycler", 0.28, Z0, Z0 + 1.2, MT["brass"], g, xy=(c[0] + 1.4, c[1] + 0.0), segs=12)


def passage(g, a_, ka, b_):
    """A buried container passage between two module faces: a rust-red container, corrugated, with earth heaped on
    its roof and down its sides."""
    ca, ra, _ = MODS[a_]
    n = nrm(ka)
    s0 = P(ca[0], ca[1], 0) + n * (ap(ra) - 0.3)
    s1 = s0 + n * (GAP + 0.6)
    mid = (s0 + s1) / 2
    K.obox(f"Passage{a_}{b_}", (2.0, (s1 - s0).length, 2.3), mid + P(0, 0, 0.06 + 1.15), n, MT["rust"], g)
    t = P(-n.y, n.x, 0)
    for s in (-1, 1):   # earth heaped against its sides, up over the edges of its roof
        bm = bmesh.new()
        prof = [(1.0, 0.06), (1.0, 2.0), (1.9, 0.06)]
        ends = [[bm.verts.new(q + t * s * o + P(0, 0, z)) for o, z in prof] for q in (s0 + n * 0.3, s1 - n * 0.3)]
        bm.faces.new((ends[0][0], ends[0][1], ends[0][2]))
        bm.faces.new((ends[1][2], ends[1][1], ends[1][0]))
        for i in range(3):
            j = (i + 1) % 3
            bm.faces.new((ends[0][i], ends[1][i], ends[1][j], ends[0][j]))
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        K.mesh_object(f"PassageBerm{a_}{b_}{s}", bm, MT["earth"], g)
    K.obox(f"PassageSod{a_}{b_}", (2.1, GAP - 0.1, 0.12), mid + P(0, 0, 0.06 + 2.36), n, MT["earth"], g)


def net(g):
    """Camouflage netting draped over the back of F's roof and down onto the berm."""
    nx, ny = 18, 12
    bm = bmesh.new()
    vs = []
    for j in range(ny + 1):
        row = []
        for i in range(nx + 1):
            x, y = -1.7 + 3.4 * i / nx, CY + 0.8 + (3.8 if MARK == 0 else 2.0) * j / ny
            k = math.sin(i * 12.9898 + j * 78.233) * 43758.5453
            row.append(bm.verts.new((x, y, ground_height(x, y) + 0.12 + 0.08 * (k - math.floor(k)))))
        vs.append(row)
    for j in range(ny):
        for i in range(nx):
            bm.faces.new((vs[j][i], vs[j][i + 1], vs[j + 1][i + 1], vs[j + 1][i]))
    K.mesh_object("CamoNet", bm, MT["net"], g, smooth=True)


def ground_height(x, y):
    d = max(x * math.cos(math.radians(30 + 60 * k)) + (y - CY) * math.sin(math.radians(30 + 60 * k)) for k in range(6)) / math.cos(math.radians(30))
    if d <= R1 + 0.25:
        return ZW + (ZR - ZW) * (1 - d / (R1 + 0.25))
    return max(0.06, BERM_H * (1 - (d - 3.18) / (R0 + 1.7 - 3.18)))


def berms(g):
    """Earth banked against every module's and the hall's free walls, sloping down to the apron (open at doors)."""
    for m, (c, r, kind) in MODS.items():
        if kind == "greenhouse":
            continue
        ri, ro = r - 0.12, r + 1.7
        bm = bmesh.new()
        inner = [bm.verts.new(hexpt(k, ri, BERM_H, c)) for k in range(6)]
        outer = [bm.verts.new(hexpt(k, ro, 0.06, c)) for k in range(6)]
        foot = [bm.verts.new(hexpt(k, ri, 0.06, c)) for k in range(6)]
        for k in range(6):
            if k not in DOORS[m]:
                k1 = (k + 1) % 6
                bm.faces.new((inner[k], outer[k], outer[k1], inner[k1]))
            if (k in DOORS[m]) != (((k - 1) % 6) in DOORS[m]):   # corner k ends a gap: cap the berm there
                bm.faces.new((inner[k], foot[k], outer[k]))
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        K.mesh_object(f"{m}Berm", bm, MT["earth"], g)


def entry(g):
    """F's airlock: a rust-red container on the front face, corrugated, a dark door in a brass frame, a green lamp,
    the sign; Mk V: a blast-door housing on its roof with guide channels down the door's sides."""
    y0, y1, w, h = CY - 2.72, CY - 5.15, 2.0, 2.3
    yc = (y0 + y1) / 2
    bx("Container", (w, y0 - y1, h), P(0, yc, 0.06 + h / 2), MT["rust"], g, 0.03)
    for s in (-1, 1):
        for j in range(9):
            y = y1 + 0.2 + j * (y0 - y1 - 0.4) / 8
            bx(f"ContainerRib{s}{j}", (0.05, 0.1, h - 0.2), P(s * (w / 2 + 0.02), y, 0.06 + h / 2), MT["rust"], g)
    for k, z in enumerate((0.06 + 0.06, 0.06 + h - 0.06)):
        bx(f"ContainerRail{k}", (w + 0.08, y0 - y1 + 0.02, 0.12), P(0, yc, z), MT["dark"], g)
    yf = y1 - 0.01
    bx("DoorFrame", (1.15, 0.06, 2.0), P(0, yf, 0.06 + 1.05), MT["brass"], g, 0.01)
    bx("Door", (0.95, 0.06, 1.85), P(0, yf - 0.02, 0.06 + 1.0), MT["dark"], g, 0.01)
    bx("DoorSlit", (0.5, 0.03, 0.08), P(0, yf - 0.06, 0.06 + 1.6), MT["greenlamp"], g).visible_shadow = False
    bx("DoorHandle", (0.05, 0.05, 0.4), P(0.33, yf - 0.07, 0.06 + 1.0), MT["brass"], g)
    sphere("DoorLamp", 0.09, (0, yf - 0.12, 0.06 + 2.15), MT["greenlamp"], g, 8).visible_shadow = False
    K.marker("SignFront", P(0, yf - 0.04, 0.06 + h - 0.12), (math.radians(90), 0, 0), 1.4, 0.14, g)
    K.point("HabLight", P(0, yf - 1.2, 2.3), g)
    bx("DoorStep", (1.3, 0.5, 0.1), P(0, yf - 0.25, 0.11), MT["stone"], g, 0.01)
    if MARK >= 5:
        bx("BlastHousing", (1.8, 0.45, 0.4), P(0, y1 + 0.15, 0.06 + h + 0.2), MT["dark"], g, 0.03)
        K.stripes("BlastStripes", P(-0.85, y1 - 0.06), P(0.85, y1 - 0.06), 0.14, 0.06 + h + 0.405, g)
        for s in (-1, 1):
            bx(f"BlastChannel{s}", (0.07, 0.07, h - 0.1), P(s * 0.67, yf - 0.035, 0.06 + (h - 0.1) / 2), MT["dark"], g)


def market(g):
    """The trader's stall in front of F's door: a sagging maroon awning on brass-tipped poles, crates, barrels, a
    trade table with goods, green lanterns; the path to the door stays clear (x within 0.6)."""
    xa, ya0, ya1 = 1.75, CY - 5.25, CY - 7.1
    for k, (x, y) in enumerate(((-xa, ya0), (xa, ya0), (-xa, ya1), (xa, ya1))):
        top = 2.45 if y == ya0 else 2.2
        zcyl(f"AwningPole{k}", 0.04, 0.06, top, MT["dark"], g, xy=(x, y), segs=8)
        sphere(f"AwningFinial{k}", 0.07, (x, y, top + 0.04), MT["brass"], g, 8)
    nx, ny = 10, 6
    bm = bmesh.new()
    vs = [[bm.verts.new((-xa + 2 * xa * i / nx, ya0 + (ya1 - ya0) * j / ny,
                         2.45 - 0.25 * j / ny - 0.18 * math.sin(math.pi * i / nx) * math.sin(math.pi * max(j, 0.4) / ny)))
           for i in range(nx + 1)] for j in range(ny + 1)]
    for j in range(ny):
        for i in range(nx):
            bm.faces.new((vs[j][i], vs[j][i + 1], vs[j + 1][i + 1], vs[j + 1][i]))
    K.mesh_object("Awning", bm, MT["cloth"], g, smooth=True)
    for i in range(nx):
        x = -xa + 2 * xa * (i + 0.5) / nx
        bx(f"Valance{i}", (2 * xa / nx - 0.02, 0.02, 0.18), P(x, ya1, 2.1), MT["cloth"], g)
    for k, (x, y) in enumerate(((-xa, ya1), (xa, ya1))):
        K.strut(f"LanternChain{k}", P(x * 0.9, y + 0.05, 2.1), P(x * 0.9, y + 0.05, 1.75), 0.006, MT["cable"], g, 4)
        hex_prism(f"Lantern{k}", 0.09, 0.07, 1.55, 1.75, MT["greenlamp"], g, c=(x * 0.9, y + 0.05))
    for k, (x, y, s, yaw) in enumerate(((-1.35, ya0 - 0.45, 0.6, 8), (-1.3, ya0 - 1.05, 0.5, -12), (-1.35, ya0 - 0.45, 0.42, 30))):
        z = 0.06 + s / 2 + (0.6 if k == 2 else 0)
        bx(f"Crate{k}", (s, s, s), P(x, y, z), MT["wood"], g, 0.02, rot=(0, 0, math.radians(yaw)))
    for k, (x, y) in enumerate(((-1.45, ya1 + 0.2), (-0.95, ya1 + 0.15))):
        zcyl(f"Barrel{k}", 0.24, 0.06, 0.95, MT["rust"], g, xy=(x, y), segs=14)
        for j, z in enumerate((0.3, 0.72)):
            K.band(f"BarrelHoop{k}{j}", 0.245, z, z + 0.04, MT["brass"], g, xy=(x, y), segs=14)
    bx("TradeTable", (0.9, 1.4, 0.06), P(1.25, (ya0 + ya1) / 2, 0.82), MT["wood"], g, 0.01)
    for k, (dx, dy) in enumerate(((-0.35, -0.6), (0.35, -0.6), (-0.35, 0.6), (0.35, 0.6))):
        zcyl(f"TradeTableLeg{k}", 0.025, 0.06, 0.79, MT["dark"], g, xy=(1.25 + dx, (ya0 + ya1) / 2 + dy), segs=6)
    for k, (dx, dy, sz, m) in enumerate(((-0.2, -0.4, 0.22, "brass"), (0.15, -0.1, 0.16, "greenlamp"), (-0.15, 0.25, 0.2, "valve"), (0.2, 0.45, 0.14, "wood"))):
        bx(f"Goods{k}", (sz, sz, sz * 0.8), P(1.25 + dx, (ya0 + ya1) / 2 + dy, 0.85 + sz * 0.4), MT[m], g, 0.01)


def cistern(g, name, c, k_face):
    """A banded water cistern outside side k_face of module c, its pipe over the berm into the wall."""
    n = nrm(k_face)
    t = P(-n.y, n.x, 0)
    tc = P(c[0], c[1], 0) + n * 5.7
    zcyl(name, 0.7, 0.06, 2.2, MT["hull"], g, xy=(tc.x, tc.y), segs=18, bev=0.06)
    for j, z in enumerate((0.5, 1.2, 1.9)):
        K.band(f"{name}Band{j}", 0.71, z, z + 0.08, MT["brass"], g, xy=(tc.x, tc.y), segs=18)
    zcyl(f"{name}Cap", 0.3, 2.2, 2.35, MT["brass"], g, xy=(tc.x, tc.y), segs=12)
    cc, nn, _ = on_face(k_face, 1.6, c)
    bent_pipe(f"{name}Pipe", [tc - n * 0.69 + t * 0.6 + P(0, 0, 1.6), P(cc.x, cc.y, 1.6) + t * 0.6 + nn * 0.02], 0.06, MT["brass"], g, segs=10)


def solar_fan(g, name, c, k_dir):
    n = nrm(k_dir)
    fc = P(c[0], c[1], 0) + n * 5.8
    zcyl(f"{name}Pole", 0.08, 0.06, 2.6, MT["dark"], g, xy=(fc.x, fc.y), segs=8)
    zcyl(f"{name}Hub", 0.18, 2.5, 2.7, MT["brass"], g, xy=(fc.x, fc.y), segs=12)
    for k in range(6):
        a_ = math.radians(60 * k)
        u = P(math.cos(a_), math.sin(a_), 0)
        K.obox(f"{name}Petal{k}", (0.55, 1.2, 0.04), P(fc.x, fc.y, 2.6) + u * 0.75 + P(0, 0, 0.18), u + P(0, 0, 0.35), MT["solar"], g, up=P(0, 0, 1))
    bx(f"{name}Junction", (0.3, 0.2, 0.4), P(fc.x + 0.25, fc.y - 0.2, 0.26), MT["brass"], g, 0.02)


def utilities(g):
    """Cisterns and solar fans (one per bunk module behind), F's vent stack."""
    cistern(g, "Cistern", F, 0)
    solar_fan(g, "Solar", F, 2)
    if MARK >= 1:
        cistern(g, "Cistern2", MODS["B"][0], 0)
        solar_fan(g, "Solar2", MODS["B"][0], 2)
    cc, n, _ = on_face(1, 2.2)
    if MARK < 3:
        zcyl("VentStack", 0.12, ZW - 0.2, ZW + 0.55, MT["dark"], g, xy=(cc.x - n.x * 0.5, cc.y - n.y * 0.5), segs=10)


def mast(g):
    """A whip antenna and a small brass dish on the chimney (the pivot the game may turn), and the beacon."""
    c, z = ROOF_TOP
    piv = empty("Masts", P(c[0], c[1], z + 0.65), g)
    zcyl("Whip", 0.015, 0, 2.2, MT["cable"], piv, xy=(0.2, 0), segs=5)
    beam("DishArm", P(0, 0, 0.3), P(-0.45, 0, 0.45), 0.04, MT["dark"], piv)
    d = K.lathe("Dish", [(0, 0.0), (0.15, 0.02), (0.3, 0.07), (0.38, 0.15), (0.39, 0.15), (0.3, 0.05), (0.15, 0.0), (0, -0.02)], MT["brass"], piv,
                (-0.5, 0, 0.5), segs=16)
    d.rotation_euler = (math.radians(60), 0, math.radians(150))
    sphere("Beacon", 0.07, P(c[0] + 0.2, c[1], z + 0.65 + 2.25), MT["beacon"], g, 10)


def annex(g):
    """Mk II+: (nothing outside the modules yet: the greenhouse is built with the modules) a dust still on the
    second cistern, so the piece has content."""
    tc = P(*MODS["B"][0], 0) + nrm(0) * 5.7
    zcyl("DustStill", 0.25, 2.35, 2.9, MT["brass"], g, xy=(tc.x + 0.25, tc.y), segs=10)


def defence(g):
    """Mk III: a second lantern post; Mk IV: a spiked scrap palisade with a gate in front of the market; Mk V: an
    earth rampart outside it and a crow's-nest watch tower."""
    lx, ly = (2.3, CY - 7.9) if MARK >= 4 else (3.4, CY - 6.9)   # clear of the hall's berm from Mk IV
    for k, (x, y) in enumerate(((-lx, ly), (lx, ly))):
        zcyl(f"LanternPost{k}", 0.06, 0.06, 2.8, MT["dark"], g, xy=(x, y), segs=8)
        beam(f"LanternArm{k}", P(x, y, 2.7), P(x * 0.85, y, 2.7), 0.04, MT["brass"], g)
        hex_prism(f"PostLantern{k}", 0.11, 0.09, 2.35, 2.62, MT["greenlamp"], g, c=(x * 0.85, y))
    if MARK < 4:
        return
    x0, x1, y0, y1 = BB
    gate = 2.6
    pts = [(-gate, y0), (x0, y0), (x0, y1), (x1, y1), (x1, y0), (gate, y0)]
    k = 0
    for (ax_, ay_), (bx_, by_) in zip(pts, pts[1:]):
        a_, b_ = P(ax_, ay_, 0.06), P(bx_, by_, 0.06)
        n = max(1, round((b_ - a_).length / 0.5))
        for i in range(n + 1):
            q = a_.lerp(b_, i / n)
            hgt = 2.0 + 0.35 * ((i * 7 + k) % 3) / 2
            zcyl(f"Stake{k}", 0.09, 0.06, hgt, MT["scrap"], g, xy=(q.x, q.y), segs=5, radius2=0.01)
            k += 1
        for j, z in enumerate((0.6, 1.4)):
            beam(f"PalisadeRail{k}_{j}", a_ + P(0, 0, z), b_ + P(0, 0, z), 0.06, MT["dark"], g)
    for s in (-1, 1):
        zcyl(f"GatePost{s}", 0.14, 0.06, 2.8, MT["brass"], g, xy=(s * gate, y0), segs=8)
        sphere(f"GateFinial{s}", 0.17, (s * gate, y0, 2.9), MT["brass"], g, 8)
    if MARK < 5:
        return
    # earth rampart 1.4 m outside the palisade, open at the gate
    prof = [(-1.0, 0.0), (-0.3, 1.0), (0.3, 1.0), (1.0, 0.0)]
    e = 1.4
    runs = [((-gate - 0.8, y0 - e), (x0 - e, y0 - e)), ((x0 - e, y0 - e - 1.0), (x0 - e, y1 + e + 1.0)), ((x0 - e - 1.0, y1 + e), (x1 + e + 1.0, y1 + e)),
            ((x1 + e, y1 + e + 1.0), (x1 + e, y0 - e - 1.0)), ((x1 + e, y0 - e), (gate + 0.8, y0 - e))]
    for i, ((ax_, ay_), (bx_, by_)) in enumerate(runs):
        a_, b_ = P(ax_, ay_, 0), P(bx_, by_, 0)
        u = (b_ - a_).normalized()
        nn = P(-u.y, u.x, 0)
        bm = bmesh.new()
        ends = [[bm.verts.new(q + nn * o + P(0, 0, z)) for o, z in prof] for q in (a_, b_)]
        for j in range(len(prof) - 1):
            bm.faces.new((ends[0][j], ends[0][j + 1], ends[1][j + 1], ends[1][j]))
        bm.faces.new(ends[0])
        bm.faces.new(list(reversed(ends[1])))
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        K.mesh_object(f"Rampart{i}", bm, MT["earth"], g)
    # crow's-nest watch tower inside the palisade's front east corner
    tx, ty, zd = x1 - 2.0, y0 + 2.0, 6.5
    for i, (sx, sy) in enumerate(((-1, -1), (1, -1), (1, 1), (-1, 1))):
        beam(f"TowerLeg{i}", P(tx + sx * 0.8, ty + sy * 0.8, 0.06), P(tx + sx * 0.45, ty + sy * 0.45, zd), 0.1, MT["dark"], g)
    for j, z in enumerate((1.6, 3.2, 4.8)):
        w = 0.8 - 0.35 * z / zd
        for i, (a2, b2) in enumerate((((-1, -1), (1, -1)), ((1, -1), (1, 1)), ((1, 1), (-1, 1)), ((-1, 1), (-1, -1)))):
            beam(f"TowerRing{j}{i}", P(tx + a2[0] * w, ty + a2[1] * w, z), P(tx + b2[0] * w, ty + b2[1] * w, z), 0.05, MT["dark"], g)
    zcyl("TowerNest", 0.95, zd, zd + 1.0, MT["rust"], g, xy=(tx, ty), segs=16)
    K.band("TowerNestBand", 0.97, zd + 0.85, zd + 1.0, MT["brass"], g, xy=(tx, ty), segs=16)
    zcyl("TowerNestFloor", 0.98, zd - 0.08, zd, MT["dark"], g, xy=(tx, ty), segs=16)
    hex_pyramid("TowerHat", 1.1, zd + 1.9, zd + 2.5, MT["cloth"], g, c=(tx, ty))
    for i in range(3):
        a3 = math.radians(120 * i + 30)
        zcyl(f"TowerHatPole{i}", 0.03, zd + 1.0, zd + 1.95, MT["brass"], g, xy=(tx + 0.9 * math.cos(a3), ty + 0.9 * math.sin(a3)), segs=6)
    sphere("TowerLamp", 0.12, (tx, ty, zd + 1.7), MT["greenlamp"], g, 8)
    K.ladder("TowerLadder", P(tx - 1.15, ty, 0.06), zd, (-1, 0), g)


# ---------------------------------------------------------------- inside cutaway (mockup only)
def interior(ox):
    """Every room cut at 1.9 m, drawn beside the model (Mk III's upper storey beside that): F the common room
    (galley, round table, washroom, trade counter until the hall takes it, a cellar hatch to the smuggler's tunnel),
    the bunk modules, the greenhouse, the hall (market stalls, the trade counter, a strongbox), the container
    airlock and passages. Returns where crew figures stand."""
    K.mat("int_wall", "IntWallOrion", (0.3, 0.31, 0.32), 0.3, 0.6, cull=False)
    K.mat("int_floor", "IntFloorOrion", (0.24, 0.17, 0.11), 0.0, 0.7)
    K.mat("int_rug", "IntRug", (0.45, 0.12, 0.12), 0.0, 0.9)
    K.mat("int_cab", "IntCabOrion", (0.22, 0.23, 0.24), 0.4, 0.5)
    K.mat("int_cush", "IntCushionOrion", (0.38, 0.1, 0.12), 0.0, 0.8)
    g = empty("prefab_habitat_orion_interior", P(ox, 0, 0))
    zf, hc = Z0, 1.9
    people = []

    def room(m, c, ri, doors):
        hex_prism(f"Int{m}Floor", ri, ri, zf - 0.05, zf, MT["int_floor"], g, c)
        for k in range(6):
            n = nrm(k)
            wc = P(c[0], c[1], 0) + n * (ap(ri) + 0.05)
            yaw = math.radians(30 + 60 * k) - math.pi / 2
            if k in doors:
                t = P(-n.y, n.x, 0)
                for s in (-1, 1):
                    bx(f"Int{m}Wall{k}{s}", ((ri - 1.0) / 2, 0.1, hc), wc + t * s * (0.5 + (ri - 1.0) / 4) + P(0, 0, zf + hc / 2), MT["int_wall"], g,
                       rot=(0, 0, yaw))
                continue
            bx(f"Int{m}Wall{k}", (ri, 0.1, hc), wc + P(0, 0, zf + hc / 2), MT["int_wall"], g, rot=(0, 0, yaw))

    def at_wall(name, c, ri, k, size, inset, z, mat, bev=0.01):
        n = nrm(k)
        wc = P(c[0], c[1], 0) + n * (ap(ri) - inset)
        return bx(name, size, wc + P(0, 0, z), mat, g, bev, rot=(0, 0, math.radians(30 + 60 * k) - math.pi / 2))

    def bunk_stack(name, c, ri, k):
        at_wall(f"{name}Base", c, ri, k, (1.9, 0.75, 0.35), 0.45, zf + 0.175, MT["int_cab"])
        at_wall(f"{name}Low", c, ri, k, (1.84, 0.7, 0.15), 0.45, zf + 0.42, MT["int_cush"], 0.02)
        at_wall(f"{name}Shelf", c, ri, k, (1.9, 0.75, 0.08), 0.45, zf + 1.29, MT["int_cab"])
        at_wall(f"{name}High", c, ri, k, (1.84, 0.7, 0.14), 0.45, zf + 1.4, MT["int_cush"], 0.02)

    for m, (c, r, kind) in MODS.items():
        ri = (r - 0.3) if kind != "greenhouse" else r - 0.05
        room(m, c, ri, DOORS[m])
        if kind == "module":
            free = [k for k in range(6) if k not in DOORS[m]]
            if m == "F":
                at_wall("IntGalley", c, ri, 2, (1.7, 0.6, 0.9), 0.35, zf + 0.45, MT["int_cab"])
                at_wall("IntWashroom", c, ri, 0, (1.1, 0.9, hc), 0.5, zf + hc / 2, MT["int_wall"], 0.0)
                cylinder("IntRug", 1.1, 0.01, (c[0] - 0.6, c[1] - 0.4, zf + 0.005), MT["int_rug"], g, axis="Z", segments=24)
                zcyl("IntTable", 0.5, zf + 0.7, zf + 0.75, MT["wood"], g, xy=(c[0] - 0.7, c[1] - 0.5), segs=20)
                zcyl("IntTableLeg", 0.05, zf, zf + 0.7, MT["dark"], g, xy=(c[0] - 0.7, c[1] - 0.5), segs=8)
                for i, (dx, dy) in enumerate(((-0.75, 0.2), (0.4, -0.55))):
                    zcyl(f"IntStool{i}", 0.18, zf + 0.42, zf + 0.47, MT["int_cush"], g, xy=(c[0] - 0.7 + dx, c[1] - 0.5 + dy), segs=14)
                    zcyl(f"IntStoolLeg{i}", 0.03, zf, zf + 0.42, MT["dark"], g, xy=(c[0] - 0.7 + dx, c[1] - 0.5 + dy), segs=6)
                bx("IntCellarHatch", (0.8, 0.8, 0.02), P(c[0] + 1.2, c[1] + 0.2, zf + 0.01), MT["rust"], g, 0.01)
                torus("IntCellarRing", 0.09, 0.015, (c[0] + 1.2, c[1] - 0.1, zf + 0.04), MT["brass"], g, segs=12)
                if MARK == 0:
                    bunk_stack("IntFBunk", c, ri, 1)
                if MARK < 4:   # the trade counter, until the hall takes it
                    kc = 5 if 5 not in DOORS[m] else 3
                    at_wall("IntCounter", c, ri, kc, (1.6, 0.55, 1.0), 0.4, zf + 0.5, MT["int_cab"])
                    at_wall("IntStrongbox", c, ri, kc, (0.5, 0.4, 0.4), 0.4, zf + 1.2, MT["brass"], 0.02)
                if MARK >= 3:   # the ladder up to the upper storey, through a ceiling hatch
                    K.ladder("IntUpLadder", P(c[0] + 0.6, c[1] + 0.9, zf), ZU, (0, -1), g, cage=False, width=0.4)
                    torus("IntUpHatch", 0.4, 0.04, (c[0] + 0.6, c[1] + 0.75, ZU), MT["int_rug"], g, segs=20)
                people += [("colonist", (ox + c[0] - 0.3, c[1] + 0.6, zf), 150), ("engineer", (ox + c[0] - 1.6, c[1] - 1.2, zf), 120)]
            else:
                n_stacks = {"B": 1 if MARK == 0 else (2 if MARK == 1 else 3), "C": 3, "D": 4}[m]
                for i, k in enumerate([k for k in free][:n_stacks]):
                    bunk_stack(f"Int{m}Bunk{i}", c, ri, k)
                rest = [k for k in free][n_stacks:]
                if rest:
                    at_wall(f"Int{m}Lockers", c, ri, rest[0], (1.5, 0.5, 1.8), 0.3, zf + 0.9, MT["int_cab"])
                people.append(("science", (ox + c[0], c[1], zf), 0))
        elif kind == "greenhouse":
            for j, dy in enumerate((-0.75, 0.75)):
                bx(f"IntG{m}Bed{j}", (2.6, 0.6, 0.45), P(c[0] + 0.25, c[1] + dy, zf + 0.225), MT["int_cab"], g, 0.02)
                for i in range(8):
                    sphere(f"IntG{m}Plant{j}{i}", 0.14, (c[0] - 0.8 + i * 0.3, c[1] + dy, zf + 0.55), MT["plant"], g, 6)
            people.append(("colonist", (ox + c[0] - 1.2, c[1], zf), 90))
        elif kind == "hall":
            for i, (dx, dy) in enumerate(((-1.6, 0.2), (0.0, -1.6), (1.4, 1.2))):
                bx(f"IntStall{i}", (1.2, 0.6, 0.9), P(c[0] + dx, c[1] + dy, zf + 0.45), MT["wood"], g, 0.01)
                bx(f"IntStallGoods{i}", (0.9, 0.4, 0.2), P(c[0] + dx, c[1] + dy, zf + 1.0), MT["int_rug"], g, 0.01)
            free = [k for k in range(6) if k not in DOORS[m]]
            at_wall("IntCounter", c, ri, free[0], (1.6, 0.55, 1.0), 0.4, zf + 0.5, MT["int_cab"])
            at_wall("IntStrongbox", c, ri, free[0], (0.5, 0.4, 0.4), 0.4, zf + 1.2, MT["brass"], 0.02)
            people += [("engineer", (ox + c[0] + 0.6, c[1] - 0.4, zf), 200), ("colonist", (ox + c[0] - 0.8, c[1] + 1.2, zf), 30)]
    # the container airlock and the passages: floors and low walls
    y0, y1 = CY - 2.72, CY - 5.15
    bx("IntLockFloor", (1.9, y0 - y1, 0.05), P(0, (y0 + y1) / 2, zf - 0.025), MT["int_floor"], g)
    for s in (-1, 1):
        bx(f"IntLockSide{s}", (0.08, y0 - y1, hc), P(s * 0.95, (y0 + y1) / 2, zf + hc / 2), MT["int_wall"], g)
        bx(f"IntLockFront{s}", (0.45, 0.08, hc), P(s * 0.72, y1 + 0.04, zf + hc / 2), MT["int_wall"], g)
    bx("IntLockBench", (0.4, 1.4, 0.45), P(-0.68, (y0 + y1) / 2, zf + 0.225), MT["int_cush"], g, 0.02)
    for a_, ka, b_, kb in CORR:
        ca, ra, _ = MODS[a_]
        n = nrm(ka)
        s0 = P(ca[0], ca[1], 0) + n * ap(ra - 0.3)
        s1 = s0 + n * (GAP + 0.6)
        K.obox(f"IntPassage{a_}{b_}", (1.0, (s1 - s0).length, 0.05), (s0 + s1) / 2 + P(0, 0, zf - 0.025), n, MT["int_floor"], g)
    if MARK >= 3:   # the upper storey, drawn beside (south of the airlock)
        cu = (F[0], CY - 9.5)
        room("U", cu, RU - 0.3, set())
        for i, k in enumerate((1, 2)):
            bunk_stack(f"IntUBunk{i}", cu, RU - 0.3, k)
        at_wall("IntUMedCot", cu, RU - 0.3, 4, (1.6, 0.6, 0.5), 0.4, zf + 0.25, MT["int_cush"])
        bx("IntUHole", (0.8, 0.8, 0.02), P(cu[0] + 0.6, cu[1] + 0.75, zf + 0.01), MT["dark"], g)
        K.ladder("IntUpLadderTop", P(cu[0] + 0.6, cu[1] + 0.9, zf - 0.6), zf, (0, -1), g, cage=False, width=0.4)
        people.append(("science", (ox + cu[0] - 0.4, cu[1] - 0.2, zf), 0))
    return people


BUILDERS = [apron, modules, berms, entry, market, utilities, mast] + ([annex] if MARK >= 2 else []) + ([defence] if MARK >= 3 else [])
PIVOTS = {"Masts"}
SEPARATE = {"Beacon"}
EMPTIES = {"SparkPoint", "HabLight", "SignFront", "RoofSpot0", "RoofSpot1"} | {f"AddOnSpot{k}" for k in range(5)}
KEEP = PIVOTS | SEPARATE | EMPTIES | {f"Build{k}" for k in range(len(PIECES))}
SIGNS = {"SignFront": ("TRADE POST 01", (0.75, 0.55, 0.25))}
PEOPLE = []   # filled by --interior: where reference crew figures stand


def crew(spots):
    """Reference crew figures at the cutaway's spots, skin tinted Orion green."""
    folder = os.path.join(K.REPO, "game", "models", "crew")
    hair = ["HairCrop", "HairBun", "HairShort", "HairSwept", "HairCurly"]
    for i, (role, loc, yaw) in enumerate(spots):
        before = set(bpy.data.objects)
        bpy.ops.import_scene.gltf(filepath=os.path.join(folder, f"{role}.glb"))
        for o in set(bpy.data.objects) - before:
            base = o.name.split(".")[0]
            if base.endswith("_far") or base.startswith(("Beard", "Crate", "Scanner", "Tool", "SampleCase", "Icosphere", "HelmetLamp")) \
                    or (base.startswith("Hair") and base != hair[i % len(hair)]):
                o.hide_render = o.hide_viewport = True
            if o.parent is None:
                o.location = loc
                o.rotation_euler = (0, 0, math.radians(yaw))
    green_skin()


def green_skin():
    for m in bpy.data.materials:
        if m.name.startswith("Skin") and m.node_tree:
            p = m.node_tree.nodes.get("Principled BSDF")
            if p is not None and not p.inputs["Base Color"].is_linked:
                p.inputs["Base Color"].default_value = (0.2, 0.42, 0.16, 1.0)


def main():
    if MARK not in range(6):
        sys.exit("--mark takes 0 (basic) to 5 (complex)")
    materials()
    root = K.assemble("prefab_habitat_orion", PIECES, BUILDERS)
    night = [("NDoor", (0.4, 1.0, 0.55), 60, P(0, CY - 6.2, 2.0)), ("NStall", (1.0, 0.8, 0.5), 40, P(0, CY - 6.2, 1.8))]
    cx, cy = (BB[0] + BB[1]) / 2, (BB[2] + BB[3]) / 2
    size = max(BB[1] - BB[0], BB[3] - BB[2])
    shots = {"hero": ((cx + 0.55 * size, cy - 0.95 * size, 0.55 * size), (cx, cy, 1.2), 30),
             "close": ((4.8, -11.5, 3.0), (0.0, -4.2, 1.5), 26),
             "crew": ((IN_X + 1.2, -1.4, 3.2), (IN_X + 0.6, CY - 0.6, 1.2), 30),
             "night": ((cx - 0.5 * size, cy - 0.95 * size, 0.55 * size), (cx, cy, 1.2), 30),
             "top": ((cx, cy - 0.01, 80), (cx, cy, 0), "ortho", size + 4),
             "back": ((cx - 0.6 * size, cy + 0.9 * size, 0.55 * size), (cx, cy, 1.2), 30),
             "inside": ((IN_X + cx + 0.15 * size, cy - 0.85 * size, 1.15 * size), (IN_X + cx, cy, 0.8), 28)}

    def cutaway():
        PEOPLE[:] = interior(IN_X)
        crew(PEOPLE)
    K.finish(root, KEEP, SEPARATE, "OrionHabitatGrime", 0.06, shots=shots, night_lights=night, signs=SIGNS,
             extras=cutaway if CFG["preview"] and {"inside", "crew"} & set(CFG["shots"]) else None)
    if "--interior" in K.argv and not PEOPLE:   # mockup cutaway beside the model, never joined, baked or exported
        PEOPLE[:] = interior(IN_X)


main()
