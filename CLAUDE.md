# Project memory

Fan-made Star Trek RTS design package plus a playable Godot prototype. `README.md` lists every page, data file and artifact link; `GDD.md` is the design document. Keep both in step with the data.

## Design rules decided so far

- Seven great powers (see `tools/faction_meta.py` FACTIONS); 28 factions in `data/factions.json`.
- **Borg never research.** `tech_tree.json` → `faction_rules.borg`: `research: false`; they assimilate techs and combine them, costing 20 nanoprobes × tier. `tools/tech_access.py` `reachable()` honours this.
- Terraforming runs K → L → M.
- Dominion War era is 2373–2379; `eras.json` and `factions.json` must agree.
- Galaxy map (`data/galaxy_map.json`): Sol-centred light-years, +x toward Beta, +y toward the core (core at 0, 26000). Routes use the stable Bajoran wormhole but skip the unstable Barzan wormhole (opt-in checkbox in the planner); transwarp is Borg only. Match drive speeds are placeholders: Warp 5 = 30, Warp 8 = 60, Warp 9.9 = 110, slipstream = 300 ly per minute of play.
- All numbers are placeholders for balancing.

## Game prototype (`game/`)

### Engine, build, workflow

- **Godot 4.7 .NET (C#)**, chosen for a two-person team (owner + Claude). `game/sim/` is the deterministic simulation (pure C#, `Fix64` fixed point, 15 Hz ticks, no Godot types, state changes only through commands); `game/scripts/` is the Godot side. Rules for sim code are in `game/README.md`; follow them.
- Build/test: `cd game && dotnet build FinalFrontier.sln && dotnet test` (1046 tests at last count, 2026-12-01). Needs .NET 8 SDK (`apt-get install -y dotnet-sdk-8.0` in a fresh container). The Godot 4.7.2 .NET binary does download from github.com releases (2026-11-04), but running it was refused by the permission classifier, so only the owner can run the game unless they allow it; `dotnet build` still type-checks the Godot scripts against GodotSharp. Shaders (`game/shaders/*.gdshader`) can't be compiled here at all: re-read them carefully and ask for Godot's Output-panel errors.
- The sim loads `../data/` (see "Data files" below); `GameData.Validate()` (test `RealDataPassesChecks`) and `DataChecks.All` (test `RealDataPassesTheSharedChecks`) must stay empty.

### Data files

- The 14 data documents are folders `data/<doc>/` of small files, listed in `data/manifest.json`. Details: `docs/notes/data.md`.

### Workflow

- **Owner's loop:** (since 2026-11-09 F5 opens the main menu (`scenes/MainMenu.tscn`); DEBUG there = the old sandbox with F2 and the test panel on the ` key; F6 on Planet.tscn also starts the sandbox) (if the owner sees the old star-system scene, they pressed F6 / Run Current Scene with `System.tscn` open; F5 runs `Planet.tscn`, 2026-11-04) they run it in Godot on Windows (`C:\dev\star-trek-rts\star-trek-rts`, PowerShell) and report "it worked" or what broke. After each step: build, test, commit, push to `main`, then give them the update commands. Godot rewrites `game/project.godot` when the project opens, so their update is: close Godot → `git checkout -- game/project.godot` → `git pull origin main`.
- Things can't be seen here, so after writing Godot code, re-read it for runtime traps (nodes not yet in the tree, sibling-name collisions, API names) before pushing.
- **Craig (second tester):** read `docs/notes/craig.md` before any email to him. His address is not in this public repo. Never mention the Jack raid to him.
- Subagents, the cloud container, Blender install and permissions: `docs/notes/workflow.md`.

### Owner's decisions

- **MVP starts on one planet surface** (GDD §3b): hex grid on 3D terrain; scan from orbit → land the colony pod → survey with rovers → build. Solo first, then a Cardassian rival on the same planet; the star system (`scenes/System.tscn`, `SimDriver`, `data/maps.json` `mvp_duel`, kept point-symmetric, test `MvpMapIsPointSymmetric`) comes later.
- **Priority: building and economy before combat.** Order: economy + construction → shipyard production → combat.
- **Power is a per-base budget on the surface**, not a stockpile.
- **Mining (2026-11-03):** ore must be refined; storage is limited and fills fast (hub vault 1500); early builds are Storage Container + Ore Refinery; the hub makes only a small metal trickle (owner: "small trickle"). Exactly **one Mining Crawler** lands with the colony; more come from the Vehicle Bay (owner picked it next, 2026-11-03). Keep the name "Colony Hub" (owner sometimes calls it the outpost).
- **Big world:** Class M is 128×88 tiles; hexes are `PlanetView.HexWidth` = 25 world units, much bigger than buildings (which keep their size). Mountains are impassable and drawn as towering massifs.
- **Controls:** camera turns in 90° steps (Q / E); buildings rotate in 60° steps (R) to match hex sides (owner was told 90° for buildings is a small change if wanted).
- **HUD** follows the mockup artifact claude.ai/artifact/2evrsmTGmagiQJhMsJuddS (icon resource bar, event feed, minimap, base panel, command card; darker three-level fog).
- **Build menu + building card (2026-11-06,** mockup `docs/mockups/build-card/index.html` = claude.ai/artifact/J2yJS52uJjL63Sex8MSbH2): command card **option C, the slide-up build drawer** (B; the bottom panel keeps a BUILD button and the last three builds as quick tiles; picture tiles with name, cost chips red when short, hotkey, hover tooltip; categories Resources / Industry / Power & crew / Science); the **first pick opens the large centre card**, PLACE (Enter) or a second pick arms placement, the card collapses to the placing strip while placing, Shift+pick skips the card (this replaced pick-to-place); **runtime renders** of the real models (not images in the repo), with a live turning model on the large card; **research-gated buildings hidden** until their tech is known (the greyed "locked" tile is behind `ShowLockedBuildings`); **Vehicle Bay order tiles get vehicle renders** and the vehicle card the large-card treatment; tech tiles keep their icons.

## Area notes (read only the one you need)

The details of each area are in `docs/notes/`. Before work in an area, read its file. After work in an area, update its file, not this one. Keep this file short.

| File | Read it for |
|---|---|
| `docs/notes/data.md` | data folders, loading, layers, draft/promote, release pack |
| `docs/notes/workflow.md` | subagents, cloud container, Blender install, permissions |
| `docs/notes/craig.md` | before any email to Craig; his set-up; sharing pages |
| `docs/notes/sim-core.md` | state hash, command refusal, balance runner, retune |
| `docs/notes/economy.md` | surface, buildings data, storage, ore, parts economy, unlocks, deposit fields, shop/bay/lab panels |
| `docs/notes/vehicles.md` | crawler, rovers, damage, lanes, construction rover, vehicle models, headlights |
| `docs/notes/buildings.md` | building glbs, variety, exocomps, outpost levels, Prefab Habitat |
| `docs/notes/crew.md` | crew models, walkers, people collision |
| `docs/notes/ui.md` | info cards, build menu, helm screen, test panel, menu, tutorial, debug overlay |
| `docs/notes/orbit.md` | orbit view, drop ships, first landing, uplink feed, satellites |
| `docs/notes/worlds.md` | climate, day/night, weather, hostile worlds, domes, rendering, visual pass |
| `docs/notes/space.md` | star system, ship pick, fit-out, ship models, landing field, space jobs |
| `docs/notes/civilizations.md` | civilizations, first contact, ruins, excavation, Dawn of Warp decisions |
| `docs/notes/missions.md` | missions, scout drones, drone pad, relay satellites, dome transits |
| `docs/notes/sounds.md` | sound files, Sfx code, ambient sound |
| `docs/notes/extras.md` | achievements, cosmetics, Jack Skellington raid |
| `docs/notes/status.md` | what is built, what waits on the owner, design docs, mockups with open questions |
| `docs/notes/archive.md` | history only; normally do not read |
| `docs/notes/godot-checks.md` | one list of everything not yet seen in Godot |
| `docs/*-contract.md` | the agreed API and rules of each feature (16 files) |

## How the pages are built

- Each page: `tools/gen_<x>_page.py` reads the data documents through `tools/data_loader.py` (`load("buildings")` joins `data/buildings/…` per `data/manifest.json`) + `tools/faction_meta.py`, replaces `/*DATA*/` in `tools/<x>_page.html`, writes `<x>.html` at the repo root.
- Shared dark "console frame" style; every page ends with a data-checks list, which should come back empty. When a page flags gaps, fix the data rather than the check.
- After any data change: rerun the affected `gen_*_page.py`, then `python3 tools/build_site.py` (builds `docs/` for GitHub Pages; new pages go in its PAGES list and in README).
- Data JSON is hand-formatted: edit the small part files with targeted unique string replacements, not full rewrites. One-object-per-line files (tech_tree, ships, vehicles, hazards) keep that layout. New file → add it to `data/manifest.json` (unlisted files are reported). `tools/gen_data_lab_mockup.py` is a snapshot of the flat pre-split files: run it on an older checkout.
- Test pages with Playwright at 1400 px and 400 px: no horizontal overflow, no console errors.
- Each root page is also published as a claude.ai Artifact (links in README); republish after regenerating. Artifacts are private until shared from the page's Share menu.

## Repo

- github.com/frickmanSTFC/star-trek-rts, public, branch `main`. Site: https://frickmanstfc.github.io/star-trek-rts/ once Pages is enabled (Settings → Pages → `main` / `docs`; still to do by the owner).
- Commits: author `frickMan` with the owner's email; committer Claude `noreply@anthropic.com` (`GIT_COMMITTER_NAME=Claude GIT_COMMITTER_EMAIL=noreply@anthropic.com git -c user.name=frickMan -c user.email=<owner email> commit …`) so commits are signed and show as Verified. The owner has OK'd pushing each finished step to `main`.
- The session proxy blocks GitHub collaborator and Pages API calls, so those are done by the owner in the web UI.
- Blender scene: `blender/build_colony_pod.py` builds `colony_pod.blend` (see README for flags).
