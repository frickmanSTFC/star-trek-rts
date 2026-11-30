"""The 50 derelict game models of the Graveyard: one design per maker at each damage band (notes: blender/fleet.md).

  python blender/build_hulks.py [--only blade_gutted] [--skip-build]

System Python (needs PIL): runs blender/build_fleet.py --game for every file, then this script inside Blender, which
re-imports every glb (node names, triangles, Size), renders a quick picture of the re-imported file and writes
blender/previews/hulks/check.json; then the contact sheet and the table (blender/previews/hulks/table.md).
"""
import os, sys, json, subprocess, argparse

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
OUT = os.path.join(ROOT, 'game', 'models', 'space', 'hulks')
PREV = os.path.join(HERE, 'previews', 'hulks')
BLENDER = os.environ.get('BLENDER', r'C:\Program Files\Blender Foundation\Blender 5.2\blender.exe')
PICKS = {'hauler': 5, 'blade': 12, 'manta': 24, 'trader': 33, 'needle': 45, 'bubble': 51, 'radial': 61, 'lattice': 73, 'ark': 87, 'shard': 93}
BANDS = ['scarred', 'holed', 'gutted', 'broken', 'wreckage']          # damage 1..5
FILES = [('%s_%s' % (m, b), n, d + 1) for m, n in PICKS.items() for d, b in enumerate(BANDS)]


def want(name, band):
    return {'Size', 'Debris'} | ({'Hull'} if band < 4 else {'Aft', 'Fore'} | ({'Mid'} if band == 5 else set()))


def check():
    """Inside Blender: re-import, check, render."""
    import bpy
    from mathutils import Vector
    res = {}
    for name, n, band in FILES:
        path = os.path.join(OUT, name + '.glb')
        if not os.path.exists(path):
            res[name] = dict(problems=['missing file'])
            continue
        bpy.ops.wm.read_factory_settings(use_empty=True)
        bpy.ops.import_scene.gltf(filepath=path)
        obs = {o.name: o for o in bpy.data.objects}
        meshes = [o for o in obs.values() if o.type == 'MESH']
        nodes = sorted(o.name for o in obs.values() if o.type == 'EMPTY')
        tris = sum(len(p.vertices) - 2 for o in meshes for p in o.data.polygons)
        mb = os.path.getsize(path) / 1e6
        size = obs.get('Size')
        dims = {k: size[k] for k in ('half_width', 'half_height', 'half_length')} if size and 'half_width' in size else {}
        pts = [o.matrix_world @ Vector(c) for o in meshes for c in o.bound_box]
        lo = Vector([min(p[i] for p in pts) for i in range(3)])
        hi = Vector([max(p[i] for p in pts) for i in range(3)])
        prob = []
        if set(nodes) != want(name, band) | {'Hulk'}:
            prob.append('nodes %s' % nodes)
        if any('.' in o.name for o in obs.values()):
            prob.append('renamed nodes')
        if not dims:
            prob.append('no Size extras')
        if tris > 60000 or mb > 3.0:
            prob.append('too big')
        if any(o.parent is None or o.parent.name not in want(name, band) for o in meshes):
            prob.append('mesh outside a part')
        if any(not o.data.uv_layers or not o.data.color_attributes for o in meshes):
            prob.append('mesh without uv or soot colour')
        if any(im.size[0] == 0 for im in bpy.data.images if im.source == 'FILE'):
            prob.append('texture not found')
        res[name] = dict(design=n, band=band, tris=tris, mb=round(mb, 2), nodes=nodes, meshes=len(meshes), size=dims,
                         materials=sorted({m.name for o in meshes for m in o.data.materials}), problems=prob)
        # quick picture, bow (Blender +Y) toward the right front
        sc = bpy.context.scene
        ctr, rad = (lo + hi) / 2, (hi - lo).length / 2
        cam = bpy.data.objects.new('Cam', bpy.data.cameras.new('Cam'))
        sc.collection.objects.link(cam)
        d = Vector((0.72, 0.62, 0.30)).normalized()
        cam.location = ctr + d * rad * 3.6
        cam.rotation_euler = (-d).to_track_quat('-Z', 'Y').to_euler()
        cam.data.lens, cam.data.clip_end = 70, 1e5
        sc.camera = cam
        for nm, dr, en in (('Sun', (0.3, 0.75, 0.6), 4.0), ('Fill', (0.8, -0.5, 0.1), 0.6)):
            l = bpy.data.objects.new(nm, bpy.data.lights.new(nm, 'SUN'))
            l.data.energy = en
            l.rotation_euler = Vector(dr).to_track_quat('Z', 'Y').to_euler()
            sc.collection.objects.link(l)
        sc.world = bpy.data.worlds.new('W')
        sc.world.use_nodes = True
        sc.world.node_tree.nodes['Background'].inputs[0].default_value = (0.004, 0.004, 0.006, 1)
        for eng in ('BLENDER_EEVEE', 'BLENDER_EEVEE_NEXT'):
            try:
                sc.render.engine = eng
                break
            except TypeError:
                pass
        sc.view_settings.exposure = 1.2
        sc.render.resolution_x, sc.render.resolution_y = 640, 360
        sc.render.image_settings.file_format = 'JPEG'
        sc.render.filepath = os.path.join(PREV, name + '.jpg')
        bpy.ops.render.render(write_still=True)
        print('checked %-18s %6d tris %.2f MB %s' % (name, tris, mb, prob or 'ok'), flush=True)
    json.dump(res, open(os.path.join(PREV, 'check.json'), 'w'), indent=1)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--only', default='')
    ap.add_argument('--skip-build', action='store_true')
    a = ap.parse_args()
    os.makedirs(PREV, exist_ok=True)
    if not a.skip_build:
        for name, n, band in FILES:
            if a.only and name not in a.only.split(','):
                continue
            r = subprocess.run([BLENDER, '--background', '--python', os.path.join(HERE, 'build_fleet.py'), '--', '--id', str(n), '--damage', str(band),
                                '--game', os.path.join(OUT, name + '.glb')], capture_output=True, text=True)
            print([l for l in r.stdout.splitlines() if l.startswith('game model') or 'Error' in l] or r.stdout[-800:] + r.stderr[-800:], flush=True)
    subprocess.run([BLENDER, '--background', '--python', os.path.abspath(__file__), '--', '--check'], stdout=subprocess.DEVNULL)
    res = json.load(open(os.path.join(PREV, 'check.json')))
    sys.path.insert(0, HERE)
    from glb_check import contact_sheet
    contact_sheet(PREV, [[('%s_%s.jpg' % (m, b), '%s %s' % (m, b)) for b in BANDS] for m in PICKS], os.path.join(PREV, 'sheet.jpg'), 480, 270)
    rows = ['| file | maker | design | band | tris | MB | nodes |', '|---|---|---|---|---|---|---|']
    for name, n, band in FILES:
        r = res[name]
        rows.append('| `%s.glb` | %s | %03d | %d %s | %s | %s | %s |' % (name, name.split('_')[0], n, band, BANDS[band - 1], r.get('tris'), r.get('mb'),
                                                                       ', '.join(x for x in r.get('nodes', []) if x != 'Hulk')))
    open(os.path.join(PREV, 'table.md'), 'w').write('\n'.join(rows) + '\n')
    bad = {k: v['problems'] for k, v in res.items() if v['problems']}
    total = sum(os.path.getsize(os.path.join(dp, f)) for dp, _, fs in os.walk(OUT) for f in fs) / 1e6
    print('%d files checked, hulks folder %.1f MB, problems: %s' % (len(res), total, bad or 'none'))
    sys.exit(1 if bad else 0)


if __name__ == '__main__':
    if '--check' in sys.argv:
        check()
    else:
        main()
