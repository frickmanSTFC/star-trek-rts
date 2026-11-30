"""Fleet generator: many high-detail ships of no faction, whole or damaged (Cycles stills).

Built on the pre-warp ship pipeline (cochrane_kit.Kit + build_cochrane helpers and materials): metres, x toward the bow,
y to port, z dorsal. One ship per run:

  blender --background --python blender/build_fleet.py -- --id 12 --out blender/previews/fleet [--damage 0..5]
      [--res 1280x720] [--spp 64] [--view hero|side|stern|break]

A design is a number: maker = MAKERS[(id - 1) // 10], variant = (id - 1) % 10; the same number always gives the same ship.
Damage (0 whole .. 5 wreckage) comes from the number unless --damage is given. FF_CYCLES_DEVICE=GPU renders on the card.

Damage is done on the built meshes: soot in every material round each hit, torn holes (faces cut out with a noisy edge),
bulkheads and frames inside so a hole shows structure, loose plates and frames drifting next to it, and a break (the hull
cut on a tilted plane, the fore part moved and turned).
"""
import bpy, bmesh, sys, os, math, argparse, random, time
from mathutils import Matrix, Vector, noise

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cochrane_kit as K
import build_cochrane as C
from build_cochrane import k, on, P
from cochrane_kit import rotX, rotY, rotZ, move, orient, TAU, PI

MIRROR = Matrix.Scale(-1, 4, Vector((0, 1, 0)))
SIDES = (Matrix.Identity(4), MIRROR)
LIT = True            # False on a dead ship: windows dark, engines cold, glow lines off


# ------------------------------------------------------------------ materials of the makers
def _extra(kind, name, *a, **kw):
    """A maker's material: K.panel / K.plain / K.emit for Cycles, and the game spec from the same numbers."""
    g = kw.get
    spec = {'panel': lambda: ('pan', a[0], a[1], g('seam_mul', 0.3), g('size', (2.4, 1.6)), g('metal', 0.0), g('rough', 0.55)),
            'plain': lambda: ('sim', a[0], g('metal', 0.0), g('rough', 0.5)),
            'emit': lambda: ('emit', a[0], 1.0)}[kind]()
    C.EXTRA[name] = (lambda: getattr(K, kind)(name, *a, **kw), spec)


_extra('panel', 'iron', (0.2, 0.2, 0.21), (0.15, 0.15, 0.16), size=(3.2, 1.8), metal=0.6, rough=0.55, seam=0.03, grime=0.6, age=0.4)
_extra('panel', 'rust', (0.3, 0.13, 0.06), (0.22, 0.1, 0.05), size=(2.2, 1.4), metal=0.3, rough=0.75, seam=0.03, grime=0.8, age=0.5)
_extra('panel', 'gun', (0.085, 0.09, 0.105), (0.065, 0.07, 0.08), size=(5.2, 2.6), metal=0.75, rough=0.42, seam=0.035, seam_mul=0.25, grime=0.35)
_extra('panel', 'gun2', (0.17, 0.175, 0.19), (0.13, 0.135, 0.15), size=(2.6, 1.3), metal=0.7, rough=0.38, seam=0.03, grime=0.3)
_extra('plain', 'crimson', (0.35, 0.012, 0.012), rough=0.42, metal=0.3, grime=0.35)
_extra('emit', 'glow_r', (1.0, 0.12, 0.04), 5.0)
_extra('panel', 'chitin', (0.045, 0.17, 0.16), (0.03, 0.12, 0.13), size=(7.0, 1.1), metal=0.65, rough=0.3, seam=0.02, seam_mul=0.5, grime=0.25, coat=0.6, wob=0.03)
_extra('plain', 'chitin2', (0.32, 0.17, 0.05), rough=0.3, metal=1.0, rvar=0.2, grime=0.4, bump=0.006)
_extra('emit', 'vein', (0.15, 1.0, 0.8), 3.0)
_extra('emit', 'eng_glow', (0.45, 0.65, 1.0), 7.0)


# ------------------------------------------------------------------ lofted hulls
class Loft:
    """Hull from cross-sections (x, half width, half height, z centre, power). Power 2 = ellipse, 4 = boxy, 1.2 = diamond."""

    def __init__(self, secs):
        self.secs = secs

    @staticmethod
    def pt(sec, a):
        x, hw, hh, zc, p = sec
        c, s = math.cos(a), math.sin(a)
        e = 2.0 / p
        return Vector((x, hw * math.copysign(abs(c) ** e, c), zc + hh * math.copysign(abs(s) ** e, s)))

    def sec(self, x):
        S = self.secs
        if x <= S[0][0]:
            return S[0]
        for a, b in zip(S, S[1:]):
            if x <= b[0]:
                t = (x - a[0]) / max(1e-6, b[0] - a[0])
                return tuple(a[i] + (b[i] - a[i]) * t for i in range(5))
        return S[-1]

    def at(self, x, a):
        s = self.sec(x)
        p = self.pt(s, a)
        ta = self.pt(s, a + 0.02) - p
        tx = self.pt(self.sec(x + 0.25), a) - p
        if tx.length < 1e-6:
            tx = Vector((1, 0, 0))
        n = ta.cross(tx)
        if n.length < 1e-9:
            n = Vector((0, math.cos(a), math.sin(a)))
        n.normalize()
        if n.dot(Vector((0, p.y, p.z - s[3]))) < 0:
            n = -n
        return p, n, tx.normalized()

    def frame(self, x, a, lift=0.0):
        """Local x along the hull, y out of the skin, z across; like build_cochrane.on()."""
        p, n, tx = self.at(x, a)
        tx = (tx - n * tx.dot(n)).normalized()
        w = tx.cross(n)
        p = p + n * lift
        return Matrix(((tx.x, n.x, w.x, p.x), (tx.y, n.y, w.y, p.y), (tx.z, n.z, w.z, p.z), (0, 0, 0, 1)))

    def span(self):
        return self.secs[0][0], self.secs[-1][0]


def resample(keys, per=5):
    """Smooth the key sections: `per` steps between each pair, eased."""
    out = []
    for a, b in zip(keys, keys[1:]):
        for j in range(per):
            t = j / per
            e = t * t * (3 - 2 * t)
            out.append((a[0] + (b[0] - a[0]) * t,) + tuple(a[i] + (b[i] - a[i]) * e for i in range(1, 5)))
    out.append(keys[-1])
    return out


def loft(secs, mat, seg=44, caps=True, sharp=42.0, bevel=0.0, scale=1.0):
    secs = sorted(secs)
    if k.lod != 1.0 and seg > 12:          # game model; 12 and under are facets that make the shape (crystals, 8-sided arks)
        seg = max(12, int(round(seg * k.lod)))
    if scale != 1.0:
        secs = [(s[0], s[1] * scale, s[2] * scale, s[3], s[4]) for s in secs]
    L = Loft(secs)
    n = len(secs)
    verts, faces, uvs = [], [], []
    for s in secs:
        for j in range(seg):
            verts.append(tuple(Loft.pt(s, TAU * j / seg)))
    ou, ov = k.rnd.random() * 60, k.rnd.random() * 60
    for i in range(n - 1):
        rr = max(secs[i][1], secs[i][2], secs[i + 1][1], secs[i + 1][2])
        u0, u1 = secs[i][0] + ou, secs[i + 1][0] + ou
        for j in range(seg):
            j2 = (j + 1) % seg
            faces.append((i * seg + j, i * seg + j2, (i + 1) * seg + j2, (i + 1) * seg + j))
            va, vb = TAU * j / seg * rr + ov, TAU * (j + 1) / seg * rr + ov
            uvs.append([(u0, va), (u0, vb), (u1, vb), (u1, va)])
    if caps:
        for i in (0, n - 1):
            if max(secs[i][1], secs[i][2]) > 0.05:
                faces.append(tuple(i * seg + j for j in range(seg)))
                uvs.append([(verts[i * seg + j][1] + ou, verts[i * seg + j][2] + ov) for j in range(seg)])
    k.add(mat, verts, faces, uvs, bevel, sharp)
    return L


def slab(poly, z0, z1, mat, bevel=0.0):
    """Plate: (x, y) outline between two heights."""
    n = len(poly)
    v = [(p[0], p[1], z0) for p in poly] + [(p[0], p[1], z1) for p in poly]
    f, uv = [], []
    ou = k.rnd.random() * 60
    s = 0.0
    for i in range(n):
        j = (i + 1) % n
        d = math.hypot(poly[j][0] - poly[i][0], poly[j][1] - poly[i][1])
        f.append((i, j, n + j, n + i))
        uv.append([(s, z0), (s + d, z0), (s + d, z1), (s, z1)])
        s += d
    f.append(tuple(range(n - 1, -1, -1)))
    uv.append([(poly[i][0] + ou, poly[i][1]) for i in range(n - 1, -1, -1)])
    f.append(tuple(range(n, 2 * n)))
    uv.append([(poly[i][0] + ou, poly[i][1]) for i in range(n)])
    k.add(mat, v, f, uv, bevel, 35.0)


# ------------------------------------------------------------------ dressing a lofted hull
GM = ['grey', 'grey', 'dark', 'steel', 'grey', 'tungsten']


def greeble_loft(L, x0, x1, n, a0=0.0, span=TAU, hmax=0.9, mats=GM, big=1.0):
    R = k.rnd
    for _ in range(n):
        x, a, t = R.uniform(x0, x1), a0 + R.random() * span, R.random()
        with k.xf(L.frame(x, a)):
            if t < 0.7:
                w, d, h = (0.6 + R.random() * 2.8) * big, (0.5 + R.random() * 1.8) * big, 0.15 + R.random() * hmax
                k.box((0, h / 2 - 0.05, 0), (w, h, d), R.choice(mats), bevel=0.05 if min(w, d, h) > 0.35 else 0.0)
            elif t < 0.84:
                ln, rad = (1.0 + R.random() * 2.4) * big, 0.25 + R.random() * 0.4
                with k.xf(move(0, rad * 0.85, 0)):
                    k.can(-ln / 2, ln / 2, rad, R.choice(mats), ch=0.06, seg=12)
            elif t < 0.93:
                rad = (0.45 + R.random() * 0.6) * big
                k.sphere((0, rad * 0.7, 0), rad, R.choice(mats), seg=14, rings=8)
            else:
                h = 1.5 + R.random() * 3.0
                k.tube((0, 0, 0), (0, h, 0), 0.06, 'grey', seg=5)
                k.box((0, h, 0), (0.3, 0.3, 0.3), 'dark')


def plates(L, x0, x1, a0, a1, nx, na, mats, th=0.35, gap=0.25, skip=0.12):
    """Raised armour plates laid on the skin."""
    R = k.rnd
    for i in range(nx):
        xa, xb = x0 + (x1 - x0) * i / nx, x0 + (x1 - x0) * (i + 1) / nx
        for j in range(na):
            if R.random() < skip:
                continue
            aa, ab = a0 + (a1 - a0) * j / na, a0 + (a1 - a0) * (j + 1) / na
            pa, _, _ = L.at((xa + xb) / 2, aa)
            pb, _, _ = L.at((xa + xb) / 2, ab)
            d = (pb - pa).length
            if d < 0.8:
                continue
            with k.xf(L.frame((xa + xb) / 2, (aa + ab) / 2)):
                k.box((0, th / 2, 0), (xb - xa - gap, th, d - gap), R.choice(mats), bevel=0.08)


def windows_loft(L, x0, x1, a, n, w=0.9, h=0.5, rows=1, pitch=1.1):
    R = k.rnd
    for r in range(rows):
        for i in range(n):
            if R.random() < 0.15:
                continue
            x = x0 + (x1 - x0) * (i + 0.5) / n
            p, nrm, _ = L.at(x, a)
            with k.xf(L.frame(x, a) @ move(0, 0, (r - (rows - 1) / 2) * pitch)):
                k.box((0, 0.02, 0), (w, 0.08, h), ('glass' if LIT and R.random() < 0.8 else 'glass_dark'))
                k.box((0, 0.0, 0), (w + 0.2, 0.06, h + 0.2), 'grey')


def rib(L, x, w, mat, lift=1.03, seg=44):
    """A raised band round the hull."""
    s = L.sec(x)
    loft([(x - w / 2, s[1] * 0.99, s[2] * 0.99, s[3], s[4]), (x - w / 2 + 0.02, s[1] * lift, s[2] * lift, s[3], s[4]),
          (x + w / 2 - 0.02, s[1] * lift, s[2] * lift, s[3], s[4]), (x + w / 2, s[1] * 0.99, s[2] * 0.99, s[3], s[4])], mat, seg=seg, caps=False)


def hull_line(L, x0, x1, a, r, mat, lift=0.15, step=3.0):
    """A pipe or glow line that follows the skin."""
    n = max(2, int(abs(x1 - x0) / step))
    pts = []
    for i in range(n + 1):
        p, nrm, _ = L.at(x0 + (x1 - x0) * i / n, a)
        pts.append(tuple(p + nrm * lift))
    k.pipe(pts, r, mat, seg=6, elbow=False)


def guts(L, x0, x1, pitch=9.0):
    """Bulkheads, frames and longerons inside a hull, so a hole shows structure. Only built on damaged ships."""
    x = x0 + pitch / 2
    i = 0
    while x < x1:
        s = L.sec(x)
        if min(s[1], s[2]) > 1.5:
            sc = 0.93
            loft([(x - 0.15, s[1], s[2], s[3], s[4]), (x + 0.15, s[1], s[2], s[3], s[4])], 'tungsten' if i % 2 else 'grey_p', seg=28, caps=(i % 3 != 1), scale=sc)
        x += pitch
        i += 1
    for a in [j * TAU / 8 + 0.2 for j in range(8)]:
        pts = []
        xx = x0
        while xx <= x1:
            s = L.sec(xx)
            pts.append(tuple(Loft.pt((xx, s[1] * 0.9, s[2] * 0.9, s[3], s[4]), a)))
            xx += pitch
        if len(pts) > 1:
            k.pipe(pts, 0.22, 'truss', seg=5, elbow=False)
    for zf in (-0.35, 0.3):
        pts = []
        xx = x0
        while xx <= x1:
            s = L.sec(xx)
            pts.append((xx, s[1] * 0.86, s[3] + s[2] * zf))
            xx += pitch
        for p, q in zip(pts, pts[1:]):
            slab([(p[0], -p[1]), (q[0], -q[1]), (q[0], q[1]), (p[0], p[1])], (p[2] + q[2]) / 2 - 0.12, (p[2] + q[2]) / 2 + 0.12, 'grey_p')


# ------------------------------------------------------------------ shared parts
def engine(x, y, z, r, mat='bell', glow='eng_glow'):
    """Rocket engine: chamber, bell, gimbal ring, actuators, pumps. The throat is at x, the bell opens aft."""
    with k.xf(move(x, y, z) @ rotZ(PI)):
        k.lathe([(-r * 1.3, r * 0.3), (-r * 1.15, r * 0.52), (-r * 0.45, r * 0.58), (0, r * 0.34), (r * 0.35, r * 0.47), (r * 1.0, r * 0.78),
                 (r * 1.9, r * 1.0), (r * 1.96, r * 0.97)], mat, seg=32, sharp=60)
        k.lathe([(r * 0.12, r * 0.33), (r * 1.0, r * 0.74), (r * 1.88, r * 0.95)], glow if LIT else 'black', seg=32, sharp=60)
        k.lathe([(r * 0.1, r * 0.34), (r * 0.1, 0)], 'plasma' if LIT else 'black', seg=16)
        k.torus(-r * 0.15, r * 0.74, r * 0.07, 'steel', seg=28, tseg=6)
        for i in range(8):
            a = i * TAU / 8
            k.tube(P(r * 0.5, r * 0.56, a), P(r * 1.85, r * 1.0, a), r * 0.025, 'steel', seg=4)
        for i in range(3):
            a = i * TAU / 3 + 0.5
            k.tube(P(-r * 1.4, r * 1.05, a), P(r * 0.55, r * 0.6, a), r * 0.07, 'steel', seg=6)
            k.tube(P(-r * 1.4, r * 1.05, a), P(-r * 0.5, r * 0.85, a), r * 0.11, 'grey', seg=6)
        for i in range(2):
            a = i * PI + 1.2
            with k.xf(rotX(a) @ move(0, r * 0.95, 0)):
                k.can(-r * 1.25, -r * 0.55, r * 0.26, 'steel', ch=0.05, seg=12)
                k.pipe([(-r * 0.55, 0, 0), (-r * 0.2, 0, 0), (-r * 0.1, -r * 0.45, 0)], r * 0.08, 'gold', seg=6)


def tank(x0, x1, r, oy, oz, mat, bands=3):
    k.dome_tank(x0, x1, r, mat, oy=oy, oz=oz)
    with k.xf(move(0, oy, oz)):
        for i in range(bands):
            k.torus(x0 + (x1 - x0) * (i + 1) / (bands + 1), r * 1.005, 0.13, 'grey', seg=36, tseg=6)
        C.axial_pipe(x0 + r * 0.7, x1 - r * 0.7, r, k.rnd.random() * TAU, 0.14, 'steel', clamp=5.0)


def radiator(x0, x1, y0, span, z, mat='radw', n=4):
    """Panel wing on a boom on the port side (mirror it for starboard)."""
    k.tube((x0 - 0.5, y0, z), (x1 + 0.5, y0, z), 0.3, 'steel', seg=8)
    w = (x1 - x0) / n
    for i in range(n):
        xa = x0 + i * w
        k.box((xa + w / 2, y0 + span / 2 + 0.4, z), (w - 0.35, span, 0.16), mat, bevel=0.03)
        k.tube((xa + w / 2, y0, z), (xa + w / 2, y0 + span + 0.5, z + 0.2), 0.07, 'steel', seg=5)
    k.tube((x0, y0 + span + 0.5, z + 0.2), (x1, y0 + span + 0.5, z + 0.2), 0.08, 'steel', seg=5)


def mast(p, h, d=(0, 0, 1)):
    with k.xf(orient(p, d)):
        k.tube((0, 0, 0), (h, 0, 0), 0.12, 'grey', seg=6, r2=0.05)
        for i in range(3):
            x = h * (0.35 + 0.2 * i)
            k.tube((x, -1.2 + i * 0.3, 0), (x, 1.2 - i * 0.3, 0), 0.04, 'grey', seg=4)
        k.sphere((h, 0, 0), 0.22, 'navR' if LIT else 'dark', seg=8, rings=5)


def turret(M, r=3.0, barrels=2, blen=11.0):
    """Gun turret at frame M (local y out of the skin, local x toward the bow)."""
    with k.xf(M @ orient((0, 0, 0), (0, 1, 0))):
        k.lathe([(0, r * 1.25), (0.5, r * 1.25), (0.6, r), (r * 0.55, r * 0.92), (r * 0.8, r * 0.6), (r * 0.86, 0)], 'gun2', seg=24, sharp=40)
        k.torus(0.3, r * 1.3, 0.12, 'steel', seg=24, tseg=5)
    with k.xf(M):
        k.box((r * 0.2, r * 0.42, 0), (r * 1.5, r * 0.5, r * 1.3), 'gun', bevel=0.12)
        for i in range(barrels):
            z = (i - (barrels - 1) / 2) * r * 0.55
            k.tube((r * 0.8, r * 0.42, z), (r * 0.8 + blen, r * 0.42, z), 0.28, 'tungsten', seg=10)
            k.tube((r * 0.8, r * 0.42, z), (r * 0.8 + blen * 0.3, r * 0.42, z), 0.45, 'gun2', seg=10)
            k.tube((r * 0.8 + blen - 0.9, r * 0.42, z), (r * 0.8 + blen, r * 0.42, z), 0.4, 'dark', seg=10)


# ------------------------------------------------------------------ maker 1: yard-built haulers
def mk_hauler(R, dmg):
    rows, cols, layers = R.randint(5, 10), R.randint(1, 3), R.randint(2, 3)
    cargo = R.choice(['box', 'box', 'tank', 'mixed'])
    cl, cs, gap = 14.0, 4.2, 1.3
    Lc = rows * (cl + gap)
    xa, xb = -Lc / 2 - 8, Lc / 2 + 8
    C.girder((xa, 0, 0), (xb, 0, 0), size=6.0, bay=7.0, rc=0.32, rd=0.16)
    for a in (0.6, 2.2, 4.0, 5.3):
        C.axial_pipe(xa + 4, xb - 4, 1.2, a, R.choice([0.22, 0.3, 0.4]), R.choice(['steel', 'gold', 'grey', 'orange']), clamp=7.0)
    k.can(xa, xb, 1.1, 'grey_p', seg=14)
    anchors = []
    for i in range(rows + 1):
        x = -Lc / 2 + i * (cl + gap) - gap / 2
        w = 8 + cols * cs * 2.2
        h = layers * cs * 1.1 + 2
        for s in (-1, 1):
            k.box((x, s * w / 4 * 1.0, 0), (0.6, w / 2, 0.6), 'iron', bevel=0.06)
            k.box((x, s * (4 + cols * cs * 1.1), 0), (0.5, 0.5, h), 'iron', bevel=0.05)
            k.tube((x, s * 3, 3), (x, s * (4 + cols * cs * 1.08), h / 2), 0.14, 'truss', seg=5)
            k.tube((x, s * 3, -3), (x, s * (4 + cols * cs * 1.08), -h / 2), 0.14, 'truss', seg=5)
    for i in range(rows):
        x = -Lc / 2 + i * (cl + gap) + cl / 2
        for s in (-1, 1):
            for c in range(cols):
                for l in range(layers):
                    if R.random() < 0.09:
                        continue
                    y, z = s * (4.6 + cs * 1.08 * (c + 0.5)), (l - (layers - 1) / 2) * cs * 1.08
                    if cargo == 'tank' or (cargo == 'mixed' and i % 2):
                        k.dome_tank(x - cl / 2 + 0.3, x + cl / 2 - 0.3, cs * 0.48, R.choice(['gold', 'silver', 'tank', 'orange', 'tank']), oy=y, oz=z, seg=20)
                        continue
                    k.box((x, y, z), (cl, cs, cs), 'ctr%d' % R.randint(0, 4), bevel=0.1)
                    for e in (-1, 1):                                        # end frames, door bars, corner castings
                        k.box((x + e * (cl / 2 - 0.12), y, z), (0.26, cs + 0.14, cs + 0.14), 'grey', bevel=0.03)
                        for q in (-0.9, 0.9):
                            k.tube((x + e * (cl / 2 + 0.05), y + q, z - cs * 0.45), (x + e * (cl / 2 + 0.05), y + q, z + cs * 0.45), 0.05, 'steel', seg=4)
            anchors.append((Vector((x, s * (4.6 + cs * cols), 0)), 9.0))
    # crew module at the bow
    x0 = xb
    keys = [(x0 - 2, 3.0, 3.0, 0.0, 2.2), (x0 + 3, 6.2, 5.0, 0.6, 3.6), (x0 + 16, 6.6, 5.2, 0.8, 3.6), (x0 + 23, 5.2, 4.2, 1.4, 3.0), (x0 + 28, 2.0, 1.8, 1.9, 2.4)]
    cab = loft(resample(keys, 4), 'white', seg=40)
    for a in (0.5, PI - 0.5):
        windows_loft(cab, x0 + 5, x0 + 21, a, 12, rows=2)
    windows_loft(cab, x0 + 22.5, x0 + 26.5, PI / 2, 3, w=1.0, h=0.7)
    greeble_loft(cab, x0 + 2, x0 + 20, 110, a0=PI * 0.25, span=PI * 0.5, mats=['grey', 'white_s', 'gold', 'dark', 'silver'])
    greeble_loft(cab, x0 + 2, x0 + 20, 80, a0=PI * 1.2, span=PI * 0.6, mats=['grey', 'white_s', 'dark'])
    for xr in (x0 + 4.5, x0 + 15.5):
        rib(cab, xr, 0.5, 'orange', lift=1.015)
    mast(tuple(cab.at(x0 + 12, PI / 2)[0]), 9.0)
    with k.xf(cab.frame(x0 + 9, PI / 2, 0.6) @ orient((0, 1.6, 0), (0.35, 0.9, 0.2))):
        C.dish(2.6 + R.random() * 1.6, 2.2)
    for a in (0.0, PI):
        with k.xf(cab.frame(x0 + 18, a, 0.2)):
            C.rcs_quad()
    with k.xf(cab.frame(x0 + 10, -PI / 2)):
        k.lathe([(-0.2, 1.5), (0.5, 1.5), (0.6, 1.2), (0.6, 0)], 'grey', seg=20)
    anchors.append((Vector((x0 + 12, 0, 1)), 8.0))
    # tankage and drive
    nt, tr, tl = R.choice([2, 3, 4]), R.uniform(4.5, 6.5), R.uniform(20, 32)
    tm = R.choice(['gold', 'silver', 'tank', 'tank'])
    k.can(xa - tl - 4, xa, 1.6, 'grey_p', seg=16)
    for i in range(nt):
        a = i * TAU / nt + PI / 2
        oy, oz = math.cos(a) * (tr + 2.0), math.sin(a) * (tr + 2.0)
        tank(xa - tl - 1, xa - 1, tr, oy, oz, tm, bands=R.randint(2, 4))
        for xx in (xa - tl * 0.75, xa - tl * 0.25):
            k.tube((xx, 0, 0), (xx, oy * 0.62, oz * 0.62), 0.25, 'truss', seg=6)
    xe = xa - tl - 4
    k.lathe([(xe + 2, 1.6), (xe, tr + 4), (xe - 1.2, tr + 4), (xe - 1.2, 0)], 'iron', seg=nt * 6, sharp=30)
    ne, er = R.randint(2, 5), R.uniform(2.6, 3.8)
    for i in range(ne):
        a = i * TAU / ne
        rr = 0 if ne == 1 else (tr + 3.2 - er)
        engine(xe - 1.2 - er * 1.4, math.cos(a) * rr, math.sin(a) * rr, er)
    anchors.append((Vector((xe + tl / 2, 0, 0)), 9.0))
    rl, rs = R.uniform(18, 30), R.uniform(10, 18)
    rm = R.choice(['radw', 'cc', 'radw'])
    for M in SIDES:
        with k.xf(M):
            radiator(xa - rl - 1, xa - 1, tr * 2 + 3.5, rs, 0, rm, n=R.choice([3, 4, 5]))
            if R.random() < 0.6:
                with k.xf(rotX(PI / 2)):
                    radiator(xa - rl - 1, xa - 1, tr * 2 + 3.5, rs * 0.8, 0, rm, n=4)
    if dmg:
        guts(cab, x0, x0 + 26, 5.0)
    return anchors


# ------------------------------------------------------------------ maker 2: armoured warships
def mk_blade(R, dmg):
    Lh = R.uniform(170, 280)
    W, p = Lh * R.uniform(0.075, 0.11), R.choice([1.3, 1.7, 2.8, 4.0])
    H = W * R.uniform(0.34, 0.5)
    hm, hm2 = R.choice([('gun', 'gun2'), ('gun', 'gun2'), ('gun_s', 'gun_s2'), ('gun_w', 'gun_w2')])
    acc = R.choice(['crimson', 'crimson', 'hazard', 'blue', 'verdi'])
    plan = R.choice(['wedge', 'wedge', 'fork', 'tall', 'hammer'])
    if plan == 'tall':
        W, H = W * 0.5, W * 1.15
    fb = 0.16 if plan == 'fork' else 0.36          # how far forward the main hull carries guns and plates
    keys = [(-Lh / 2, W * 0.72, H * 0.72, 0, p), (-Lh * 0.42, W * 0.95, H * 0.92, 0, p), (-Lh * 0.18, W, H, 0, p), (Lh * 0.1, W * 0.84, H * 0.9, 0, p),
            (Lh * 0.34, W * 0.42, H * 0.6, -H * 0.1, p), (Lh * 0.46, W * 0.14, H * 0.3, -H * 0.2, p), (Lh / 2, 0.5, 0.5, -H * 0.25, p)]
    if plan == 'fork':
        keys = keys[:4] + [(Lh * 0.2, W * 0.8, H * 0.8, 0, p), (Lh * 0.22, 0.5, 0.5, 0, p)]
    elif plan == 'hammer':
        keys = keys[:4] + [(Lh * 0.36, W * 0.5, H * 0.75, 0, p), (Lh * 0.44, W * 0.45, H * 0.6, 0, p), (Lh / 2, W * 0.3, H * 0.4, 0, 4)]
    hull = loft(resample(keys, 6), hm, seg=56, sharp=30)
    if plan == 'fork':                               # two prongs with a spinal gun between them
        for M in SIDES:
            with k.xf(M @ move(0, W * 0.52, 0)):
                pr = loft(resample([(Lh * 0.05, W * 0.3, H * 0.7, 0, p), (Lh * 0.3, W * 0.22, H * 0.5, 0, p), (Lh * 0.5, 0.4, 0.4, 0, p)], 6), hm, seg=36, sharp=30)
                plates(pr, Lh * 0.07, Lh * 0.42, 0.3, PI - 0.3, int(Lh / 14), 5, [hm2, hm], th=0.35)
                plates(pr, Lh * 0.07, Lh * 0.42, PI + 0.3, TAU - 0.3, int(Lh / 14), 4, [hm2, hm], th=0.3, skip=0.3)
                greeble_loft(pr, Lh * 0.08, Lh * 0.4, 60, a0=0.5, span=PI - 1.0, hmax=0.9)
                if LIT:
                    hull_line(pr, Lh * 0.08, Lh * 0.46, PI, 0.1, 'glow_r', lift=0.15)
        k.can(Lh * 0.16, Lh * 0.34, H * 0.36, 'tungsten', seg=24)
        for q in range(5):
            k.torus(Lh * (0.19 + q * 0.03), H * 0.42, 0.35, 'steel', seg=24, tseg=6)
        k.lathe([(Lh * 0.34, H * 0.3), (Lh * 0.34, 0)], 'glow_r' if LIT else 'black', seg=16)
    elif plan == 'hammer':                           # a wide head across the bow
        hd = loft(resample([(Lh * 0.4, W * 1.35, H * 0.5, 0, 4), (Lh * 0.44, W * 1.5, H * 0.75, 0, 5), (Lh * 0.5, W * 1.5, H * 0.75, 0, 5), (Lh * 0.54, W * 1.2, H * 0.45, 0, 4)], 3), hm2, seg=44, sharp=30)
        plates(hd, Lh * 0.41, Lh * 0.53, 0.2, PI - 0.2, 3, 12, [hm, hm2], th=0.4)
        greeble_loft(hd, Lh * 0.41, Lh * 0.53, 60, a0=PI + 0.3, span=PI - 0.6, hmax=0.9)
        for M in SIDES:
            with k.xf(M):
                turret(hd.frame(Lh * 0.47, PI / 2 - 0.9), r=2.6, barrels=2, blen=10.0)
                k.box((Lh * 0.545, W * 0.9, 0), (0.3, W * 0.6, H * 0.5), 'glass' if LIT else 'glass_dark')
    anchors = [(hull.at(Lh * t, a)[0], W * 0.55) for t, a in ((0.2, 1.2), (-0.1, 0.4), (-0.3, 2.4), (0.05, 4.4), (-0.25, 5.2))]
    # armour belts: dorsal and ventral plates, a crimson run on each shoulder
    nx = int(Lh / 6)
    plates(hull, -Lh * 0.44, Lh * fb, 0.25, PI - 0.25, nx, 11, [hm2, hm2, hm], th=0.4)
    plates(hull, -Lh * 0.44, Lh * min(fb, 0.3), PI + 0.35, TAU - 0.35, nx, 8, [hm2, hm], th=0.3, skip=0.3)
    for a in (0.2, PI - 0.2):
        plates(hull, -Lh * 0.3, Lh * min(fb, 0.22), a - 0.09, a + 0.09, int(nx * 0.6), 1, [acc], th=0.5, skip=0.05)
        if LIT:
            hull_line(hull, -Lh * 0.4, Lh * min(fb, 0.4), a - 0.16, 0.08, 'glow_r', lift=0.2)
    # dorsal citadel in tiers, with a bridge
    tiers, tx, tl, tw = R.randint(2, 4), -Lh * R.uniform(0.02, 0.14), Lh * R.uniform(0.22, 0.32), W * 0.46
    z = hull.sec(tx)[2] * 0.88
    if R.random() < 0.3:
        tiers = 0
        slab([(-Lh * 0.45, -W * 0.95), (Lh * 0.3, -W * 0.6), (Lh * 0.3, W * 0.6), (-Lh * 0.45, W * 0.95)], z + 0.6, z + 1.8, hm2, bevel=0.2)
        for q in range(14):
            k.box((-Lh * 0.42 + q * Lh * 0.05, 0, z + 1.85), (Lh * 0.02, 0.5, 0.1), 'lamp' if LIT else 'grey')
        z += 1.8
        tl *= 0.35
        tw *= 0.4
    for i in range(tiers):
        th = 3.4 - i * 0.3
        kk = [(tx - tl / 2, tw * 0.8, th / 2, z + th / 2, 4), (tx - tl / 2 + 3, tw, th / 2, z + th / 2, 5), (tx + tl / 2 - 6, tw, th / 2, z + th / 2, 5), (tx + tl / 2, tw * 0.55, th / 2, z + th / 2, 3.5)]
        tier = loft(kk, hm2 if i % 2 else hm, seg=36, sharp=35)
        for a in (0.0, PI):
            windows_loft(tier, tx - tl / 2 + 4, tx + tl / 2 - 7, a, int(tl / 2.2), w=0.8, h=0.45)
        greeble_loft(tier, tx - tl / 2 + 2, tx + tl / 2 - 4, int(tl * 1.6), a0=PI * 0.3, span=PI * 0.4, hmax=1.4)
        z += th
        tl *= 0.72
        tw *= 0.74
        tx += Lh * 0.012
    k.box((tx + tl * 0.3, 0, z + 1.0), (tl * 0.55, tw * 1.7, 2.0), hm, bevel=0.3)
    k.box((tx + tl * 0.58, 0, z + 1.1), (0.3, tw * 1.5, 0.9), 'glass' if LIT else 'glass_dark')
    mast((tx, 0, z + 2), 12.0)
    with k.xf(move(tx - tl * 0.2, 0, z + 2) @ orient((0, 0, 0), (0.2, 0.3, 0.93))):
        C.dish(3.2, 2.4)
    # guns
    nt = R.randint(3, 6)
    for i in range(nt):
        x = Lh * (fb - 0.1 * i) if i < 3 else -Lh * (0.22 + 0.07 * (i - 3))
        if abs(x - tx) < Lh * 0.16 and i >= 2:
            x = -Lh * (0.3 + 0.05 * i)
        turret(hull.frame(x, PI / 2), r=R.uniform(2.6, 3.6), barrels=R.choice([2, 2, 3]), blen=R.uniform(9, 15))
    for M in SIDES:
        with k.xf(M):
            for i in range(R.randint(2, 4)):
                turret(hull.frame(Lh * (0.18 - 0.12 * i), 0.5), r=1.8, barrels=1, blen=7.0)
    # ventral keel and aft fins
    kz = -hull.sec(0)[2]
    slab([(-Lh * 0.36, 0.5), (-Lh * 0.36, -0.5), (Lh * 0.2, -0.5), (Lh * 0.2, 0.5)], kz - R.uniform(4, 9), kz + 1, hm, bevel=0.15)
    fin, sw = R.uniform(14, 30), R.uniform(0.3, 0.9)
    for M in SIDES:
        with k.xf(M):
            y0 = hull.sec(-Lh * 0.36)[1] * 0.9
            for dz, tilt in ((0, R.uniform(-0.25, 0.45)),) + (((0, -0.9),) if R.random() < 0.5 else ()):
                with k.xf(move(-Lh * 0.36, y0, 0) @ rotX(tilt)):
                    slab([(-12, 0), (16, 0), (16 - fin * sw - 6, fin), (-12 - fin * sw * 0.4, fin)], -0.45, 0.45, hm2, bevel=0.12)
                    slab([(-11, 1.5), (-9, 1.5), (-9 - fin * sw * 0.4, fin - 1), (-11 - fin * sw * 0.4, fin - 1)], 0.45, 0.6, acc)
    # a sponson on each side with its own engine
    for M in SIDES:
        with k.xf(M @ move(0, W * 0.98, -H * 0.15)):
            sl = Lh * 0.36
            sp = loft(resample([(-Lh * 0.47, W * 0.17, H * 0.45, 0, 3), (-Lh * 0.47 + sl * 0.5, W * 0.21, H * 0.52, 0, 3), (-Lh * 0.47 + sl, 0.4, 0.4, 0, 2)], 5), hm2, seg=28)
            plates(sp, -Lh * 0.45, -Lh * 0.47 + sl * 0.7, 0.3, PI - 0.3, 6, 3, [hm, hm2], th=0.3)
            engine(-Lh * 0.47 - 3.2, 0, 0, min(W * 0.15, H * 0.42), glow='glow_r')
            k.box((-Lh * 0.3, -W * 0.14, 0), (sl * 0.5, W * 0.3, H * 0.3), hm, bevel=0.2)
    # main engines across the stern, in a shroud
    ne = R.randint(2, 5)
    er = min(H * 0.6, W * 1.5 / ne * 0.48)
    k.box((-Lh / 2 - 1.5, 0, 0), (3.0, W * 1.36, H * 1.3), hm2, bevel=0.4)
    for i in range(ne):
        engine(-Lh / 2 - 3 - er * 1.4, (i - (ne - 1) / 2) * W * 1.3 / ne, 0, er, glow='glow_r')
    greeble_loft(hull, -Lh * 0.46, -Lh * 0.3, 220, a0=0.4, span=PI - 0.8, hmax=1.6, big=1.3)
    greeble_loft(hull, -Lh * 0.3, Lh * fb, 260, a0=PI + 0.5, span=PI - 1.0, hmax=1.0)
    if dmg:
        guts(hull, -Lh * 0.46, Lh * 0.4, 10.0)
    return anchors


# ------------------------------------------------------------------ maker 3: grown, finned ships of unknown make
def mk_manta(R, dmg):
    Lh = R.uniform(130, 230)
    W, H = Lh * R.uniform(0.11, 0.17), Lh * R.uniform(0.035, 0.055)
    nose = R.choice([0.3, 0.55, 0.8])
    plan = R.choice(['manta', 'manta', 'ray', 'squid'])
    skin, vein = R.choice([('chitin', 'vein'), ('chitin', 'vein'), ('chitin_r', 'vein_o'), ('chitin_p', 'vein_w')])
    if plan == 'ray':
        W, H = W * 1.7, H * 0.8
    elif plan == 'squid':
        W = W * 0.42
        H = W * 0.85
    keys = [(-Lh / 2, W * 0.3, H * 0.5, 0, 2), (-Lh * 0.36, W * 0.8, H * 0.9, 0, 2.2), (-Lh * 0.1, W, H, H * 0.1, 2.3), (Lh * 0.2, W * 0.7, H * 0.85, H * 0.2, 2.2),
            (Lh * 0.4, W * 0.32 * nose + W * 0.08, H * 0.5, H * 0.15, 2), (Lh / 2, 0.4, 0.3, 0, 2)]
    hull = loft(resample(keys, 7), skin, seg=64, sharp=60)
    anchors = [(hull.at(Lh * t, a)[0], W * 0.6) for t, a in ((0.15, 1.3), (-0.15, 0.6), (-0.3, 2.3), (0.0, 4.6))]
    nr = int(Lh / 4.5)
    for i in range(nr):
        x = -Lh * 0.44 + i * Lh * 0.84 / nr
        rib(hull, x, 0.7, 'chitin2', lift=1.012, seg=64)
    # wings: lofts whose own axis runs out and back
    span, sweep = Lh * R.uniform(0.28, 0.5), R.uniform(0.35, 0.9)
    nw = R.choice([1, 1, 2])
    if plan == 'ray':
        span, sweep = span * 1.3, sweep * 0.4
    elif plan == 'squid':
        nw = 0
        for M in SIDES:                                  # mantle fins near the bow
            with k.xf(M @ move(Lh * 0.25, W * 0.6, 0) @ rotZ(PI / 2 + 0.9)):
                fn = loft(resample([(0, Lh * 0.12, H * 0.2, 0, 2), (Lh * 0.14, Lh * 0.07, H * 0.12, 0, 2), (Lh * 0.22, 0.3, 0.15, 0, 2)], 5), skin, seg=32, sharp=60)
                for j in range(6):
                    rib(fn, Lh * (0.02 + 0.03 * j), 0.4, 'chitin2', lift=1.03, seg=32)
        for i in range(R.randint(6, 10)):                # long trailing arms
            a = i * TAU / 8 + 0.3
            p0 = hull.at(-Lh * 0.46, a)[0]
            ln = Lh * R.uniform(0.5, 1.0)
            pts = [tuple(p0)] + [(p0.x - ln * j / 6, p0.y * (1 + j * 0.5) + math.sin(j * 1.3 + i) * W * 0.5, p0.z * (1 + j * 0.5) + math.cos(j * 1.1 + i * 2) * W * 0.5) for j in range(1, 7)]
            for q, f in enumerate((1.0, 0.85, 0.7, 0.55, 0.4, 0.25)):
                k.tube(pts[q], pts[q + 1], W * 0.09 * f, 'chitin2', seg=8, r2=W * 0.09 * (f - 0.15))
                k.sphere(pts[q + 1], W * 0.09 * (f - 0.15) * 1.03, 'chitin2', seg=8, rings=4)
                if q % 2 == 0:
                    k.sphere(pts[q + 1], W * 0.09 * (f - 0.15) * 1.3, vein if LIT else 'dark', seg=6, rings=3, sx=0.3)
    if R.random() < 0.45:                                # a dorsal sail
        with k.xf(rotX(PI / 2)):
            sh = Lh * R.uniform(0.05, 0.11)
            slab([(-Lh * 0.3, H * 0.7), (Lh * 0.12, H * 0.7), (-Lh * 0.14, H * 0.7 + sh), (-Lh * 0.33, H * 0.7 + sh * 0.8)], -0.3, 0.3, 'chitin2', bevel=0.1)
            slab([(-Lh * 0.3, H * 0.7 + sh * 0.2), (-Lh * 0.02, H * 0.7 + sh * 0.2), (-Lh * 0.16, H * 0.7 + sh * 0.85), (-Lh * 0.31, H * 0.7 + sh * 0.7)], -0.36, 0.36, skin)
    for M in SIDES:
        for wi in range(nw):
            xr = -Lh * 0.08 - wi * Lh * 0.24
            sc = 1.0 - wi * 0.35
            with k.xf(M @ move(xr, W * 0.55, H * 0.1) @ rotZ(PI / 2 + sweep) @ rotX(R.uniform(-0.12, 0.2))):
                ch = Lh * 0.17 * sc
                wing = loft(resample([(0, ch, H * 0.5, 0, 2), (span * 0.3 * sc, ch * 0.75, H * 0.36, 0, 2), (span * 0.75 * sc, ch * 0.38, H * 0.2, 0, 2), (span * sc, 0.3, 0.15, 0, 2)], 6), skin, seg=40, sharp=60)
                for j in range(9):
                    rib(wing, span * sc * (0.08 + 0.1 * j), 0.5, 'chitin2', lift=1.02, seg=40)
                for a in (0.0, PI):
                    hull_line(wing, 2, span * sc * 0.95, a, 0.07, vein if LIT else 'dark', lift=0.1, step=2.0)
                anchors.append((k.M @ Vector((span * sc * 0.5, 0, 0)), ch * 0.7))
    # glow veins along the body, sensor blisters, barbels, tail spines
    for a in (0.35, PI - 0.35, PI / 2, PI + 0.5, TAU - 0.5):
        hull_line(hull, -Lh * 0.42, Lh * 0.42, a, 0.09, vein if LIT else 'dark', lift=0.12)
    for i in range(R.randint(3, 7)):
        x = Lh * (0.36 - i * 0.06)
        for M in SIDES:
            with k.xf(M @ hull.frame(x, 0.9)):
                k.sphere((0, 0.2, 0), 1.2 - i * 0.08, 'glass_dark', seg=18, rings=10)
    for M in SIDES:
        with k.xf(M):
            for i in range(R.randint(1, 3)):
                p0 = hull.at(Lh * 0.44, 0.3 + i * 0.5)[0]
                pts = [tuple(p0), (p0.x + 8, p0.y + 3 + i, p0.z - 1), (p0.x + 17, p0.y + 9 + i * 3, p0.z - 4), (p0.x + 22, p0.y + 17 + i * 4, p0.z - 9)]
                k.pipe(pts, 0.22, 'chitin2', seg=6)
    for i in range(R.randint(3, 7)):
        a = PI / 2 + (i - 3) * 0.32
        p0 = hull.at(-Lh * 0.44, a)[0]
        k.tube(tuple(p0), (p0.x - R.uniform(18, 40), p0.y * 1.6, p0.z * 2.2 + 3), 0.6, 'chitin2', seg=8, r2=0.04)
    # vents instead of bells
    nv = R.randint(3, 7)
    for i in range(nv):
        y = (i - (nv - 1) / 2) * W * 0.5 / nv * 2
        with k.xf(move(-Lh / 2 - 1.0, y, 0)):
            loft([(-3.0, W * 0.5 / nv * 0.8, H * 0.34, 0, 4), (2.5, W * 0.5 / nv * 0.7, H * 0.3, 0, 4)], 'chitin2', seg=20, caps=False)
            loft([(-2.0, W * 0.5 / nv * 0.62, H * 0.24, 0, 4), (-1.9, W * 0.5 / nv * 0.62, H * 0.24, 0, 4)], vein if LIT else 'black', seg=20)
    greeble_loft(hull, -Lh * 0.4, Lh * 0.35, 160, a0=PI * 0.35, span=PI * 0.3, hmax=0.6, mats=['chitin2', 'dark', 'chitin2'])
    if dmg:
        guts(hull, -Lh * 0.44, Lh * 0.4, 8.0)
    return anchors


_extra('panel', 'gun_s', (0.3, 0.26, 0.19), (0.24, 0.21, 0.15), size=(5.2, 2.6), metal=0.5, rough=0.5, seam=0.035, seam_mul=0.3, grime=0.45)
_extra('panel', 'gun_s2', (0.4, 0.35, 0.26), (0.33, 0.29, 0.21), size=(2.6, 1.3), metal=0.5, rough=0.45, seam=0.03, grime=0.4)
_extra('panel', 'gun_w', (0.42, 0.44, 0.47), (0.35, 0.37, 0.4), size=(5.2, 2.6), metal=0.6, rough=0.4, seam=0.035, seam_mul=0.3, grime=0.35)
_extra('panel', 'gun_w2', (0.56, 0.58, 0.61), (0.48, 0.5, 0.53), size=(2.6, 1.3), metal=0.6, rough=0.38, seam=0.03, grime=0.3)
_extra('panel', 'chitin_r', (0.2, 0.035, 0.03), (0.14, 0.025, 0.03), size=(7.0, 1.1), metal=0.6, rough=0.3, seam=0.02, seam_mul=0.5, grime=0.25, coat=0.6, wob=0.03)
_extra('panel', 'chitin_p', (0.5, 0.46, 0.36), (0.42, 0.38, 0.3), size=(7.0, 1.1), metal=0.3, rough=0.35, seam=0.02, seam_mul=0.5, grime=0.35, coat=0.5, wob=0.03)
_extra('emit', 'vein_o', (1.0, 0.45, 0.1), 3.0)
_extra('emit', 'vein_w', (0.8, 0.9, 1.0), 3.0)
_extra('plain', 'ice', (0.3, 0.45, 0.6), rough=0.08, metal=0.4, rvar=0.05, grime=0.05, coat=1.0)
_extra('plain', 'ice2', (0.6, 0.75, 0.9), rough=0.12, metal=0.5, rvar=0.08, grime=0.08, coat=0.6)
_extra('plain', 'amberc', (0.35, 0.16, 0.02), rough=0.1, metal=0.5, rvar=0.05, grime=0.05, coat=1.0)
_extra('plain', 'amberc2', (0.7, 0.4, 0.08), rough=0.14, metal=0.6, rvar=0.08, grime=0.08, coat=0.6)
_extra('plain', 'patch_y', (0.45, 0.33, 0.06), rough=0.6, grime=0.6)
_extra('panel', 'patch_b', (0.07, 0.2, 0.22), (0.05, 0.15, 0.17), size=(2.0, 1.2), rough=0.6, grime=0.7)
_extra('plain', 'chrome', (0.8, 0.8, 0.83), rough=0.14, metal=1.0, rvar=0.08, grime=0.1)
_extra('panel', 'ivory', (0.78, 0.75, 0.66), (0.7, 0.67, 0.6), size=(3.0, 1.5), rough=0.45, seam=0.025, seam_mul=0.5, grime=0.25)
_extra('panel', 'bronze', (0.42, 0.24, 0.09), (0.34, 0.19, 0.07), size=(2.4, 1.2), metal=1.0, rough=0.34, seam=0.03, grime=0.45)
_extra('plain', 'verdi', (0.1, 0.3, 0.25), rough=0.7, metal=0.3, grime=0.5, bump=0.004)
_extra('emit', 'glow_a', (1.0, 0.55, 0.12), 5.0)
_extra('panel', 'teal', (0.04, 0.22, 0.25), (0.03, 0.17, 0.2), size=(3.0, 1.6), rough=0.5, grime=0.3)
_extra('plain', 'obsid', (0.07, 0.05, 0.15), rough=0.1, metal=0.3, rvar=0.05, grime=0.05, coat=1.0)
_extra('plain', 'facet', (0.3, 0.18, 0.55), rough=0.14, metal=0.7, rvar=0.08, grime=0.1, coat=0.6)
_extra('emit', 'ameth', (0.55, 0.25, 1.0), 4.0)


def round_keys(prof, p=2):
    return [(x, r, r, 0, p) for x, r in prof]


# ------------------------------------------------------------------ maker 4: patched traders
def mk_trader(R, dmg):
    nb, twin = R.randint(2, 4), R.random() < 0.3
    w0, h0 = R.uniform(7, 12), R.uniform(5, 8)
    lens = [R.uniform(22, 38) for _ in range(nb)]
    x0 = -(sum(lens) + 2 * nb) / 2
    anchors, top = [], None
    for oy in ((-1, 1) if twin else (0,)):
        xx = x0
        with k.xf(move(0, oy * (w0 + 5), 0)):
            for i, ln in enumerate(lens):
                w, h, p = w0 * R.uniform(0.75, 1.2), h0 * R.uniform(0.8, 1.15), R.choice([5, 7, 9])
                blk = loft(resample([(xx, w * 0.85, h * 0.85, 0, p), (xx + 2, w, h, 0, p), (xx + ln - 2, w, h, 0, p), (xx + ln, w * 0.85, h * 0.85, 0, p)], 3),
                           R.choice(['rust', 'iron', 'rust']), seg=40, sharp=35)
                plates(blk, xx + 2, xx + ln - 2, 0, TAU, int(ln / 3.5), 14, ['rust', 'iron', 'patch_y', 'patch_b', 'grey'], th=0.22, skip=0.55)
                greeble_loft(blk, xx + 2, xx + ln - 2, int(ln * 3), hmax=1.2, mats=['grey', 'dark', 'steel', 'rust', 'gold'])
                for a in (0.15, PI - 0.15):
                    windows_loft(blk, xx + 3, xx + ln - 3, a, int(ln / 2.5))
                for a in (1.0, 2.2, 4.0, 5.4):
                    hull_line(blk, xx + 1, xx + ln - 1, a, R.choice([0.18, 0.25, 0.35]), R.choice(['steel', 'gold', 'orange', 'grey']), lift=0.3)
                if dmg:
                    guts(blk, xx, xx + ln, 8.0)
                anchors.append((k.M @ Vector((xx + ln / 2, 0, h * 0.5)), max(w, h) * 0.8))
                k.can(xx + ln - 0.5, xx + ln + 2.5, min(w, h) * 0.5, 'grey_p', seg=20)
                top = (xx + ln / 2, h)
                xx += ln + 2
            bow = loft(resample([(xx - 2, w0 * 0.6, h0 * 0.6, 0, 4), (xx + 6, w0 * 0.5, h0 * 0.45, 0, 3), (xx + 14, 0.8, 0.6, -h0 * 0.2, 2)], 4), 'iron', seg=32)
            windows_loft(bow, xx + 1, xx + 8, PI / 2 - 0.5, 4, w=1.2, h=0.6)
            windows_loft(bow, xx + 1, xx + 8, PI / 2 + 0.5, 4, w=1.2, h=0.6)
            k.box((x0 - 1.5, 0, 0), (3, w0 * 1.5, h0 * 1.5), 'iron', bevel=0.3)
            ne = R.randint(1, 3)
            for e in range(ne):
                engine(x0 - 3 - h0 * 0.5, (e - (ne - 1) / 2) * w0 * 1.4 / ne, 0, min(h0 * 0.55, w0 * 0.6 / ne))
    xe = -x0
    if twin:
        for t in (-0.3, 0.0, 0.3):
            k.box((xe * t * 1.6, 0, 0), (6, w0 * 2 + 10, 2.5), 'iron', bevel=0.2)
            C.girder((xe * t * 1.6 + 5, -w0 - 5, 2), (xe * t * 1.6 + 5, w0 + 5, 2), size=2.0, bay=3.0)
    bz = top[1]
    bx = R.choice([-xe * 0.5, 0.0, xe * 0.5])
    th = R.uniform(4, 14)
    k.box((bx, 0, bz + th / 2), (9, w0 * 0.9, th), 'rust', bevel=0.25)
    k.box((bx + 1, 0, bz + th + 1.6), (11, w0 * 1.2, 3.2), 'iron', bevel=0.3)
    k.box((bx + 6.6, 0, bz + th + 1.9), (0.3, w0 * 1.05, 1.1), 'glass' if LIT else 'glass_dark')
    mast((bx - 2, 0, bz + th + 3), 10.0)
    with k.xf(move(bx - 3, w0 * 0.3, bz + th + 3.2) @ orient((0, 0, 0), (0.3, 0.2, 0.93))):
        C.dish(2.4, 2.0)
    np_ = R.randint(0, 2)
    for M in SIDES:
        with k.xf(M):
            for q in range(np_):
                py, pz, pr = w0 * (2.2 if twin else 1.0) + 9, (q - (np_ - 1) / 2) * 12, R.uniform(2.6, 4)
                with k.xf(move(-xe * 0.55, py, pz)):
                    pod = loft(resample(round_keys([(-12, pr * 0.8), (-4, pr), (8, pr * 0.9), (14, 0.5)]), 4), 'iron', seg=28)
                    greeble_loft(pod, -10, 8, 40, hmax=0.6)
                    engine(-12 - pr * 1.1, 0, 0, pr * 0.8)
                k.box((-xe * 0.55, py / 2 + w0 * 0.3, pz), (5, py - w0 * 0.5, 1.2), 'rust', bevel=0.15)
            if R.random() < 0.6:
                radiator(-xe * 0.3, xe * 0.1, w0 * (2.2 if twin else 1.0) + 1, R.uniform(8, 16), -h0 * 0.4, 'cc')
    return anchors


# ------------------------------------------------------------------ maker 5: needle couriers
def mk_needle(R, dmg):
    Lh, rm, twin = R.uniform(140, 260), R.uniform(4.5, 9), R.random() < 0.25
    skin = R.choice(['chrome', 'ivory', 'ivory', 'white'])
    anchors = []

    def one():
        prof = [(-Lh / 2, rm * 0.55), (-Lh * 0.42, rm * 0.9), (-Lh * 0.2, rm), (Lh * 0.1, rm * 0.85), (Lh * 0.32, rm * 0.45), (Lh * 0.45, rm * 0.16), (Lh / 2 + R.uniform(0, 20), 0.1)]
        hull = loft(resample(round_keys(prof), 6), skin, seg=48, sharp=50)
        for _ in range(R.randint(3, 7)):
            rib(hull, Lh * R.uniform(-0.4, 0.35), R.uniform(0.8, 4), R.choice(['blue', 'crimson', 'chrome', 'dark']), lift=1.008, seg=48)
        for a in (0.3, PI - 0.3, PI + 0.4, TAU - 0.4):
            windows_loft(hull, -Lh * 0.15, Lh * 0.25, a, int(Lh / 6), w=0.7, h=0.4)
        greeble_loft(hull, -Lh * 0.46, -Lh * 0.2, 140, hmax=0.8, mats=['steel', 'grey', 'gold', 'dark'])
        greeble_loft(hull, -Lh * 0.2, Lh * 0.3, 90, a0=PI * 1.2, span=PI * 0.6, hmax=0.5, mats=['steel', 'grey'])
        for a in (0.9, 2.5, 4.2, 5.6):
            hull_line(hull, -Lh * 0.44, Lh * 0.1, a, 0.16, R.choice(['steel', 'gold', 'chrome']), lift=0.2)
        nf, fl, fs = R.randint(3, 5), R.uniform(14, 34), R.uniform(8, 20)
        for i in range(nf):
            with k.xf(rotX(i * TAU / nf + 0.4) @ move(-Lh * 0.4, rm * 0.8, 0)):
                slab([(-10, 0), (fl, 0), (fl * 0.3 - 4, fs), (-13, fs)], -0.25, 0.25, skin, bevel=0.08)
                slab([(-12, fs - 1.2), (fl * 0.3 - 5, fs - 1.2), (fl * 0.3 - 5, fs - 0.2), (-12, fs - 0.2)], 0.25, 0.4, 'crimson')
                k.sphere((-13, fs, 0), 0.4, 'navG' if LIT else 'dark', seg=8, rings=5)
        er = rm * 0.6
        engine(-Lh / 2 - er * 1.3, 0, 0, er)
        for i in range(R.choice([0, 3, 4])):
            a = i * TAU / 4 + 0.78
            engine(-Lh / 2 + 2, math.cos(a) * rm * 1.1, math.sin(a) * rm * 1.1, er * 0.35)
        if R.random() < 0.5:
            xr, Rr = Lh * R.uniform(-0.1, 0.15), rm * R.uniform(2.2, 3.4)
            k.torus(xr, Rr, 1.9, 'ivory', seg=64, tseg=12)
            for i in range(4):
                k.tube(P(xr, rm * 0.8, i * TAU / 4), P(xr, Rr - 1.5, i * TAU / 4), 0.6, 'steel', seg=8)
            for i in range(24):
                with k.xf(rotX(i * TAU / 24) @ move(xr, Rr + 1.85, 0)):
                    k.box((0, 0, 0), (0.9, 0.1, 0.5), 'glass' if LIT else 'glass_dark')
        for i in range(R.randint(1, 4)):
            a = R.uniform(0, TAU)
            p0 = hull.at(Lh * 0.3, a)[0]
            k.tube(tuple(p0), (p0.x + R.uniform(10, 30), p0.y * 4, p0.z * 4), 0.08, 'steel', seg=5)
        if dmg:
            guts(hull, -Lh * 0.44, Lh * 0.3, 8.0)
        for t, a in ((0.1, 1.3), (-0.2, 0.5), (-0.35, 3.0)):
            anchors.append((k.M @ hull.at(Lh * t, a)[0], rm * 1.4))

    if twin:
        for s in (-1, 1):
            with k.xf(move(0, s * rm * 2.6, 0)):
                one()
        for t in (-0.3, -0.1, 0.1):
            k.box((Lh * t, 0, 0), (5, rm * 3.6, 1.6), skin, bevel=0.2)
    else:
        one()
    return anchors


# ------------------------------------------------------------------ maker 6: bubble habitats
def mk_bubble(R, dmg):
    n, layout = R.randint(3, 7), R.choice(['line', 'line', 'ring', 'cluster'])
    cs = []
    if layout == 'line':
        x = 0.0
        for i in range(n):
            r = R.uniform(8, 17)
            cs.append((Vector((x + r, 0, 0)), r))
            x += 2 * r + R.uniform(2, 6)
    elif layout == 'ring':
        Rr, r = n * 6 + 8, R.uniform(8, 12)
        cs = [(Vector((0, math.cos(i * TAU / n) * Rr, math.sin(i * TAU / n) * Rr)), r) for i in range(n)]
    else:
        cs = [(Vector((0, 0, 0)), R.uniform(11, 17))]
        tries = 0
        while len(cs) < n and tries < 200:
            tries += 1
            c0, r0 = R.choice(cs)
            r = R.uniform(7, 13)
            d = Vector((R.uniform(-1, 1), R.uniform(-1, 1), R.uniform(-0.7, 0.7))).normalized()
            c = c0 + d * (r0 + r + 2)
            if all((c - c1).length > r + r1 + 1 for c1, r1 in cs):
                cs.append((c, r))
    mid = sum((c for c, r in cs), Vector()) / len(cs)
    cs = [(c - mid, r) for c, r in cs]
    anchors = []
    for c, r in cs:
        with k.xf(move(*c)):
            m = 14
            L = loft([(-r * math.cos(PI * i / m), r * math.sin(PI * i / m), r * math.sin(PI * i / m), 0, 2) for i in range(m + 1)],
                     R.choice(['white', 'white_m', 'ivory', 'silver', 'gold', 'white']), seg=44, caps=False, sharp=60)
            for xr in (-r * 0.5, 0, r * 0.5):
                rib(L, xr, 0.6, 'grey', lift=1.01)
            for a in [j * TAU / 6 + 0.3 for j in range(6)]:
                windows_loft(L, -r * 0.6, r * 0.6, a, int(r * 0.8))
            greeble_loft(L, -r * 0.8, r * 0.8, int(r * 7), hmax=0.9, mats=['grey', 'white_s', 'gold', 'dark', 'silver'])
            with k.xf(L.frame(0, R.uniform(0, TAU))):
                C.rcs_quad()
            if dmg:
                guts(L, -r * 0.8, r * 0.8, 5.0)
        anchors.append((c, r * 0.9))
    if layout == 'ring':
        for i in range(n):
            a, b = cs[i][0], cs[(i + 1) % n][0]
            k.tube(tuple(a), tuple(b), 2.2, 'white_s', seg=16)
            k.tube((0, 0, 0), tuple(a), 0.8, 'steel', seg=8)
        k.can(-14, 14, 4, 'grey_p', seg=24)
        hub = Vector((0, 0, 0))
    else:
        for i in range(1, len(cs)):
            j = min(range(i), key=lambda q: (cs[q][0] - cs[i][0]).length)
            k.tube(tuple(cs[i][0]), tuple(cs[j][0]), 2.4, 'white_s', seg=16)
            C.girder(tuple(cs[i][0] + Vector((0, 0, 3))), tuple(cs[j][0] + Vector((0, 0, 3))), size=1.6, bay=2.5)
        hub = min(cs, key=lambda q: q[0].x)[0]
    xa = min(c.x - r for c, r in cs)
    k.tube(tuple(hub), (xa - 10, hub.y, hub.z), 2.0, 'grey_p', seg=16)
    tank(xa - 26, xa - 6, 4.5, hub.y, hub.z, R.choice(['gold', 'silver']))
    C.girder((xa - 26, hub.y, hub.z), (xa - 34, hub.y, hub.z), size=5.0, bay=4.0)
    for i in range(R.randint(3, 4)):
        a = i * TAU / 4
        engine(xa - 36, hub.y + math.cos(a) * 3.4, hub.z + math.sin(a) * 3.4, 1.9)
    sp = R.uniform(18, 34)
    for M in SIDES:
        with k.xf(M @ move(0, 0, hub.z)):
            radiator(xa - 30, xa - 10, 6 + abs(hub.y), sp, 0, R.choice(['blue', 'cc', 'radw']), n=5)
    c0, r0 = max(cs, key=lambda q: q[0].z + q[1])
    mast((c0.x, c0.y, c0.z + r0), 9.0)
    with k.xf(move(c0.x + 3, c0.y, c0.z + r0 + 1.5) @ orient((0, 0, 0), (0.3, 0.3, 0.9))):
        C.dish(3.0, 2.4)
    return anchors


# ------------------------------------------------------------------ maker 7: bronze radial craft
def mk_radial(R, dmg):
    n, Lh = R.randint(3, 6), R.uniform(70, 150)
    rb = Lh * R.uniform(0.07, 0.12)
    skin, trim = R.choice([('bronze', 'verdi'), ('bronze', 'verdi'), ('chrome', 'blue'), ('ivory', 'crimson'), ('teal', 'chitin2')])
    form = R.choice(['spindle', 'bell', 'double'])
    prof = {'spindle': [(-Lh / 2, rb * 0.6), (-Lh * 0.3, rb), (Lh * 0.1, rb * 0.9), (Lh * 0.35, rb * 0.5), (Lh / 2, 0.3)],
            'bell': [(-Lh / 2, rb * 1.7), (-Lh * 0.38, rb * 1.5), (-Lh * 0.2, rb * 0.8), (Lh * 0.1, rb * 0.9), (Lh * 0.35, rb * 0.5), (Lh / 2, 0.3)],
            'double': [(-Lh / 2, rb * 0.5), (-Lh * 0.3, rb * 1.2), (-Lh * 0.08, rb * 0.45), (Lh * 0.15, rb * 1.05), (Lh * 0.38, rb * 0.5), (Lh / 2, 0.3)]}[form]
    hull = loft(resample(round_keys(prof), 6), skin, seg=48, sharp=50)
    for _ in range(R.randint(4, 9)):
        rib(hull, R.uniform(-Lh * 0.42, Lh * 0.3), R.uniform(0.6, 2), R.choice([trim, trim, 'dark']), lift=1.02, seg=48)
    for a in [j * TAU / n for j in range(n)]:
        windows_loft(hull, -Lh * 0.1, Lh * 0.3, a, int(Lh / 7), w=0.8, h=0.8)
    k.sphere((Lh * 0.36, 0, 0), rb * 0.52, 'glass_dark', seg=28, rings=14)
    greeble_loft(hull, -Lh * 0.44, Lh * 0.2, 180, hmax=0.8, mats=['chitin2', trim, 'dark', 'steel'])
    Rp, pl, px, pr = rb * R.uniform(2.5, 4.5), Lh * R.uniform(0.3, 0.6), Lh * R.uniform(-0.3, 0.1), rb * R.uniform(0.3, 0.5)
    style, two = R.randint(0, 2), R.random() < 0.3
    anchors = [(hull.at(Lh * t, a)[0], rb * 1.3) for t, a in ((0.1, 1.2), (-0.2, 3.0), (-0.35, 5.0))]
    for ring in range(2 if two else 1):
        for i in range(n):
            a = i * TAU / n + PI / 2 + ring * PI / n
            q, rp = px + ring * Lh * 0.28, Rp * (1 - ring * 0.3)
            with k.xf(rotX(a)):
                with k.xf(move(q, rp, 0)):
                    if style == 2:
                        slab([(-pl / 2, -pr), (pl / 2, -pr * 0.2), (pl / 2, pr * 0.9), (-pl * 0.2, pr * 2.6), (-pl / 2, pr * 2.2)], -0.4, 0.4, skin, bevel=0.12)
                        slab([(-pl * 0.45, -pr * 0.5), (pl * 0.3, pr * 0.1), (-pl * 0.2, pr * 1.9), (-pl * 0.45, pr * 1.7)], -0.5, 0.5, trim, bevel=0.06)
                        k.tube((-pl / 2, pr * 2.3, 0), (-pl * 0.2, pr * 2.7, 0), 0.22, 'glow_a' if LIT else 'dark', seg=6)
                    else:
                        loft(resample(round_keys([(-pl / 2, pr * 0.5), (-pl * 0.2, pr), (pl * 0.3, pr * 0.8), (pl / 2, 0.2)]), 5), skin, seg=28)
                    for j in range(int(pl / 3)):
                        if style == 0 or (style == 1 and j % 2):
                            k.torus(-pl * 0.4 + j * 2.6, pr * 1.3, 0.3, trim if j % 2 else 'chitin2', seg=24, tseg=6)
                    k.lathe([(-pl / 2 - 0.1, pr * 0.45), (-pl / 2 - 0.1, 0)], 'glow_a' if LIT else 'black', seg=16)
                k.tube((q - pl * 0.2, rb * 0.8, 0), (q - pl * 0.1, rp - pr, 0), 0.5, skin, seg=8)
                k.tube((q + pl * 0.2, rb * 0.6, 0), (q + pl * 0.1, rp - pr, 0), 0.35, trim, seg=8)
                if ring == 0:
                    slab([(-Lh * 0.46, rb * 0.6), (-Lh * 0.2, rb * 0.8), (-Lh * 0.42, rb * R.uniform(1.8, 3))], -0.2, 0.2, trim, bevel=0.06)
            anchors.append((rotX(a) @ Vector((q, rp, 0)), pr * 2.5))
    if R.random() < 0.5:
        k.torus(px, Rp, 0.7, skin, seg=72, tseg=8)
    engine(-Lh / 2 - rb * 0.8, 0, 0, rb * 0.6, glow='glow_a')
    if dmg:
        guts(hull, -Lh * 0.44, Lh * 0.3, 7.0)
    return anchors


# ------------------------------------------------------------------ maker 8: open-frame tugs, miners and cranes
def mk_lattice(R, dmg):
    Lh, W, H = R.uniform(60, 130), R.uniform(16, 30), R.uniform(12, 22)
    for sy in (-1, 1):
        for sz in (-1, 1):
            C.girder((-Lh / 2, sy * W / 2, sz * H / 2), (Lh / 2, sy * W / 2, sz * H / 2), size=2.4, bay=4.0, rc=0.2, rd=0.1)
            k.box((Lh / 2 - 2, sy * W / 2, sz * H / 2), (4, 3, 3), 'hazard', bevel=0.1)
    nx = max(2, int(Lh / 14))
    for i in range(nx + 1):
        x = -Lh / 2 + i * Lh / nx
        for s in (-1, 1):
            C.girder((x, s * W / 2, -H / 2), (x, s * W / 2, H / 2), size=1.6, bay=3.0)
            C.girder((x, -W / 2, s * H / 2), (x, W / 2, s * H / 2), size=1.6, bay=3.0)
    nt = R.randint(1, 3)
    tr = min(W, H) * (0.36 if nt == 1 else 0.22)
    for i in range(nt):
        a = i * TAU / nt
        oy, oz = (0, 0) if nt == 1 else (math.cos(a) * tr * 1.15, math.sin(a) * tr * 1.15)
        tank(-Lh * 0.42, Lh * R.uniform(-0.05, 0.15), tr, oy, oz, R.choice(['gold', 'silver', 'tank', 'orange']))
    kind = R.choice(['tug', 'miner', 'crane'])
    cy, cz = R.choice([-1, 0, 1]) * W * 0.3, H * R.choice([-0.2, 0.2, 0.5])
    with k.xf(move(Lh / 2 + 1, cy, cz)):
        cab = loft(resample([(0, 3.5, 3.0, 0, 4), (3, 5.5, 4.2, 0, 4), (13, 5.5, 4.2, 0, 3.5), (18, 2.5, 2.0, 0.6, 3)], 4), R.choice(['hazard', 'white', 'orange']), seg=36)
        for a in (0.4, PI - 0.4):
            windows_loft(cab, 4, 14, a, 6, rows=2)
        windows_loft(cab, 13.5, 17, PI / 2, 3, w=1.2, h=0.7)
        greeble_loft(cab, 2, 13, 70, hmax=0.9, mats=['grey', 'dark', 'steel', 'gold'])
        mast(tuple(cab.at(8, PI / 2)[0]), 7.0)
        if dmg:
            guts(cab, 1, 16, 4.0)
    anchors = [(Vector((Lh / 2 + 9, cy, cz)), 6.0)] + [(Vector((x, 0, 0)), min(W, H) * 0.55) for x in (-Lh * 0.3, 0, Lh * 0.25)]
    if kind == 'tug':
        al = R.uniform(18, 40)
        for M in SIDES:
            with k.xf(M):
                C.girder((Lh / 2, W / 2, 0), (Lh / 2 + al, W * 0.9, 0), size=2.2, bay=3.5)
                for s in (-1, 1):
                    with k.xf(move(Lh / 2 + al, W * 0.9, 0) @ rotZ(-0.5 * s - 0.3)):
                        slab([(0, -0.8), (9, -0.5), (12, 0.6), (0, 0.8)], -1.2, 1.2, 'hazard', bevel=0.1)
    elif kind == 'miner':
        hx = R.uniform(-0.1, 0.25) * Lh
        for s in (-1, 1):
            k.box((hx, s * W * 0.42, H / 2 + 5), (Lh * 0.3, 0.6, 10), 'iron', bevel=0.08)
            k.box((hx + s * Lh * 0.15, 0, H / 2 + 5), (0.6, W * 0.84, 10), 'iron', bevel=0.08)
        for _ in range(60):
            k.sphere((hx + R.uniform(-1, 1) * Lh * 0.13, R.uniform(-1, 1) * W * 0.36, H / 2 + R.uniform(1, 8)), R.uniform(0.8, 2.6), R.choice(['tungsten', 'dark', 'rust']), seg=7, rings=5, sharp=20)
        C.girder((Lh / 2, 0, -H / 2), (Lh / 2 + 30, 0, -H * 0.8), size=3.0, bay=4.0)
        with k.xf(move(Lh / 2 + 30, 0, -H * 0.8)):
            k.lathe([(0, 3.2), (3, 3.2), (12, 0.3)], 'steel', seg=10, sharp=20)
            for j in range(5):
                k.torus(3.5 + j * 1.6, 3.0 - j * 0.5, 0.25, 'tungsten', seg=10, tseg=5)
    else:
        mh, bl = R.uniform(24, 46), R.uniform(30, 60)
        C.girder((0, 0, H / 2), (0, 0, H / 2 + mh), size=3.0, bay=4.0)
        C.girder((-bl * 0.25, 0, H / 2 + mh), (bl * 0.75, 0, H / 2 + mh - 4), size=2.4, bay=3.5)
        k.tube((bl * 0.7, 0, H / 2 + mh - 4), (bl * 0.7, 0, H / 2 + mh - 20), 0.1, 'steel', seg=5)
        k.box((bl * 0.7, 0, H / 2 + mh - 21), (2.5, 2.5, 2), 'hazard', bevel=0.1)
        k.box((-bl * 0.25, 0, H / 2 + mh - 2), (5, 4, 4), 'iron', bevel=0.2)
    ne = R.randint(2, 4)
    er = min(W, H) * 0.2
    k.box((-Lh / 2 - 1.5, 0, 0), (3, W, H), 'iron', bevel=0.3)
    for i in range(ne):
        a = i * TAU / ne + 0.78
        engine(-Lh / 2 - 3 - er * 1.3, math.cos(a) * W * 0.27, math.sin(a) * H * 0.27, er)
    for M in SIDES:
        with k.xf(M):
            radiator(-Lh * 0.4, -Lh * 0.1, W / 2 + 2, R.uniform(8, 18), 0, R.choice(['radw', 'cc']))
            for x in (-Lh * 0.2, Lh * 0.2):
                k.box((x, W / 2 + 1.3, H / 2), (1.2, 0.5, 1.2), 'lamp' if LIT else 'dark')
    return anchors


# ------------------------------------------------------------------ maker 9: colony arks
def mk_ark(R, dmg):
    Lh, rr, hexa = R.uniform(220, 360), R.uniform(14, 24), R.random() < 0.3
    skin = R.choice(['ivory', 'white', 'teal'])
    sg = 8 if hexa else 64
    hull = loft(resample(round_keys([(-Lh / 2, rr * 0.8), (-Lh / 2 + 8, rr), (Lh * 0.4, rr), (Lh * 0.47, rr * 0.6), (Lh / 2, rr * 0.25)]), 5), skin, seg=sg, sharp=30)
    step = R.uniform(12, 20)
    x = -Lh * 0.46
    while x < Lh * 0.4:
        rib(hull, x, 1.2, R.choice(['teal', 'grey', 'grey']), lift=1.012, seg=sg)
        x += step
    for a in [j * TAU / 8 + 0.2 for j in range(8)]:
        windows_loft(hull, -Lh * 0.38, Lh * 0.36, a, int(Lh / 5), rows=R.randint(1, 3))
    greeble_loft(hull, -Lh * 0.46, Lh * 0.4, 520, hmax=1.2, mats=['grey', 'white_s', 'dark', 'steel', 'gold'], big=1.3)
    anchors = [(hull.at(Lh * t, a)[0], rr * 0.9) for t, a in ((0.25, 1.3), (0.0, 0.3), (-0.2, 2.6), (-0.35, 4.6), (0.1, 5.4))]
    nd = R.randint(0, 6)
    for i in range(nd):
        xd = -Lh * 0.3 + i * Lh * 0.6 / max(1, nd - 1)
        with k.xf(hull.frame(xd, PI / 2)):
            k.sphere((0, 0, 0), rr * 0.5, 'glass_dark', seg=32, rings=16)
            with k.xf(orient((0, 0, 0), (0, 1, 0))):
                k.torus(0.3, rr * 0.5, 0.5, 'grey', seg=32, tseg=6)
    for i in range(R.randint(0, 2)):
        xr, Rr = -Lh * 0.1 + i * Lh * 0.28, rr * R.uniform(2.0, 3.0)
        k.torus(xr, Rr, 3.4, skin, seg=80, tseg=14)
        k.torus(xr, Rr + 3.3, 0.4, 'teal', seg=80, tseg=5)
        for j in range(6):
            k.tube(P(xr, rr * 0.95, j * TAU / 6), P(xr, Rr - 3, j * TAU / 6), 1.0, 'steel', seg=8)
        for j in range(48):
            with k.xf(rotX(j * TAU / 48) @ move(xr, Rr + 3.35, 0)):
                k.box((0, 0, 0), (1.4, 0.1, 0.8), 'glass' if LIT else 'glass_dark')
        anchors.append((Vector((xr, Rr, 0)), 8.0))
    if R.random() < 0.6:
        k.lathe([(Lh / 2 + 3, 0.5), (Lh / 2 - 4, rr * 1.7), (Lh / 2 - 5.5, rr * 1.7), (Lh / 2 - 2, 0.5)], 'tungsten', seg=48, sharp=30)
    nf = R.randint(3, 6)
    for i in range(nf):
        with k.xf(rotX(i * TAU / nf + 0.5) @ move(-Lh * 0.42, rr * 0.95, 0)):
            fs = rr * R.uniform(0.8, 1.6)
            slab([(-14, 0), (30, 0), (4, fs), (-14, fs)], -0.6, 0.6, skin, bevel=0.15)
    npod = R.randint(0, 3)
    for i in range(npod * 2):
        a = (i % 2) * PI + (i // 2) * 0.5 - 0.25
        tank(-Lh * 0.3, -Lh * 0.05, rr * 0.3, math.cos(a) * rr * 1.32, math.sin(a) * rr * 1.32, R.choice(['gold', 'silver', 'tank']))
    ne = R.randint(5, 9)
    k.lathe([(-Lh / 2 + 1, rr * 0.8), (-Lh / 2 - 6, rr * 1.15), (-Lh / 2 - 7, rr * 1.15), (-Lh / 2 - 7, 0)], 'iron', seg=48, sharp=30)
    er = rr * 0.3
    engine(-Lh / 2 - 7 - er * 1.3, 0, 0, er * 1.2)
    for i in range(ne - 1):
        a = i * TAU / (ne - 1)
        engine(-Lh / 2 - 7 - er * 1.3, math.cos(a) * rr * 0.78, math.sin(a) * rr * 0.78, er)
    for i in range(4):
        with k.xf(rotX(i * PI / 2 + 0.78)):
            radiator(-Lh * 0.44, -Lh * 0.3, rr + 1.5, rr * R.uniform(1.2, 2.2), 0, R.choice(['radw', 'cc']), n=5)
    if dmg:
        guts(hull, -Lh * 0.46, Lh * 0.42, 14.0)
    return anchors


# ------------------------------------------------------------------ maker 10: crystal ships
def mk_shard(R, dmg):
    body, body2, glow = R.choice([('obsid', 'facet', 'ameth'), ('obsid', 'facet', 'ameth'), ('ice', 'ice2', 'vein_w'), ('amberc', 'amberc2', 'glow_a')])
    gl = glow if LIT else 'dark'

    def shard(ln, w, seg, mat, glow_p, studs=0):
        """One crystal along local x, with glowing edges, small crystals grown on its faces and fracture bands."""
        t = R.uniform(0.25, 0.6)
        f = [R.uniform(0.6, 1.0) for _ in range(3)]
        L = loft([(-ln * t, 0.15, 0.15, 0, 2), (-ln * t * 0.5, w * 0.8, w * 0.8 * f[0], 0, 2), (0, w, w * f[1], 0, 2), (ln * (1 - t) * 0.6, w * 0.7, w * 0.7 * f[2], 0, 2),
                  (ln * (1 - t), 0.1, 0.1, 0, 2)], mat, seg=seg, caps=False, sharp=8)
        for q in range(seg):
            if R.random() < glow_p:
                hull_line(L, -ln * t * 0.9, ln * (1 - t) * 0.9, q * TAU / seg, max(0.06, w * 0.02), gl, lift=0.04, step=ln / 8)
        for _ in range(studs):
            x, a = R.uniform(-ln * t * 0.7, ln * (1 - t) * 0.7), R.uniform(0, TAU)
            with k.xf(L.frame(x, a) @ rotZ(R.uniform(0.6, 1.5)) @ rotX(R.uniform(0, TAU))):
                sw = w * R.uniform(0.12, 0.4)
                sl = sw * R.uniform(3, 7)
                loft([(-sl * 0.2, 0.05, 0.05, 0, 2), (0, sw, sw * R.uniform(0.6, 1), 0, 2), (sl * 0.5, sw * 0.7, sw * 0.6, 0, 2), (sl, 0.04, 0.04, 0, 2)],
                     R.choice([mat, body2, body2]), seg=R.choice([4, 5, 6]), caps=False, sharp=8)
        for _ in range(studs // 12):
            rib(L, R.uniform(-ln * t * 0.6, ln * (1 - t) * 0.6), w * 0.04 + 0.1, gl, lift=1.004, seg=seg)
        return L, t

    form = R.choice(['spear', 'spear', 'bundle', 'star', 'crown'])
    Lh = R.uniform(120, 240)
    w, seg = Lh * R.uniform(0.05, 0.09), R.choice([5, 6, 7])
    anchors, main, t0 = [], None, 0.4
    if form == 'bundle':
        for i in range(R.randint(3, 5)):
            a = i * TAU / 4 + R.uniform(-0.3, 0.3)
            with k.xf(move(R.uniform(-0.1, 0.1) * Lh, math.cos(a) * w * 0.9, math.sin(a) * w * 0.9) @ rotZ(R.uniform(-0.08, 0.08)) @ rotY(R.uniform(-0.08, 0.08))):
                shard(Lh * R.uniform(0.6, 1.0), w * R.uniform(0.6, 0.9), seg, body, 0.8, studs=40)
                anchors.append((k.M @ Vector((0, 0, 0)), w))
    else:
        main, t0 = shard(Lh, w, seg, body, 0.8, studs=90)
    anchors += [(Vector((0, 0, 0)), w * 1.4), (Vector((Lh * 0.2, 0, 0)), w), (Vector((-Lh * 0.15, 0, 0)), w)]
    big = form == 'star'
    for _ in range({'spear': R.randint(6, 12), 'bundle': R.randint(4, 8), 'star': R.randint(14, 26), 'crown': R.randint(4, 8)}[form]):
        M = move(R.uniform(-Lh * 0.25, Lh * 0.3) * (0.3 if big else 1.0), 0, 0) @ rotX(R.uniform(0, TAU)) @ rotZ(R.uniform(0.5 if big else 0.25, 1.5 if big else 1.1) * R.choice([-1, 1]))
        with k.xf(M):
            ln = Lh * R.uniform(0.2, 0.6 if big else 0.45)
            shard(ln, w * R.uniform(0.25, 0.6), R.choice([4, 5, 6]), R.choice([body, body2, body2]), 0.6, studs=12)
            anchors.append((k.M @ Vector((ln * 0.3, 0, 0)), w))
    if form == 'crown':                                      # an ordered ring of blades round the stern
        n, Rr = R.randint(6, 12), w * R.uniform(2.5, 4.0)
        for i in range(n):
            with k.xf(rotX(i * TAU / n) @ move(-Lh * 0.2, Rr, 0) @ rotZ(-0.15)):
                shard(Lh * 0.35, w * 0.3, 4, body2, 1.0, studs=6)
        k.torus(-Lh * 0.2, Rr, w * 0.08, gl, seg=n * 4, tseg=4, sharp=10)
    n, Rr, xa = R.randint(8, 16), w * R.uniform(1.6, 2.6), -Lh * R.uniform(0.42, 0.5)      # the drive: a ring of small floating crystals
    for i in range(n):
        with k.xf(rotX(i * TAU / n) @ move(xa, Rr, 0)):
            shard(Lh * 0.07, w * 0.18, 4, body2, 1.0)
    k.sphere((xa, 0, 0), w * 0.35, gl, seg=10, rings=6, sharp=10)
    if dmg and main is not None:
        guts(main, -Lh * t0 * 0.8, Lh * (1 - t0) * 0.7, 9.0)
    return anchors


MAKERS = [('Hauler', mk_hauler, ['iron', 'white', 'ctr1', 'ctr2', 'grey']), ('Blade', mk_blade, ['gun', 'gun2', 'gun2']), ('Manta', mk_manta, ['chitin', 'chitin2', 'chitin']),
           ('Trader', mk_trader, ['rust', 'iron', 'patch_y', 'patch_b']), ('Needle', mk_needle, ['ivory', 'chrome', 'white']), ('Bubble', mk_bubble, ['white', 'gold', 'silver', 'grey']),
           ('Radial', mk_radial, ['bronze', 'verdi', 'chitin2']), ('Lattice', mk_lattice, ['iron', 'hazard', 'truss', 'grey']), ('Ark', mk_ark, ['ivory', 'teal', 'grey', 'white']),
           ('Shard', mk_shard, ['obsid', 'facet', 'ice2', 'amberc2'])]
BANDS = ['Whole', 'Scarred', 'Holed', 'Gutted', 'Broken', 'Wreckage']


def design(n):
    """(maker index, variant, seed, damage level) of design number n (1-based)."""
    m, v = (n - 1) // 10, (n - 1) % 10
    r = random.Random(n * 7919 + 13)
    return m, v, n * 104729 + 7, r.choice([0, 0, 0, 0, 0, 1, 2, 3, 4, 5])


# ------------------------------------------------------------------ damage
def debris(c, radius, n, mats, R):
    """Loose plates, frames and scraps drifting round a hit. Built into the kit, so they get the ship's own materials."""
    for _ in range(n):
        d = Vector((R.uniform(-1, 1), R.uniform(-1, 1), R.uniform(-1, 1)))
        if d.length < 0.2:
            continue
        d.normalize()
        p = c + d * radius * R.uniform(0.4, 2.4)
        M = move(*p) @ rotX(R.uniform(0, TAU)) @ rotY(R.uniform(0, TAU)) @ rotZ(R.uniform(0, TAU))
        with k.xf(M):
            t = R.random()
            s = radius * R.uniform(0.08, 0.38)
            if t < 0.74:
                m = R.randint(4, 7)
                poly = [(math.cos(i * TAU / m) * s * R.uniform(0.5, 1.3), math.sin(i * TAU / m) * s * R.uniform(0.4, 1.0)) for i in range(m)]
                slab(poly, -0.09, 0.09, R.choice(mats))
                if R.random() < 0.5:
                    k.tube((-s * 0.8, 0, 0.1), (s * 0.8, 0, 0.1), 0.1, 'truss', seg=4)
            elif t < 0.9:
                for i in range(R.randint(2, 3)):
                    k.tube((R.uniform(-s, s), R.uniform(-s, s), 0), (R.uniform(-s, s) * 2, R.uniform(-s, s) * 2, R.uniform(-s, s)), 0.16, 'tungsten', seg=5)
            else:
                k.box((0, 0, 0), (s * 0.7, s * 0.45, s * 0.3), R.choice(mats + ['tungsten']), bevel=0.06)
                k.tube((0, 0, 0), (s * 0.9, s * 0.3, s * 0.5), 0.14, 'tungsten', seg=5)


def bite(ob, c, r, seed):
    """Tear a hole of about radius r round c: refine the faces at the rim, cut out the inside with a noisy edge, bend the rim."""
    me = ob.data
    c = Vector(c)
    bb = [Vector(v) for v in ob.bound_box]
    lo = Vector((min(v.x for v in bb), min(v.y for v in bb), min(v.z for v in bb)))
    hi = Vector((max(v.x for v in bb), max(v.y for v in bb), max(v.z for v in bb)))
    if any(c[i] < lo[i] - r * 1.3 or c[i] > hi[i] + r * 1.3 for i in range(3)):
        return
    bm = bmesh.new()
    bm.from_mesh(me)
    off = Vector((seed * 3.1, seed * 1.7, seed * 0.9))
    for it in range(3):
        lim = r * (0.5, 0.26, 0.14)[it]
        E = set()
        for f in bm.faces:
            d = (f.calc_center_median() - c).length
            if r * 0.5 < d < r * 1.5 or (it == 0 and d < r * 1.5):
                for e in f.edges:
                    if e.calc_length() > lim:
                        E.add(e)
        if not E:
            break
        bmesh.ops.subdivide_edges(bm, edges=list(E), cuts=1, use_grid_fill=True)
    kill = []
    for f in bm.faces:
        p = f.calc_center_median()
        d = (p - c).length
        if d < r * 1.5 and d + noise.noise((p + off) * (2.2 / r)) * r * 0.45 < r:
            kill.append(f)
    if kill:
        bmesh.ops.delete(bm, geom=kill, context='FACES')
        rnd = random.Random(seed)
        for v in bm.verts:
            if v.is_boundary and (v.co - c).length < r * 1.5:
                out = (v.co - c).normalized()
                v.co += out * rnd.uniform(-0.06, 0.1) * r + v.normal * rnd.uniform(-0.02, 0.14) * r
    bm.to_mesh(me)
    bm.free()


def split(obs, xc, nrm, coll):
    """Cut every mesh on a plane; returns the objects of the fore part under a new empty at the cut."""
    nrm = Vector(nrm).normalized()
    co = Vector((xc, 0, 0))
    piv = bpy.data.objects.new('Fore', None)
    coll.objects.link(piv)
    piv.location = co
    bpy.context.view_layer.update()
    for ob in list(obs):
        bm = bmesh.new()
        bm.from_mesh(ob.data)
        bmesh.ops.bisect_plane(bm, geom=bm.verts[:] + bm.edges[:] + bm.faces[:], plane_co=co, plane_no=nrm, dist=1e-4)
        fore = [f for f in bm.faces if (f.calc_center_median() - co).dot(nrm) > 0]
        if fore and len(fore) < len(bm.faces):
            b2 = bm.copy()
            bmesh.ops.delete(bm, geom=fore, context='FACES')
            bmesh.ops.delete(b2, geom=[f for f in b2.faces if (f.calc_center_median() - co).dot(nrm) <= 0], context='FACES')
            me2 = ob.data.copy()
            b2.to_mesh(me2)
            b2.free()
            o2 = bpy.data.objects.new(ob.name + '_fore', me2)
            coll.objects.link(o2)
            o2.parent = piv
            o2.matrix_parent_inverse = piv.matrix_world.inverted()
            bm.to_mesh(ob.data)
        elif fore:
            ob.parent = piv
            ob.matrix_parent_inverse = piv.matrix_world.inverted()
        bm.free()
    return piv


def scorch(mats, hits):
    """Soot round each hit in every material: base colour to black and roughness up, by distance in ship coordinates."""
    hits = hits[:10]
    if not hits:
        return
    for m in mats:
        t = m.node_tree
        b = next((n for n in t.nodes if n.type == 'BSDF_PRINCIPLED'), None)
        if b is None:
            continue
        tc = t.nodes.new('ShaderNodeTexCoord')
        nz = t.nodes.new('ShaderNodeTexNoise')
        nz.inputs['Scale'].default_value = 0.22
        nz.inputs['Detail'].default_value = 5.0
        t.links.new(tc.outputs['Object'], nz.inputs['Vector'])
        fac = None
        for c, r in hits:
            d = t.nodes.new('ShaderNodeVectorMath')
            d.operation = 'DISTANCE'
            t.links.new(tc.outputs['Object'], d.inputs[0])
            d.inputs[1].default_value = tuple(c)
            w = K._math(t, 'ADD', d.outputs['Value'], K._math(t, 'MULTIPLY', K._math(t, 'SUBTRACT', nz.outputs[0], 0.5), r * 1.6))
            f = K._math(t, 'SUBTRACT', 1.0, K._smooth(t, w, r * 0.9, r * 2.3))
            fac = f if fac is None else K._math(t, 'MAXIMUM', fac, f)
        fac = K._math(t, 'MULTIPLY', fac, 0.94, clamp=True)
        sock = b.inputs['Base Color']
        if sock.is_linked:
            src = sock.links[0].from_socket
            t.links.new(K._mix(t, 'MIX', fac, src, (0.006, 0.006, 0.007)), sock)
        else:
            col = tuple(sock.default_value)[:3]
            t.links.new(K._mix(t, 'MIX', fac, col, (0.006, 0.006, 0.007)), sock)
        rs = b.inputs['Roughness']
        base = rs.links[0].from_socket if rs.is_linked else rs.default_value
        t.links.new(K._math(t, 'ADD', base, K._math(t, 'MULTIPLY', fac, 0.5), clamp=True), rs)
        es = b.inputs['Emission Strength']
        if es.is_linked or es.default_value > 0:                       # lights die near a hit
            eb = es.links[0].from_socket if es.is_linked else es.default_value
            t.links.new(K._math(t, 'MULTIPLY', eb, K._math(t, 'SUBTRACT', 1.0, fac, clamp=True)), es)


# ------------------------------------------------------------------ game model (--game); notes in blender/fleet.md
def game_textures(out):
    """The shared tiling textures of every panel material, written once; every hulk glb points at them."""
    import numpy as np

    def tile_noise(n, cells, rng):          # Blender's Python has no scipy: smooth wrap-round upsampling by hand
        g = rng.random((cells, cells)).astype(np.float32)
        t = np.arange(n) * cells / n
        i = t.astype(int)
        f = t - i
        f = f * f * (3 - 2 * f)
        j = (i + 1) % cells
        top, bot = g[i][:, i] * (1 - f) + g[i][:, j] * f, g[j][:, i] * (1 - f) + g[j][:, j] * f
        return top * (1 - f[:, None]) + bot * f[:, None]

    def save(arr, path):                    # ... and no PIL
        h, w = arr.shape[:2]
        img = bpy.data.images.new(os.path.basename(path), w, h)
        px = np.ones((h, w, 4), np.float32)
        px[..., :3] = np.clip(arr, 0, 1)[::-1]
        img.pixels.foreach_set(px.ravel())
        img.filepath_raw, img.file_format = path, 'JPEG'
        img.save(quality=88)
        return img

    C._tile_noise, C._save = tile_noise, save
    os.makedirs(out, exist_ok=True)
    C.game_materials(out)


def soot(obs, hits):
    """scorch() for the game model: a vertex colour (white = clean, near black round a hit) that Godot multiplies into albedo."""
    import numpy as np
    for ob in obs:
        me = ob.data
        n = len(me.vertices)
        co = np.empty(n * 3, np.float32)
        me.vertices.foreach_get('co', co)
        co = co.reshape(n, 3)
        nz = np.array([noise.noise(Vector(p) * 0.22) for p in co], np.float32)
        fac = np.zeros(n, np.float32)
        for c, r in hits[:10]:
            t = np.clip((np.linalg.norm(co - np.array(c, np.float32), axis=1) + nz * 0.8 * r - r * 0.9) / (r * 1.4), 0, 1)
            fac = np.maximum(fac, 1 - t * t * (3 - 2 * t))
        rgba = np.ones((n, 4), np.float32)
        rgba[:, :3] = (1 - 0.94 * fac)[:, None]
        me.color_attributes.new('Col', 'FLOAT_COLOR', 'POINT').data.foreach_set('color', rgba.ravel())


def share_textures(path, pan, tex='tex'):
    """The exporter wrote no images: point the panel and foil materials of the glb at the shared files in tex/."""
    import json, struct
    b = open(path, 'rb').read()
    jl = struct.unpack_from('<I', b, 12)[0]
    js, rest = json.loads(b[20:20 + jl]), b[20 + jl:]
    files = []

    def T(f):
        if f not in files:
            files.append(f)
        return {'index': files.index(f)}

    for m in js.get('materials', []):
        if m['name'] in ('gold', 'silver'):
            m['normalTexture'] = T('g_foil_n.jpg')
        elif m['name'] in pan:
            m.setdefault('pbrMetallicRoughness', {})['baseColorTexture'] = T('g_%s_a.jpg' % m['name'])
            m['normalTexture'] = T('g_%s_n.jpg' % m['name'])
    if files:
        js['images'] = [{'uri': tex + '/' + f} for f in files]
        js['samplers'] = [{'magFilter': 9729, 'minFilter': 9987}]
        js['textures'] = [{'source': i, 'sampler': 0} for i in range(len(files))]
    out = json.dumps(js, separators=(',', ':')).encode()
    out += b' ' * (-len(out) % 4)
    with open(path, 'wb') as f:
        f.write(struct.pack('<4sIII4s', b'glTF', 2, 20 + len(out) + len(rest), len(out), b'JSON') + out + rest)


def export_hulk(path, coll, pivots, pan, budget):
    """Parts as nodes (Hull, or Aft / Fore / Mid; Debris), each with its origin at its own centre, under the root Hulk whose
    origin is the centre of the hull; bow to Blender +Y = Godot -Z; the empty Size carries the hull's half extents."""
    import numpy as np
    bpy.context.view_layer.update()
    R90 = rotZ(PI / 2)
    parts = {}
    for ob in [o for o in coll.objects if o.type == 'MESH']:
        if not ob.data.polygons:
            bpy.data.objects.remove(ob)
            continue
        part = 'Debris' if 'Debris' in ob.name else ('Fore', 'Mid')[pivots.index(ob.parent)] if ob.parent else 'Aft' if pivots else 'Hull'
        W = ob.matrix_world.copy()
        ob.parent = None
        ob.matrix_world = Matrix.Identity(4)
        ob.data.transform(R90 @ W)
        parts.setdefault(part, []).append(ob)
    for p in pivots:
        bpy.data.objects.remove(p)

    def box(obs):
        co = np.concatenate([np.array([v.co for v in o.data.vertices], np.float32) for o in obs])
        return Vector(co.min(0)), Vector(co.max(0))

    lo, hi = box([o for p, obs in parts.items() if p != 'Debris' for o in obs])
    ctr = (lo + hi) / 2
    root = bpy.data.objects.new('Hulk', None)
    coll.objects.link(root)
    size = bpy.data.objects.new('Size', None)
    coll.objects.link(size)
    size.parent = root
    size['half_width'], size['half_length'], size['half_height'] = [round(v, 2) for v in (hi - lo) / 2]
    tris = sum(len(p.vertices) - 2 for obs in parts.values() for o in obs for p in o.data.polygons)
    used = {}
    for part, obs in parts.items():
        lo, hi = box(obs)
        e = bpy.data.objects.new(part, None)
        coll.objects.link(e)
        e.parent = root
        e.location = (lo + hi) / 2 - ctr
        for ob in obs:
            ob.data.transform(Matrix.Translation(-(lo + hi) / 2))
            ob.parent = e
            nm = '%s_%s' % (part, ob.data.materials[0].name)
            used[nm] = used.get(nm, 0) + 1                         # debris cut by a break is in two or three pieces
            ob.name = ob.data.name = nm if used[nm] == 1 else '%s_%d' % (nm, used[nm])
            if tris > budget and len(ob.data.polygons) > 60:       # over budget: collapse, applied by the exporter
                ob.modifiers.new('Thin', 'DECIMATE').ratio = budget / tris
    os.makedirs(os.path.dirname(path), exist_ok=True)
    bpy.ops.export_scene.gltf(filepath=path, export_format='GLB', export_yup=True, export_apply=True, export_image_format='NONE',
                              export_vertex_color='ACTIVE', export_all_vertex_colors=False, export_cameras=False, export_lights=False,
                              export_animations=False, export_extras=True)
    share_textures(path, pan)
    print('game model %s: %d tris before thinning to %d, parts %s, %.2f MB' % (path, tris, budget, sorted(parts), os.path.getsize(path) / 1e6), flush=True)


# ------------------------------------------------------------------ one ship
def cycles_device(scene):
    scene.render.engine = 'CYCLES'
    used = 'CPU'
    if os.environ.get('FF_CYCLES_DEVICE', '').upper() == 'GPU':
        try:
            prefs = bpy.context.preferences.addons['cycles'].preferences
            for kind in ('OPTIX', 'CUDA', 'HIP', 'ONEAPI', 'METAL'):
                try:
                    prefs.compute_device_type = kind
                except TypeError:
                    continue
                prefs.get_devices()
                if [d for d in prefs.devices if d.type == kind]:
                    for d in prefs.devices:
                        d.use = d.type == kind
                    scene.cycles.device = 'GPU'
                    used = 'GPU ' + kind
                    break
        except Exception as e:
            used = 'CPU (%s)' % e
    print('cycles device:', used, flush=True)


VIEWS = {'hero': ((0.62, -0.72, 0.30), (0.62, 0.55, 0.56)), 'side': ((0.05, -1.0, 0.12), (0.5, 0.62, 0.6)),
         'stern': ((-0.78, -0.55, 0.3), (-0.6, 0.5, 0.6)), 'top': ((0.25, -0.3, 0.92), (0.5, 0.6, 0.6))}


def main():
    global LIT
    ap = argparse.ArgumentParser()
    ap.add_argument('--id', type=int, default=1)
    ap.add_argument('--damage', type=int, default=-1)
    ap.add_argument('--out', default='blender/previews/fleet')
    ap.add_argument('--res', default='1280x720')
    ap.add_argument('--spp', type=int, default=64)
    ap.add_argument('--view', default='hero')
    ap.add_argument('--name', default='')
    ap.add_argument('--game', default='', help='write the game model of --id / --damage to this .glb and stop')
    ap.add_argument('--tris', type=int, default=20000, help='--game: triangle budget')
    ap.add_argument('--game-tex', default='', help='write the shared textures of the game models to this folder and stop')
    a = ap.parse_args(sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else [])
    if a.game_tex:
        return game_textures(os.path.abspath(a.game_tex))
    if a.game:
        k.lod, k.min_r, k.min_box, k.one_key = 0.5, 0.065, 0.5, True
    t0 = time.time()
    mi, var, seed, dmg = design(a.id)
    if a.damage >= 0:
        dmg = a.damage
    LIT = dmg < 2
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    coll = bpy.data.collections.new('Ship')
    scene.collection.children.link(coll)
    k.rnd.seed(seed)
    R = random.Random(seed + 1)
    name, mk, dm = MAKERS[mi]
    anchors = mk(R, dmg)
    # the damage plan: where the hits are, where she breaks
    D = random.Random(seed + 99)
    hits = []
    if dmg:
        nh = (0, 2, 4, 6, 6, 9)[dmg]
        for _ in range(nh):
            c, r = D.choice(anchors)
            hits.append((c + Vector((D.uniform(-1, 1), D.uniform(-1, 1), D.uniform(-1, 1))) * r * 0.5, r * D.uniform(0.35, 0.6) * (0.55 if dmg == 1 else 1.0 + dmg * 0.12)))
    ext = max(abs(v[0]) for b in k.B.values() for v in b['v'])
    cuts = []
    if dmg >= 4:
        cuts = [D.uniform(-0.15, 0.25) * ext] + ([D.uniform(-0.6, -0.35) * ext] if dmg == 5 else [])
        for xc in cuts:
            for i in range(3):
                hits.append((Vector((xc + D.uniform(-4, 4), D.uniform(-1, 1) * 8, D.uniform(-1, 1) * 6)), D.uniform(7, 12)))
    if a.game:
        k.group = 'Debris'
    for c, r in hits:
        debris(c, r, int(5 + r * (0.6 if dmg < 4 else 1.0)), dm, D)
    if a.game:
        M, uvs = C.game_materials(None, images=False)
        obs = k.build(M, coll, prefix='', bevels=False, uvscale=uvs)
    else:
        M = C.make_materials(False)
        obs = k.build(M, coll, prefix='Fleet')
    print('geometry: %d faces, %.1fs' % (k.stats(), time.time() - t0), flush=True)
    if dmg >= 2 or (dmg == 1 and hits):
        for ob in obs:
            if ob.data.materials and ob.data.materials[0].name in ('truss',):
                continue
            for i, (c, r) in enumerate(hits):
                if dmg == 1 and i > 0:
                    break
                bite(ob, c, r * (0.5 if dmg == 1 else 1.0), seed % 1000 + i)
    if a.game:
        soot(obs, hits)
    else:
        scorch([m for m in M.values() if m.users], hits)
    pivots = []
    for i, xc in enumerate(cuts):
        piv = split(obs if i == 0 else [o for o in coll.objects if o.type == 'MESH' and o.parent is None], xc,
                    (1, D.uniform(-0.35, 0.35), D.uniform(-0.3, 0.3)), coll)
        sgn = 1 if i == 0 else -1
        piv.location += Vector((sgn * D.uniform(0.22, 0.36), D.uniform(-0.14, 0.14), D.uniform(-0.08, 0.16))) * ext
        piv.rotation_euler = (D.uniform(-0.6, 0.6), D.uniform(-0.3, 0.3), sgn * D.uniform(0.15, 0.4))
        pivots.append(piv)
    if a.game:
        return export_hulk(os.path.abspath(a.game), coll, pivots, set(uvs), a.tris)
    # ---- camera, lights
    bpy.context.view_layer.update()
    pts = [o.matrix_world @ v.co for o in coll.objects if o.type == 'MESH' for v in list(o.data.vertices)[::5]]
    lo = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
    hi = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
    ctr, rad = (lo + hi) / 2, (hi - lo).length / 2
    cd, sd = VIEWS[a.view]
    lens = 70
    W, Hh = [int(v) for v in a.res.split('x')]
    cam = C.setup_camera(dict(tgt=tuple(ctr), cam=cd, dist=rad * 4, lens=lens, roll=-5 if a.view == 'hero' else 0))
    bpy.context.view_layer.update()
    inv = cam.matrix_world.to_3x3().inverted()
    th, tv = 18.0 / lens, 18.0 / lens * Hh / W
    dist = max(max(abs(v.x) / th, abs(v.y) / tv) + v.z for v in (inv @ (p - ctr) for p in pts)) * 1.04
    cam.location = ctr + Vector(cd).normalized() * dist
    cam.data.clip_end = 1e5
    bpy.context.view_layer.update()
    CM = cam.matrix_world.to_3x3()
    C.sun_light('Sun', (CM @ Vector(sd)).normalized(), 5.0, (1.0, 0.97, 0.93), math.radians(0.53), coll)
    C.sun_light('Fill', (CM @ Vector((-0.7, -0.25, 0.3))).normalized(), 0.6, (0.55, 0.7, 1.0), math.radians(40), coll)
    C.sun_light('Rim', (CM @ Vector((-0.5, 0.4, -0.75))).normalized(), 1.6, (0.8, 0.88, 1.0), math.radians(2), coll)
    world = bpy.data.worlds.new('W')
    world.use_nodes = True
    world.node_tree.nodes['Background'].inputs[0].default_value = (0, 0, 0, 1)
    scene.world = world
    cycles_device(scene)
    cy = scene.cycles
    cy.samples = a.spp
    cy.use_adaptive_sampling = True
    cy.adaptive_threshold = 0.03
    cy.use_denoising = True
    cy.max_bounces = 6; cy.diffuse_bounces = 3; cy.glossy_bounces = 4
    cy.sample_clamp_indirect = 8.0
    scene.render.resolution_x, scene.render.resolution_y = W, Hh
    scene.render.resolution_percentage = 100
    scene.view_settings.view_transform = 'AgX'
    try:
        scene.view_settings.look = 'AgX - Medium High Contrast'
    except Exception:
        pass
    scene.view_settings.exposure = 0.7 if dmg >= 2 else 0.35
    os.makedirs(a.out, exist_ok=True)
    scene.render.image_settings.file_format = 'JPEG'
    scene.render.image_settings.quality = 92
    out = os.path.join(os.path.abspath(a.out), '%03d%s.jpg' % (a.id, a.name and '-' + a.name))
    scene.render.filepath = out
    bpy.ops.render.render(write_still=True)
    print('wrote %s  %s %s  damage %d %s  %.0fs' % (out, name, var, dmg, BANDS[dmg], time.time() - t0), flush=True)


if __name__ == '__main__':
    main()
