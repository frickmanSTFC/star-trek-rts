# Fleet generator: stills and the Graveyard's hulk game models

`blender/build_fleet.py` makes non-faction ships from a design number (maker = `MAKERS[(N-1)//10]`), whole or damaged
(damage 0 whole, 1 scarred, 2 holed, 3 gutted, 4 broken, 5 wreckage). Stills are described in `docs/notes/space.md`.
This file is about the game export. Contract: the MODELS paragraph of `docs/graveyard-contract.md`.

## How to run (laptop, Git Bash, absolute paths)

```
B="/c/Program Files/Blender Foundation/Blender 5.2/blender.exe"
W=C:/DEV/star-trek-rts/star-trek-rts
# one model (about 5-10 s, no render):
"$B" --background --python $W/blender/build_fleet.py -- --id 12 --damage 3 --game $W/game/models/space/hulks/blade_gutted.glb [--tris 20000]
# the shared textures (once; only after a panel material is added or changed):
"$B" --background --python $W/blender/build_fleet.py -- --game-tex $W/game/models/space/hulks/tex
# all 50 + re-import check + pictures + contact sheet + table (about 10 min; system Python with PIL):
python $W/blender/build_hulks.py [--only blade_gutted,ark_broken] [--skip-build]
```

`build_hulks.py` holds the choice of designs (`PICKS`) and exits non-zero when a file fails the check. It writes
`blender/previews/hulks/<file>.jpg` (EEVEE picture of the **re-imported glb**), `sheet.jpg`, `check.json`, `table.md` (the table below is a copy of it).

## What a hulk file is

- `game/models/space/hulks/<maker>_<band>.glb`, makers `hauler blade manta trader needle bubble radial lattice ark shard`,
  bands `scarred holed gutted broken wreckage`.
- Metres, +Y up, **bow toward Godot -Z**, port toward -X.
- Nodes:

  ```
  Hulk                 root; its origin is the centre of the hull's bounding box (debris not counted)
    Size               empty; glTF extras half_width (X), half_height (Y), half_length (Z) of the hull, debris not counted
    Hull               scarred / holed / gutted: the whole hull
    Aft, Fore          broken and wreckage: the parts each side of the break
    Mid                wreckage only: the part between the two breaks
    Debris             every band: all loose plates and frames, one node
      <Part>_<material>   the meshes: one per part and material (for example Aft_gun2, Debris_tungsten; debris cut by a break adds Debris_tungsten_2)
  ```

  Each part node sits at the centre of its own bounding box, so the view can turn and drift it about itself. Parts are
  exported **already moved apart and turned as in the still**, baked into the meshes (part nodes have no rotation); the
  view drifts them further from there. `Size` on broken and wreckage models covers the parts in that posed state.
- Materials: the pre-warp game materials (`C.game_materials` in `build_cochrane.py`, shared with the pre-warp export)
  plus one per fleet material, made by `_extra()` from the same numbers as the Cycles material: panel materials have a
  tiling albedo and normal texture (white base colour), plain ones a colour with metal and roughness, emissive ones
  emission strength 1. All are double sided, so the inside shows through a hole. Dead ships (holed and worse) are built
  with windows, engines and glow lines dark, as in the stills; scarred ships are still lit.
- **Textures are shared**: `game/models/space/hulks/tex/g_<material>_a.jpg` / `_n.jpg` and `g_foil_n.jpg` (512 px,
  tiling, 55 files, 1.3 MB in all). The glbs hold no images; `share_textures()` writes `"uri": "tex/..."` into each glb's
  JSON after the export (the Blender exporter cannot write a glb with outside images). The noise in the textures is
  seeded by Python's `hash()`, so a new `--game-tex` run gives slightly different speckle; the committed files are the ones.
- **Soot** is a vertex colour (`COLOR_0`, white = clean, down to 6% round a hit; same distance and noise rule as the
  Cycles `scorch()`), written by `soot()`. Godot's glTF import should turn on "vertex colour as albedo" for meshes that have
  `COLOR_0`, so it multiplies into the albedo with no shader (not yet seen in Godot; if the soot is missing, set vertex_color_use_as_albedo on the materials). It is as fine as the mesh: sharp at the torn rims (the tear
  refines the mesh there), soft on big plain panels. Roughness and emission are not changed by soot in the game model.
- Mesh: `k.lod = 0.5` (lofts, lathes and tubes get fewer segments), tubes under 6.5 cm radius and boxes under 0.5 m are
  left out, no bevels; then, when the model is still over `--tris` (20000), every mesh gets a Decimate modifier with the
  same ratio, applied by the exporter. Small boxes on a hull lose their shape first; raise `--tris` for a hero model.
- The small parts on a hull (boxes, pipes) do not sit exactly where they sit in the still: leaving out small boxes
  changes the random numbers that follow. Hull shape, layout, hits, holes and breaks are the same as the still.

## The 50 files

Designs chosen from `blender/previews/fleet/sheet.jpg` for a clear whole picture:
hauler 005, blade 012, manta 024, trader 033, needle 045, bubble 051, radial 061, lattice 073, ark 087, shard 093.

| file | maker | design | band | tris | MB | nodes |
|---|---|---|---|---|---|---|
| `hauler_scarred.glb` | hauler | 005 | 1 scarred | 20044 | 0.87 | Debris, Hull, Size |
| `hauler_holed.glb` | hauler | 005 | 2 holed | 19976 | 0.89 | Debris, Hull, Size |
| `hauler_gutted.glb` | hauler | 005 | 3 gutted | 20005 | 0.89 | Debris, Hull, Size |
| `hauler_broken.glb` | hauler | 005 | 4 broken | 20315 | 0.97 | Aft, Debris, Fore, Size |
| `hauler_wreckage.glb` | hauler | 005 | 5 wreckage | 20358 | 1.02 | Aft, Debris, Fore, Mid, Size |
| `blade_scarred.glb` | blade | 012 | 1 scarred | 18850 | 1.29 | Debris, Hull, Size |
| `blade_holed.glb` | blade | 012 | 2 holed | 18833 | 1.28 | Debris, Hull, Size |
| `blade_gutted.glb` | blade | 012 | 3 gutted | 18950 | 1.27 | Debris, Hull, Size |
| `blade_broken.glb` | blade | 012 | 4 broken | 18942 | 1.23 | Aft, Debris, Fore, Size |
| `blade_wreckage.glb` | blade | 012 | 5 wreckage | 19326 | 1.27 | Aft, Debris, Fore, Mid, Size |
| `manta_scarred.glb` | manta | 024 | 1 scarred | 19951 | 1.19 | Debris, Hull, Size |
| `manta_holed.glb` | manta | 024 | 2 holed | 19853 | 1.12 | Debris, Hull, Size |
| `manta_gutted.glb` | manta | 024 | 3 gutted | 19843 | 1.11 | Debris, Hull, Size |
| `manta_broken.glb` | manta | 024 | 4 broken | 19913 | 1.14 | Aft, Debris, Fore, Size |
| `manta_wreckage.glb` | manta | 024 | 5 wreckage | 19947 | 1.17 | Aft, Debris, Fore, Mid, Size |
| `trader_scarred.glb` | trader | 033 | 1 scarred | 19225 | 1.3 | Debris, Hull, Size |
| `trader_holed.glb` | trader | 033 | 2 holed | 19182 | 1.25 | Debris, Hull, Size |
| `trader_gutted.glb` | trader | 033 | 3 gutted | 19200 | 1.24 | Debris, Hull, Size |
| `trader_broken.glb` | trader | 033 | 4 broken | 19657 | 1.26 | Aft, Debris, Fore, Size |
| `trader_wreckage.glb` | trader | 033 | 5 wreckage | 19942 | 1.3 | Aft, Debris, Fore, Mid, Size |
| `needle_scarred.glb` | needle | 045 | 1 scarred | 16868 | 1.19 | Debris, Hull, Size |
| `needle_holed.glb` | needle | 045 | 2 holed | 20003 | 1.27 | Debris, Hull, Size |
| `needle_gutted.glb` | needle | 045 | 3 gutted | 19990 | 1.21 | Debris, Hull, Size |
| `needle_broken.glb` | needle | 045 | 4 broken | 20132 | 1.18 | Aft, Debris, Fore, Size |
| `needle_wreckage.glb` | needle | 045 | 5 wreckage | 20022 | 1.19 | Aft, Debris, Fore, Mid, Size |
| `bubble_scarred.glb` | bubble | 051 | 1 scarred | 19568 | 1.33 | Debris, Hull, Size |
| `bubble_holed.glb` | bubble | 051 | 2 holed | 19644 | 1.25 | Debris, Hull, Size |
| `bubble_gutted.glb` | bubble | 051 | 3 gutted | 19670 | 1.24 | Debris, Hull, Size |
| `bubble_broken.glb` | bubble | 051 | 4 broken | 19684 | 1.27 | Aft, Debris, Fore, Size |
| `bubble_wreckage.glb` | bubble | 051 | 5 wreckage | 19967 | 1.3 | Aft, Debris, Fore, Mid, Size |
| `radial_scarred.glb` | radial | 061 | 1 scarred | 19344 | 1.17 | Debris, Hull, Size |
| `radial_holed.glb` | radial | 061 | 2 holed | 20036 | 1.12 | Debris, Hull, Size |
| `radial_gutted.glb` | radial | 061 | 3 gutted | 19925 | 1.09 | Debris, Hull, Size |
| `radial_broken.glb` | radial | 061 | 4 broken | 20158 | 1.11 | Aft, Debris, Fore, Size |
| `radial_wreckage.glb` | radial | 061 | 5 wreckage | 20411 | 1.17 | Aft, Debris, Fore, Mid, Size |
| `lattice_scarred.glb` | lattice | 073 | 1 scarred | 18500 | 1.31 | Debris, Hull, Size |
| `lattice_holed.glb` | lattice | 073 | 2 holed | 18376 | 1.31 | Debris, Hull, Size |
| `lattice_gutted.glb` | lattice | 073 | 3 gutted | 20009 | 1.34 | Debris, Hull, Size |
| `lattice_broken.glb` | lattice | 073 | 4 broken | 20053 | 1.39 | Aft, Debris, Fore, Size |
| `lattice_wreckage.glb` | lattice | 073 | 5 wreckage | 20220 | 1.34 | Aft, Debris, Fore, Mid, Size |
| `ark_scarred.glb` | ark | 087 | 1 scarred | 17610 | 1.15 | Debris, Hull, Size |
| `ark_holed.glb` | ark | 087 | 2 holed | 17600 | 1.12 | Debris, Hull, Size |
| `ark_gutted.glb` | ark | 087 | 3 gutted | 17507 | 1.09 | Debris, Hull, Size |
| `ark_broken.glb` | ark | 087 | 4 broken | 18246 | 1.15 | Aft, Debris, Fore, Size |
| `ark_wreckage.glb` | ark | 087 | 5 wreckage | 18881 | 1.21 | Aft, Debris, Fore, Mid, Size |
| `shard_scarred.glb` | shard | 093 | 1 scarred | 13022 | 1.0 | Debris, Hull, Size |
| `shard_holed.glb` | shard | 093 | 2 holed | 20111 | 1.24 | Debris, Hull, Size |
| `shard_gutted.glb` | shard | 093 | 3 gutted | 20083 | 1.17 | Debris, Hull, Size |
| `shard_broken.glb` | shard | 093 | 4 broken | 20201 | 1.15 | Aft, Debris, Fore, Size |
| `shard_wreckage.glb` | shard | 093 | 5 wreckage | 20194 | 1.18 | Aft, Debris, Fore, Mid, Size |

All 50 pass the re-import check (2026-11-30); the folder is 60.5 MB with the textures. Pictures: blender/previews/hulks/sheet.jpg.
