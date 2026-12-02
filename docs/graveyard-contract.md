# Graveyard contract

Design page: `docs/mockups/derelict-field/index.html` (claude.ai/artifact/EXspsYijUdrJ1y2yR1vAMy). Read it first: it
has the site view, the three scan beams, the ten readings, the five damage levels, the jobs table and one worked
example (field G: five hulks and their readings and jobs). Ship pictures: `docs/mockups/ship-designs/index.html`
(100 renders from `blender/build_fleet.py`). This builds on `docs/space-jobs-contract.md`: sites, site scan, coming
alongside, away teams, towing, salvage and the hold, hull and crew loss, fit-out levers. Every number is a placeholder
and lives in data.

## Decided (owner 2026-11-29: "Yes, build Graveyard"; the page's recommendations stand)

- **One site, several hulks.** A graveyard is one space site (`SiteKind.Graveyard`, letter G) with 3 to 6 hulks. About
  one generated system in three has one (own hash salt, so the other sites of a system stay as they are). Detected and
  Identified like any site (`SiteScanCommand` identifies the field and lists the hulks as grey contacts).
- **Hulks.** Each hulk has a maker (a model family: `hauler`, `blade`, `manta`, `trader`, `needle`, `bubble`,
  `radial`, `lattice`, `ark`, `shard`), a design number (1 to 100, the picture and model of `build_fleet.py`), a damage
  band and a hull percent inside the band, an origin line, and ten readings. All rolled from the site's hash (never
  `sim.Rng`). Bands, the same cuts as our own hull: Scarred 75–100, Holed 50–75, Gutted 25–50, Broken 5–25,
  Wreckage below 5. A field has a spread of bands (not five wrecks).
- **Hulk scan.** `HulkScanCommand` from the flagship holding at the site. Seconds by hulk size × the `sweep_time` lever
  × 1.3 while the sensors are down. Three passes in turn: surface sweep (structure, radiation, signals), deep sweep
  (energy, weapons, air, cargo), focus beam (life signs, data, unknown). A reading becomes known when the scan passes
  its share of the progress, in that order. **Progress is kept**: leaving the site or starting another hulk stops the
  scan, and it continues from where it was. With the sensors down the focus-beam readings stay unknown until they
  work again. One hulk at a time per ship. **Readings are always true** (no false readings in this build).
  A scan is always safe.
- **Readings.** Each has a state from a table in data (by maker family and band, weights), a text for the card, a
  level 0–100 for the bar, and a spot on the hull for a pin (fractions of the hull's half size: x across, y up, z
  along). States that matter: structure (sound / holed / in two / wreckage), radiation (low / medium / high leak),
  signals (silent / beacon / pattern / lifepod beacon), energy (none / cold / idle / power cells / reactor failing),
  weapons (none / dead / live automatic), air (none / some decks), cargo (none / containers / ore / munitions /
  plates), life (none / remains / cold sleep / survivors / unknown life), data (none / core whole / core damaged /
  core locked / recorder), unknown (nothing / a source).
- **Jobs come from readings and from the ship.** Each job is offered by a reading state; it needs capability levels
  and hold room; it takes seconds of work at the site; it pays a reward. A job the ship cannot do stays listed with
  the reason ("needs Defense 2 (you have 1)"). Capabilities are levels 0–3 worked out from what exists: `sensors`,
  `engineering`, `science`, `defense` from the division strength (crew on duty) in cuts set in data, `tractor` from
  the tractor system working + the Engineering level, `medical` from Science + medical stores aboard, `hold` = free
  containers. The jobs of the page: wake or carry sleepers (medical 2, hold), rescue survivors before the air ends
  (hold; a timer), study unknown life (science 2, medical 1), make a failing reactor safe (engineering 2; a timer from
  the first scan pass that reads it; if it runs out the hulk is lost with its finds and a ship alongside takes hull
  damage), pull power cells (engineering 1, hold), disable live guns (defense 2), seal a radiation leak (engineering
  1), carry cargo off (hold), read a data core (science 1; locked: 3), tow a sound hulk (tractor 2; uses the towing
  rules), cut plates (engineering 1, hold).
- **Risks at the site.** Live guns fire once at a ship that starts a job on that hulk before they are disabled
  (hull damage from data). A radiation leak makes every job on that hulk take three times as long until it is sealed.
- **The story.** Hulks with a data reading that can be read carry a log piece (most fields have four). A finished
  data job gives its piece. Three pieces = the player knows what happened here: a story line from a small table in
  data, research, and a follow-up site placed in the system (a derelict the long-range scan now shows).
- **Missions.** A pool job in `data/missions/space_jobs.json`, "What Happened Here": scan every hulk of a graveyard,
  then hold three log pieces. Mission vocabulary for it (condition `graveyard` with scanned / pieces / story).
- Colony ships take part under the space-jobs rule (only sites within one flight of the colony body).

## Shared API (names fixed; the sim agent may add members and lists them under "Sim side, filled in")

Sim, new file `game/sim/Space/Graveyard.cs` (partial `StarSystemState`):

- `enum HulkBand { Scarred = 1, Holed, Gutted, Broken, Wreckage }`
- `enum ScanReading { Structure, Radiation, Signals, Energy, Weapons, Air, Cargo, Life, Data, Unknown }`
- `enum ScanPass { Surface, Deep, Focus }`
- `record ReadingView(ScanReading Kind, ScanPass Pass, bool Known, string State, string Text, int Level, float PinX, float PinY, float PinZ, bool HasPin)`
- `record HulkJobView(string Id, string Title, string Text, bool Open, string? Problem, int Seconds, float Progress, bool Active, bool Done, string Reward, int TimerSeconds)`
  (`TimerSeconds` −1 = no timer)
- `record HulkView(int Index, string Name, string Maker, int Design, HulkBand Band, int HullPercent, bool BandKnown, string Origin, int Size, float ScanPercent, bool Scanning, ScanPass? ActivePass, bool Lost, IReadOnlyList<ReadingView> Readings, IReadOnlyList<HulkJobView> Jobs, bool LogPiece)`
  (`Name` like "G-1"; `Size` 1–5; `Jobs` empty until the scan is complete)
- `record GraveyardView(string SiteId, string Title, IReadOnlyList<HulkView> Hulks, int LogPieces, int LogPiecesNeeded, bool StoryKnown, string StoryText, IReadOnlyDictionary<string, int> Capabilities)`
- `GraveyardView? GraveyardOf(int player, string siteId)` (null when the site is not an identified graveyard)
- `string? HulkScanProblem(int player, string siteId, int hulk)`, `string? HulkJobProblem(int player, string siteId, int hulk, string jobId)`
- Commands: `HulkScanCommand(int Player, int ShipId, string SiteId, int Hulk)` and
  `HulkJobCommand(int Player, int ShipId, string SiteId, int Hulk, string JobId)`, with the next two free
  `CommandHash` tags after `ShipHoldCommand`; a second `HulkScanCommand` on the hulk being scanned stops the scan, a
  second `HulkJobCommand` on the active job calls it off (progress lost).
- `DebugSpaceField`: `SpawnSite` accepts `graveyard`; new fields `HulkScan` (finish the scan of hulk Value at site Id)
  and `HulkBand` (set the band of a hulk).
- Achievement or feed events are not required; `Version` must change when a view changes.

## Agents and their files

**SIM** (`game/sim/`, `game/tests/`, `data/`, this file's "Sim side, filled in"; not `game/scripts/`, not `blender/`):
data file(s) in the maps document for the graveyard rules, reading tables, jobs, story lines (+ `data/manifest.json`),
loader and `Validate` checks, the site kind in generation, the hulk scan, capabilities, jobs with rewards through the
existing hold / salvage / survivors / research / latinum paths, risks, the story and its follow-up site, the pool
mission, debug fields, hashing (planet-only and balance hashes must not change; the same system game twice gives the
same hashes), tests `GraveyardTests` (generation over many seeds, scan passes and kept progress, sensors down, each
job on the real rules for every space ship and both colony ships, refusals change nothing, the story, twice = same
hashes), fuzz kinds for the two commands, `CommandHashCoversEveryCommandType`. `dotnet build FinalFrontier.sln &&
dotnet test` green.

**MODELS** (`blender/`, `game/models/space/`, `blender/previews/`): a game export for `blender/build_fleet.py`
(`--game <path.glb>`): game materials for every fleet material (the `C.EXTRA` game specs are still `None`), thinned
mesh, bow to Godot −Z, metres. One file per hulk model under `game/models/space/hulks/`: for each of the ten makers
two designs × the five damage bands is too many files, so: per maker **one design at each of the five bands** (50
glbs, named `<maker>_<band>.glb`, e.g. `blade_gutted.glb`), each under about 60k triangles and 3 MB, shared textures
in one folder so they are not copied 50 times. Broken and wreckage models keep their parts as separate nodes (`Fore`,
`Aft`, `Mid`, `Debris`) so the view can drift them. Empty nodes for the view: `Size` (extras: half width, half height,
half length) and nothing else. `blender/glb_check.py` style re-import check. Notes in `blender/fleet.md`.

**VIEW** (`game/scripts/` only; after the SIM branch is merged; commands only, after the sim's own problem check;
render-only): the graveyard on the system plot (its own glyph, letter G, hulk count), the site view with the hulk
models from `game/models/space/hulks/` by maker and band (stand-in boxes when a file is missing), slow tumble, loose
parts drifting, the three beams from the flagship (cyan surface fan sliding along the hull with a frame round the
slice, amber deep fan the other way, pink focus beam jumping between found pins), pins with labels as readings become
known, the readout panel (ten rows with bars, hulk list least to most damage, SCAN button, jobs with OPEN / CANNOT and
the reason, progress bars, timers), the log pieces line and the story card, a ping sound per new reading from the
existing sound set, F9 SPACE buttons for the new debug fields. `dotnet build` green; re-read for Godot runtime traps;
list what must be checked in Godot in `docs/notes/godot-checks.md`.

## Sim side, filled in

Built by the SIM agent (2026-11-30). Every number is a placeholder in data; `Validate()` checks all of it.

**Data.** `data/maps/graveyard.json` (maps document, in the manifest after `maps/events.json`; notes in its
`_notes_graveyard`). It adds the kind `graveyard` ("Derelict field", letter G, site scan 30 s, size 4–5, variants battle /
ambush / plague, hazardous) to the `space_sites` kinds, and a table `graveyard` (`GameData.Graveyard` = `GraveyardRules`,
`sim/Data/GraveyardDefs.cs`: read, and checked by `ValidateGraveyard`): `generation` (chance 33, hulks [3, 6]), `scan`
(25 s + 4 s × size), `bands` (hull ranges), `makers` (weight, size, origin lines), `capabilities` (cuts 15 / 25 / 35 percent,
divisions, medical_science 1), `risks` (guns_hull [10, 20], leak_slow 3), `readings` (per reading its states: weights by
band and maker, text, n, level, pin, leak / guns / piece), `jobs` (15), `story` (pieces 3, research 80, follow_up derelict
80–160 units from the field, one line per variant). `data/missions/space_jobs.json`: pool job `graveyard_story`, titled
"The Graveyard: What Happened Here" (the debris job already has the id `what_happened_here` and the title "What Happened
Here"): identify the field → scan every hulk → hold three log pieces; 40 latinum + 60 research. Vocabulary in
`missions/notes.json`.

**The fixed API** is in `game/sim/Space/Graveyard.cs` exactly as named above. What the fields mean:
- `ReadingView`: until `Known`, `State` and `Text` are "", `Level` 0, no pin. `State` is the data id (`sound`, `holed`,
  `in_two`, `wreckage`; `low`, `medium`, `high`; `silent`, `beacon`, `pattern`, `lifepod_beacon`; `none`, `cold`, `idle`,
  `power_cells`, `reactor_failing`; `none`, `dead`, `live`; `none`, `some_decks`; `none`, `containers`, `ore`,
  `munitions`, `plates`; `none`, `remains`, `cold_sleep`, `survivors`, `unknown_life`; `none`, `core_whole`,
  `core_damaged`, `core_locked`, `recorder`; `nothing`, `source`). `Level` 0–100 (structure: the hull percent). Pin
  values are each −0.9..0.9 (x across, y up, z along), 0 without `HasPin`. There is no pin label: use the reading's name.
- `HulkJobView`: `Open` = it can be started now, or it is the running job; `Problem` = why not (null when Open or Done);
  `Seconds` = how long it takes now (a leak included); `Progress` 0..1 (1 when done); `Reward` = a ready line ("2 × Alien
  power cell", "+62 research · a log piece"); `TimerSeconds` = seconds left, 0 = it ran out, −1 = no timer or done.
- `HulkView`: `Index` 0-based (what the commands take), `Name` "G-1"… (index + 1); hulks are in order of hull, least damage
  first. `Maker`, `Design` (= 10 × the maker's place in build_fleet.py + 1..10) and `Size` are always given. `Band` and
  `HullPercent` are the real values even before the scan: show them only when `BandKnown` (the structure reading is in).
  `Origin` is "" until the surface sweep is done (three readings). `ScanPercent` 0..100. `ActivePass` = the pass now
  running, null when not scanning. `Jobs` is empty until the scan is complete, and for a lost or towed hulk. `LogPiece`
  = the data reading is known and the hulk carries a piece (it stays true after the piece is taken).
- `GraveyardView`: `Title` = the site's name ("Derelict field G"); `StoryText` is "" until `StoryKnown`; `Capabilities`
  keys `sensors`, `engineering`, `science`, `defense`, `tractor`, `medical` (levels 0–3) and `hold` (free containers).
- `GraveyardOf` is null until the site is Identified (and for any site that is not a graveyard).
- `HulkScanProblem` / `HulkJobProblem` return null for the hulk being scanned / the running job too (the order then
  stops it). `HulkJobProblem` says what the ship lacks first: "needs Defense 2 (you have 1)", "needs Hold room 4 (you have
  2)"; then "the ship must be at …", "the ship is crippled", "busy: another job is running", a critical hull.
- `HulkScanCommand`, `HulkJobCommand`: `CommandHash` tags 47 and 48. The ship must be the player's flagship, holding at
  the site (`ship.AtSite`).
- `DebugSpaceField.HulkScan`: Id = site, Value = hulk index; it also makes the site Identified for the target player.
  `DebugSpaceField.HulkBand`: Id = site, **Value = hulk × 10 + band** (1 scarred .. 5 wreckage); the hull becomes the
  band's top and the readings (and so the jobs) are rolled for the new band. `SpawnSite` with Id `graveyard` works as for
  any kind (Value = variant index or −1).

**Added members.**
- `SiteKind.Graveyard` (last in the enum; data id `graveyard`).
- `HulkView.Towed` (bool, init): the hulk left the field in tow (hide its model; it is a derelict site of its own now).
- `int StarSystemState.Capability(int player, string id)`: one capability (the keys above; 0 for anything else).
- `int StarSystemState.HulkScanSeconds(int player, string siteId, int hulk)`: seconds a whole scan of that hulk takes this
  player now (size, the `sweep_time` lever, sensors down); −1 when the site is not an identified graveyard.
- `(int Scanned, int Hulks, int Pieces, int PiecesNeeded, int PiecesInReach, bool Story)? StarSystemState.GraveyardProgress(int player, string siteId)`:
  null when not an identified graveyard. `Scanned` counts lost and towed hulks too; `PiecesInReach` = pieces held + pieces
  that can still be read.
- `SiteReportFor` rows for a graveyard: HULKS, SCANNED "2 of 5", LOG PIECES "1 of 3" (or "we know what happened here").
  It offers no work actions and no away team: the site card needs SET COURSE and SCAN only.
- `GraveyardRules` (`sim.Data.Graveyard`): `Jobs` (`HulkJobDef`: Id, Title, Text, Reading, States, Needs, Seconds, Timer,
  Effect, Piece, reward fields), `Bands`, `Makers`, `Pieces`, `LineOf(variant)`, and the static lists
  `GraveyardRules.Capabilities` and `GraveyardRules.MakerIds`.
- Mission condition `graveyard` { site, state: `scanned` | `pieces` | `story`, count }.

**Rules as built.**
- **Generation.** After every other site, on its own salt, and with its own site number (id `s9000`), so every other
  site of a system has the id, seed and place it had before; a system without a field hashes exactly as before. Bands are
  taken in turn from a rolled start, so 3 to 5 hulks all differ. The first three hulks rolled always have a readable
  data reading, so every field holds at least three log pieces. A field spawned by the test panel or a mission takes the
  next normal site number and is named "Derelict field G-12".
- **Scan.** Progress per player and hulk in units (1,000,000 = done; a reading every 100,000, in enum order). One scan
  per ship; an order for another hulk moves the scan. Leaving the site, being crippled or the hulk being lost stops it;
  the progress stays. With the sensors down it runs × 1.3 slower (ship_status `sensors.scan`) and waits at 70%. A scan
  never costs hull. `Version` changes when a reading becomes known, when a scan starts, stops or completes; the
  percentage itself moves every tick without a `Version` change (as `SiteScanShare` does): read it each frame. The
  same holds for a job's `Progress` and `TimerSeconds`; a job starting, finishing, being called off or timing out
  changes `Version`.
- **Shared and own.** Hulks, jobs done, timers, a hulk lost or towed are the same for every player. Scan progress, log
  pieces and the story are each player's own.
- **Jobs.** One job per ship at a time (a scan may run beside it). The ship holds at the site; there is no coming
  alongside. The reward's hold room is checked at the start and again at the end. `tow_hulk`: when it finishes the hulk
  leaves the field as a new site (kind `known_derelict`, named "Hulk G-1", cold reactor, worked out for that player) in tow
  behind the ship at once: from there the towing rules apply unchanged (flights × 1.6, DROP at a station or the colony,
  RELEASE). Every other job on that hulk is gone with it.
- **Capabilities.** `sensors` / `engineering` / `science` / `defense`: the division's crew on duty × 100 ÷ the crew the
  ship started with, counted against the cuts 15 / 25 / 35. `tractor`: 0 while it is down, else the engineering level, at
  least 1. `medical`: 1 with science 1 or more, + 1 per medical store aboard, at most 3. `hold`: free containers.
- **Timers** start the moment any player's scan first reads that reading. `rescue_survivors` 360 s: after that the job is
  gone ("too late: the time ran out"). `safe_reactor` 300 s: after that the hulk is Lost with everything aboard, and a
  ship with a job running on that hulk takes 15 hull.
- **Risks.** Live guns fire once per player, at the start of that player's first job on the hulk that is not
  `disable_guns` (hull 10–20, rolled on `sim.Rng`). A leak (radiation medium or high) makes every job but `seal_leak`
  take 3 × as long until it is sealed.
- **Story.** A finished data job (`read_core`, `break_lock`, `take_recorder`) gives that hulk's piece to the player who
  did it. At three: `StoryKnown`, 80 research, and a `derelict` site 80–160 units from the field, Detected for that
  player (the existing "Quiet Hulk" pool job can then be offered on it).
- **Ship log lines** for: a scan complete, a job done (with its reward) or called off, time running out, the story, the
  new contact; hull damage is logged by the existing damage line.

**Hash.** New state is hashed in system games only, and only when used: the field block (`AddGraveyardsToHash`) only in
a system that has a graveyard, a flagship's scan / job run only while one runs. Planet-only games and the balance runner
are untouched (no code on their path changed; pool jobs are only added to games with a star system). A system game
without missions has a new hash only when it has a field (about one in three); a system game with missions on always
has one (its book holds the new pool job).

**Tests.** `GraveyardTests` (20): generation over 120 seeds (share with a field, the other sites identical to a data copy
with chance 0, hulk count, bands, makers and designs, at least three pieces), bad data reported, the same game twice,
the three passes and kept progress (another hulk, stopping, leaving and coming back), sensors down, every job on each of
the six ships twice with the same hashes (refused with the reason first, then given what it needs through the test
panel), calling a job off, guns, leak, the failing reactor, survivors' air, a tow handed in at the station, the band debug
field, refusals changing nothing (twin games), the story with its follow-up site and the pool job.
`SpaceJobFuzzTests` sends both commands and spawns fields (+ invariants). `CommandHashCoversEveryCommandType` covers
the two new commands. Changed expectations (no recorded hash had to change): `SpaceSiteTests.SitesAreRolledFromTheSeed…`
(the phase 1 site count leaves the graveyard out), `AsteroidTests.AsteroidsAreRolledAfterTheOtherSites…` and
`SpaceEventTests.PhaseOneAndTwoSitesAreWhereTheyWere…` (the compared lists leave the graveyard out: it is placed clear
of the asteroids and storms, so it moves when they are taken away), `SpaceJobTests.ThePoolIsOffered…` (the pool lists
`graveyard_story`).

**Not done / open.**
- Readings of one hulk are rolled one by one: a hulk can read "lifepod beacon" with no survivors. No job comes from
  signals, air or munitions.
- Colony ships were tested without landing first. The one-flight rule applies to the pool job's offer (as for every
  space job), not to flying to a field.
- A hulk whose data job was done by another player has no piece left for you (jobs are shared).
- A field is never "worked out" (Spent): it stays on the plot.
- Achievements do not hear any of it. The Python pages (`tools/`) were not touched or re-run.

## View side, filled in

Built by the VIEW agent (2026-11-30). Render-only; `dotnet build` green; **not seen in Godot** (list in
`docs/notes/godot-checks.md`, "Graveyard view").

**Files** (all `game/scripts/`).
- `HulkModels.cs` (new): `PathOf(maker, band)` = `res://models/space/hulks/<maker>_<band>.glb`; `Build(maker, band, size,
  out half)` = a new instance and the hull's half extents in metres (the `Size` node's extras, else the mesh box);
  switches vertex colour as albedo on (soot); a missing file = boxes with the same node names and one warning per file.
  `Part(model, name)` finds `Aft` / `Fore` / `Mid` / `Debris`.
- `OrbitView.Graveyard.cs` (new, partial `OrbitView`): `SetGraveyard(GraveyardView? view, int picked, float panelInset)`
  (the driver calls it every frame), `BeamSurface` / `BeamDeep` / `BeamFocus` colours, `HulkScale` (0.25 drawn units
  per metre). Hulk places from an FNV hash of site id + index (a golden-angle spiral). Hooks in `OrbitView.Sites.cs`
  (the scene key, `BuildSiteModel` split out, the camera distance, the ship's spot) and `OrbitView.cs` (`ViewCentre`
  moves left by half the readout while it shows).
- `GraveyardPanel.cs` (new): `Show(view, picked, scanProblem, rules, area)`, events `HulkPicked(int)`, `ScanPressed`,
  `JobPressed(jobId)`, `Closed`; `IsOverUi`, `WidthShown`; shared `ReadingName` / `ReadingColour` / `PassName` /
  `PassColour` / `BandColour`.
- `PlanetDriver.Graveyard.cs` (new): reads `GraveyardOf` once per sim tick (and on a `Version` change), feeds the orbit
  view and the readout, event lines and sounds, the two orders. Hooks in `PlanetDriver.Sites.cs` (`SetupSpace`,
  `SpaceBlocksMouse`, `UpdateSpace`, `SpaceKey`) and `PlanetDriver.cs` (rail button `yard:panel`).
- `SpaceOrders.cs`: `HulkScan(sim, player, shipId, siteId, hulk, when)`, `HulkJob(…, hulk, jobId, when)` (problem check
  first, as the others).
- `SystemPlot.Sites.cs`: glyph `Graveyard` (the letter G and two plates, rust), `KindWord` "GRAVEYARD", "· n HULKS" on
  the label once identified.
- `TestPanel.Space.cs`: "Spawn a derelict field"; with a graveyard picked in the site list: hulk 1–6, "Finish its scan"
  (`HulkScan`), the five band buttons (`HulkBand`, Value = hulk × 10 + band).

**Keys** (in orbit, at a field, globe displays): G = the readout (also HULKS on the rail), 1–6 = pick a hulk, S = scan
the picked hulk / stop its scan, Esc = close the readout (after the away-team picker and the status screen).

**As built / differences.**
- Sizes: the hulks keep their real relation to each other (metres × 0.25); the flagship is drawn 20 long as at every
  site, so it is larger against them than it is.
- A field that is not identified yet shows no model (the sim gives no hulk list before that: `GraveyardOf` is null).
- A lost or towed hulk's model is hidden. One beam shows at a time, by `ActivePass` (the design page overlaps them).
- Sounds: a new reading = `ui/click` pitched up; a job done and the story = `ui/tutorial_done`; a hulk lost =
  `ui/error` pitched down. Event lines: one per new reading (more than three at once = one line). Job done, time ran
  out / hulk lost, the story and the new contact are the sim's ship-log lines, which the feed already shows.
- "OPEN" lists the capability levels a job needs from `GraveyardRules.Jobs[].Needs`; the hold room a reward takes is
  only in the sim (it shows in the CANNOT reason).
- Not built: picking a hulk by clicking it in the 3D view (the list and 1–6 do it).

## Part 2: docking, jobs you can watch, derelict missions

Owner 2026-12-01: "make a few missions of a derelict ship. when we are disabling the weapons, what is the ship doing to
'disable' them. I would like to see something happening. Also, we should try to also dock with the ships". The owner
gave no detail; these are the lead's decisions. Numbers are placeholders in data.

### Decided

- **Every job is a row of steps on the hull.** A job has `Steps` (1–8, from data and the hulk's hash) and a spot on the
  hull for each step. Progress finishes the steps one after the other, so the view can show the work moving over the
  hull. What the ship is doing, per job kind (the view draws it; the sim only names the kind and the spots):
  - `guns` (disable live guns): the hulk has 2–6 gun mounts. The flagship first blinds her fire control with a sensor
    pulse (step 0, the whole hulk), then burns out one mount per step with a short precise shot. The mounts track the
    flagship until their step is done. If the job is called off, the mounts already burnt stay dead (kept progress for
    this job only: `StepsDone` is kept).
  - `reactor` (make a failing reactor safe): an engineering team works at the reactor spot; steps = venting the coolant
    lines one by one.
  - `leak` (seal a radiation leak): one spot, a sealing beam.
  - `cells`, `cargo`, `plates`: one item per step moves from its spot to the flagship on the tractor.
  - `sleepers`, `survivors`: one pod or person per step comes across.
  - `data`: a data link from the core's spot; steps = memory banks read.
  - `life`, `source`: a study beam at the spot.
  - `tow`: the tractor line takes hold (existing towing).
- **Docking.** `HulkDockCommand` on a hulk whose band is Scarred, Holed or Gutted, and Broken at its larger half; never
  Wreckage. The flagship matches the hulk's tumble and holds her steady with the tractor (the tractor must work), flies
  in and locks on: `dock.seconds` × the `alongside_time` lever. Undocking takes `dock.undock_seconds`; a second
  `HulkDockCommand` undocks; a course order undocks first and then leaves (the flight starts when the undock is done).
  One hulk at a time. Docking with live guns: they fire once, as for a job. Docked on a hulk whose reactor fails: twice
  the hull damage.
- **What docking is for.** Jobs are `range` jobs (from where the ship holds: guns, leak, cargo, plates, tow, source) or
  `dock` jobs (need the ship docked: sleepers, survivors, cells, data, life, reactor). A `dock` job on an undocked hulk
  stays listed with the reason "dock first". Docked, the `range` jobs of that hulk run `dock.range_speed` times faster.
  A hulk scan does not need docking and still works docked.
- **Three missions about one derelict** (pool jobs in `data/missions/space_jobs.json`; each places its own lone hulk: a
  graveyard site with one hulk whose maker, band and readings the mission fixes). A mission is only offered to a ship
  that can do its key job (capability levels), so "missions are based on what you can do":
  - **Silence the Guns** (needs defense 2): a gutted warship (`blade`) with live guns and a locked core. Scan her,
    disable the guns, dock, read the core (science 3 opens the lock; without it the core is carried to a station for
    half the reward: the mission accepts either).
  - **Cold Sleep** (needs medical 2): a scarred hauler with people in cold sleep. Scan, dock, bring the sleepers
    aboard, deliver them to a station or the colony.
  - **Dead Reckoning** (needs engineering 2, tractor 2): a holed trader whose reactor is failing. Reach her and scan
    before the timer ends, make the reactor safe, tow her to a station or the colony.

### Shared API additions (names fixed)

- `HulkDockCommand(int Player, int ShipId, string SiteId, int Hulk)`, the next free `CommandHash` tag.
- `string? HulkDockProblem(int player, string siteId, int hulk)` (null = the order is accepted; it docks or undocks).
- `HulkView` gains `bool Docked`, `float DockProgress` (0–1 while docking or undocking, −1 otherwise), `bool Undocking`,
  `int Guns` (gun mounts, 0 = none), `IReadOnlyList<HullSpot> GunSpots`.
- `record HullSpot(float X, float Y, float Z)` (fractions of the hull's half size, like the pins).
- `HulkJobView` gains `string Kind` (the list above), `bool NeedsDock`, `int Steps`, `int StepsDone`,
  `IReadOnlyList<HullSpot> Spots` (one per step).
- `GraveyardView` gains `int DockedHulk` (−1 = not docked or docking).
- Mission vocabulary: an action that places a lone hulk (maker, band, fixed reading states), conditions for a hulk
  scanned / docked / a job done, and an offer gate by capability level. Debug: a field to dock at once.
- `Version` changes when docking starts, ends or a step finishes.

### Agents

**SIM 2** (`game/sim/`, `game/tests/`, `data/`, "Part 2 sim side, filled in" at the end of this file): the above;
existing graveyard behaviour and all hashes of games without these commands unchanged except where a job's step data
must be rolled (say so); tests `GraveyardDockTests` (dock, undock, course while docked, guns fire once, reactor while
docked, dock jobs refused undocked, range jobs faster docked, step progress, guns keep burnt mounts, each of the three
missions played on the real rules twice with the same hashes, offer gate by capability), fuzz for the new command.

**VIEW 2** (`game/scripts/` only, after SIM 2 is merged; "Part 2 view side, filled in"): the DOCK / UNDOCK button and
state on the readout, "dock first" on jobs, step dots on a job's progress bar; the docking move in the site view (the
hulk's tumble eases to a stop, the flagship flies from its holding place to the hulk's side, a docking tube built from
primitives extends and its lamps turn green; the reverse to undock); the job action per kind as listed under
"Decided": gun mounts as small turret shapes at `GunSpots` that turn to follow the flagship, the sensor pulse, a short
bright shot and sparks per mount and the mount going dark; items riding a tractor beam to the flagship; work lights,
sealing and study beams at their spots; a data link. All effects from primitives and `ImmediateMesh`, additive and
unshaded like the scan beams, no new shader unless tiny. Sounds from the existing set.

## Part 2 sim side, filled in

Built by the SIM 2 agent (2026-12-01). Every number is a placeholder in data; `Validate()` checks all of it. Code:
`game/sim/Space/Graveyard.cs` (the part 2 blocks), `game/sim/Data/GraveyardDefs.cs`, `game/sim/Missions/MissionSpaceJobs.cs`,
`game/sim/Data/GameData.Missions.cs`. Tests: `game/tests/FinalFrontier.Sim.Tests/GraveyardDockTests.cs`.

**The fixed API, exact signatures.**
- `public sealed record HulkDockCommand(int Player, int ShipId, string SiteId, int Hulk) : Command(Player)`, `CommandHash`
  tag **49**. `Hulk` is the 0-based index. The ship must be the player's flagship. On the hulk it is docked or docking
  with, the order undocks (a docking is broken off the same way: it then takes the whole undock time).
- `public string? HulkDockProblem(int player, string siteId, int hulk)`: null = the order is accepted (docks, or undocks
  on the hulk the ship is docked or docking with). Reasons, in this order: no such field / hulk / ship, "G-1 is lost",
  "G-1 was towed away", "busy: call the job off first" (docking and undocking both wait for a running job), "docked with
  G-2: undock first", "undocking already", "G-1 is wreckage: nothing to dock with", "the ship must be at …", a Starfleet
  hold, "the ship is crippled", "the tractor is down: it holds her steady while we dock", "another ship is docked with
  G-1", a critical hull.
- `public sealed record HullSpot(float X, float Y, float Z)`: each −0.9..0.9, fractions of the hull's half size (x
  across, y up, z along), the same frame as the pins. (0, 0, 0) = the whole hulk.
- `HulkView` (init members, defaults in brackets): `bool Docked` (this player's flagship is locked on), `float
  DockProgress` (0..1 while docking **and** while undocking, both run 0 → 1; **−1** otherwise, also when docked),
  `bool Undocking`, `int Guns` (mounts of live guns; **0** = none, and 0 until the weapons reading is known; it keeps its
  count after the guns are disabled), `IReadOnlyList<HullSpot> GunSpots` (`Guns` of them; empty with 0).
- `HulkJobView` (init members): `string Kind`, `bool NeedsDock`, `int Steps` (1..8), `int StepsDone` (0..Steps: a running
  job counts up; a done job = Steps; a guns job that was called off keeps its count), `IReadOnlyList<HullSpot> Spots`
  (exactly `Steps` of them, in step order). `Seconds` is what the job takes now (a leak and the docked speed included).
  `Progress` of a called-off guns job is `StepsDone / Steps` (every other job: 0).
- `GraveyardView.DockedHulk` (init, default −1): the index of the hulk this player's flagship is docked with, docking
  with or undocking from; **−1** = none of those.
- `Version` changes when docking starts, locks on, undocking starts and ends, when a step finishes, and when a course is
  held for an undock. `DockProgress` and `Progress` move every tick without a `Version` change (read them each frame).

**Which job is which** (`HulkJobView.Kind`; `NeedsDock` = dock job):

| Job id | Kind | Dock or range | Steps | Spots |
|---|---|---|---|---|
| `disable_guns` | `guns` | range | 1 + `Guns` (3..7) | [0] = (0, 0, 0) the pulse, then `GunSpots` in order |
| `safe_reactor` | `reactor` | dock | 3..5 by the hash | at the energy pin, close together |
| `seal_leak` | `leak` | range | 1 | the radiation pin |
| `pull_cells` | `cells` | dock | one per cell | [0] = the energy pin, the others spread round it |
| `carry_cargo`, `carry_ore` | `cargo` | range | one per container | [0] = the cargo pin, the others spread round it |
| `cut_plates` | `plates` | range | one per piece | [0] = the cargo pin, spread |
| `wake_sleepers` | `sleepers` | dock | one per sleeper | [0] = the life pin, spread |
| `rescue_survivors` | `survivors` | dock | one per person | [0] = the life pin, spread |
| `read_core` (3..6), `break_lock` (4..6), `take_recorder` (1), `take_core` (1) | `data` | dock | by the hash | at the data pin, close together |
| `study_life` | `life` | dock | 2..4 | at the life pin |
| `study_source` | `source` | range | 2..4 | at the unknown pin |
| `tow_hulk` | `tow` | range | 1 | a spot by the hash (the structure reading's) |

"Spread" = up to a third of the half size from the first spot, "close" = up to an eighth. Steps finish at equal shares of
the job's time, one after the other.

**Added members.**
- `int StarSystemState.HulkDockSeconds(int player)`: seconds docking takes this player now.
- `bool HulkDocked(int player, string siteId)`, `bool HulkJobDone(string siteId, string jobId)`, `bool HulkJobLost(string
  siteId, string jobId)`, `bool NoHulkToDock(string siteId)`, `bool InPort(int player)`: what the missions ask.
- `DebugSpaceField.HulkDock` (the debug field; last in the enum): **Id = site, Value = hulk index**. The target player's
  flagship, which must hold at that field, is docked with the hulk at once: no flying in, no guns, no tractor check; a
  dock with another hulk is moved. Refused for a wreckage, lost or towed hulk, and when docked with it already.
- `HulkJobDef.Kind`, `.Dock`, `.StepsMin`, `.StepsMax`; `GraveyardRules.DockSeconds`, `.UndockSeconds`, `.RangeSpeed`,
  `.DockReactorHull`, `.GunMountsMin`, `.GunMountsMax`, `GraveyardRules.JobKinds`, `GraveyardRules.MaxSteps` (8).
- New job `take_core` (reading data, state `core_locked`, dock, 40 s, no needs): one `data_core` salvage item in the hold.
- `SpaceSite.Name` is settable inside the sim (a lone hulk's site is renamed).

**Data keys added** (`data/maps/graveyard.json`; notes in its `_notes_graveyard`).
- `graveyard.dock`: `seconds` 20, `undock_seconds` 8, `range_speed` 2, `reactor_hull` 2.
- `graveyard.risks.gun_mounts` [2, 6].
- Per job: `kind` (one of the twelve above; required), `dock` (true = dock job), `steps` [min, max] (default [1, 1];
  ignored for a guns job and for a job that pays salvage, ore or survivors: those count mounts and items).
- `data/missions/space_jobs.json`: the three missions; vocabulary in `data/missions/notes.json`.

**Rules as built.**
- **Docking.** Any band but Wreckage (Broken is allowed; "at its larger half" is the view's business). Time = `dock.seconds`
  × the `alongside_time` lever; undocking = `dock.undock_seconds` × the same lever. One hulk per ship, one ship per hulk.
  The tractor is only checked when docking starts. Docking does not need the hulk scanned. Live guns fire once per player
  for a job **or** a dock, whichever comes first (the same once). A ship that is crippled or leaves any other way is
  torn loose at once. A hulk that is lost, towed away or turned to wreckage frees the ship at once.
- **A course order while docked or docking** (`SetCourseCommand`, `SiteCourseCommand`) is accepted, calls a running hulk
  scan and job off at once, starts the undock, and is flown when the undock is done (it is checked again then; a later
  course order replaces it).
- **Dock jobs** on an undocked hulk say "dock first", after what the ship lacks ("needs Medical 2 (you have 1)" comes
  first) and before "busy". While docking or undocking no job starts ("busy: docking"). **A wreckage hulk can't be
  docked, so its dock jobs are done from range** (`NeedsDock` false): a recorder or survivors in a cloud of pieces stay
  reachable.
- **Range jobs** of the hulk the ship is docked with take 1 / `range_speed` of their seconds (rounded up; set when the job
  starts). A job running from range on another hulk is not faster.
- **Guns.** Mounts and their spots are rolled from the hulk's hash. A called-off guns job (the order, leaving, crippled)
  keeps its finished steps on the hulk, for every player; started again it takes only the share that is left.
- **Reactor.** Docked with the hulk when `safe_reactor`'s time runs out: `timeout.hull` × `dock.reactor_hull` (30),
  whether a job ran or not; not docked but with a job running there: 15 as before.
- **Jobs of one reading are alternatives**: once one is done the others say "not possible any more: … was done". In the
  data this only pairs `break_lock` and `take_core`; a core taken unread no longer counts as a log piece in reach.

**Missions** (pool jobs; none places anything until it is accepted; each fails when its hulk is lost or its job can no
longer be done, and, as every pool job, when the ship is crippled).
- Vocabulary: action `place_hulk` { `bind`, `maker`, `band`, `readings`: a list of `reading:state`, `near`, `min`, `max` }
  (a graveyard site named "Derelict G-n" with one hulk; unlisted readings take their first, quiet state, the structure
  goes by the band; Detected for the player; `near` defaults to the ship in a space chain, else the colony); conditions
  `graveyard` { `site`, `state`: `docked` | `job`, `job` } beside the part 1 states (`scanned` = the hulk scanned),
  `capability` { `id`, `level` } (the offer gate), `port` {} (holding at a station, or a colony ship in orbit of its
  colony).
- `cold_sleep` "Cold Sleep": offered with medical 2, after 240 s. Scarred `hauler`, `life:cold_sleep`. Stages `identify`
  (site scan) → `scan` (hulk scan) → `dock` → `sleepers` (job `wake_sleepers`) → `deliver` (`port`). 50 latinum + 1
  medical stores.
- `silence_the_guns` "Silence the Guns": defense 2, after 480 s. Gutted `blade`, `weapons:live`, `data:core_locked`.
  Stages `identify` → `scan` → `guns` (job `disable_guns`) → `dock` → `core` (job `break_lock` **or** `take_core`).
  40 latinum + 40 research.
- `dead_reckoning` "Dead Reckoning": engineering 2 and tractor 2, after 720 s. Holed `trader`, `energy:reactor_failing`,
  `structure:sound`. Stages `identify` → `scan` → `reactor` (job `safe_reactor`) → `tow` (job `tow_hulk`) → `deliver`
  (a tow handed in at a station or the colony). 60 latinum + 40 research.

**Hash.** `HulkDockCommand` has its own tag. New state is hashed only when used: a flagship's dock and held course only
while it is docked or docking, a hulk's burnt mounts and fixed readings only on a hulk that has them. No step data is
stored: steps and spots are worked out from the hulk's seed when asked. A game that never docks, never calls a guns job
off and has no lone hulk hashes as before, with two exceptions that come from the data: `take_core` is a new job on
hulks with a locked core, and a system game with missions on has three more pool jobs in its book (as part 1 added one).
Planet-only games and the balance runner are untouched.

**Existing expectations changed** (all in `GraveyardTests`, none a recorded hash).
- The helper `Equip` docks through the test panel when a job says "dock first".
- `EveryJobCanBeDoneOnTheShipOnceItHasWhatTheJobNeeds`: a listed job's reason may now be "dock first" as well as "needs …".
- `AFailingReactorThatRunsOutLosesTheHulkAndHurtsAShipWorkingOnIt`: the hull lost is 30 (15 × `reactor_hull`), because
  `safe_reactor` is a dock job and the ship is docked; the second half docks before it starts the job.
- `SpaceJobTests.ThePoolIsOffered…` lists the three new pool jobs. `SpaceJobFuzzTests` sends `HulkDockCommand` and
  `take_core` (its command stream changed) and checks the new view members.

**Lead's decisions to confirm.**
- Dock jobs on wreckage are done from range (otherwise recorders and survivors there could never be reached).
- "Half the reward" for the core: the mission pays the same either way and ends as soon as the core is read or aboard;
  the half is the core itself (`data_core`: 30 latinum sold or 60 research handed in, against `break_lock`'s 60–100
  research and the log piece). The mission does not wait for the core to reach a station.
- Dead Reckoning's hulk is Holed but reads `structure:sound` so that she can be towed (only a sound hull offers
  `tow_hulk`); her card reads "Hull 62%. Burn marks, all parts in place."
- Her reactor clock starts when the scan reads it (the part 1 rule), not when the mission is accepted.
- Cold Sleep ends when the ship reaches port; sleepers who joined a short-handed crew are not counted out again.
- The three offers wait 240 / 480 / 720 s so they do not all arrive at the start of a game.
- `take_core` is on every hulk with a locked core, not only the mission's.

**Not done.**
- Colony ships were not played through the three missions (the hulk is placed 60–140 units from the colony; whether
  that is within one flight was not checked).
- A mission's lone hulk stays on the plot after the job (a field is never Spent, as in part 1).
- The Python pages (`tools/`) and the area notes (`docs/notes/`) were not touched.

## Part 2 view side, filled in

Built by the VIEW 2 agent (2026-12-01). Render-only; `dotnet build` green; **not seen in Godot** (list in
`docs/notes/godot-checks.md`, "Graveyard part 2 view"). No sim code changed.

**Files** (all `game/scripts/`).
- `OrbitView.GraveyardWork.cs` (new, partial `OrbitView`, no public members): the docking move (`UpdateDock`,
  `PlaceDockedShip`, the tube rig), gun mounts (`UpdateGunMounts`), the job effects (`DrawWork` / `DrawJob` through one
  `ImmediateMesh` "WorkFx": additive, unshaded, no depth write, **no depth test**), the item that rides the tractor.
  Constant `DockGap` 11 (hull flank to the docked ship's centre line).
- `OrbitView.Graveyard.cs`: the tumble is now an angle that is added to (so it can ease to a stop), the ship's place comes
  from `PlaceDockedShip`, the camera's focus and zoom widen while docked with the picked hulk, the scan beams start at the
  ship's real place; `HulkNode` holds the dock spot and the mounts.
- `GraveyardPanel.cs`: event `DockPressed`; `Show(view, picked, scanProblem, dockProblem, rules, area)` (one new argument).
- `PlanetDriver.Graveyard.cs`: `OrderHulkDock`, the K key, `HulkDockProblem` read with the scan problem, step and lock-on
  sounds. `SpaceOrders.HulkDock(sim, player, shipId, siteId, hulk, when)` (problem check first).
- `TestPanel.Space.cs`: "Dock with it at once" (`DebugSpaceField.HulkDock`, Id = site, Value = hulk).
- `SystemPlot.Sites.cs` and the readout's title: "1 HULK" for a lone derelict.

**Keys.** **K** = dock with the picked hulk / undock (D was asked for but turns the view in orbit, as A / W / S do).

**Readout.** A DOCK / BREAK OFF / UNDOCKING / UNDOCK button under the scan bar (greyed with `HulkDockProblem` as its
tooltip; a click then says why), "DOCKING n %" / "UNDOCKING n %" with a bar (marks at 25 % and 80 %), "DOCKED · LOCKED ON";
the hulk's pill reads "DOCKED 62%" and its title "· DOCKED". Jobs: a "DOCK JOB" tag (`NeedsDock`), "· n STEPS" on the
OPEN line, a tick on the bar where each step ends, "STEP n OF m" while it runs; a called-off guns job keeps a grey bar.

**Docking in the site view.** One number follows the sim (`DockProgress`, 1 − it while undocking, 1 while `Docked`; at
most 0.8 a second, so a dock at once still plays): 0–25 % the tumble eases to a stop (a faint tractor beam holds her),
15–80 % the flagship flies to the nearer flank and turns parallel, 80–100 % the tube extends from the ship; two lamps
blink amber and turn steady green at `Docked`. Alongside, the ship is placed in the hulk's own frame. A broken hulk is
docked beside the larger of Aft / Fore (by its mesh box).

**Gun mounts.** `Guns` turrets (a base, a head with two barrels, a red lamp) in the hulk's frame at `GunSpots`; live
ones aim at the flagship; a mount is dead (drooping, lamp off, a dark scorch) once its step is done or its shot has landed.

**What each job kind shows** (at the running step's spot; the shot and item timing come from `Progress`, `Steps`, `Seconds`).

| Kind | Seen |
|---|---|
| `guns` step 0 | a faint cone and three cyan rings running from the bow and opening over the hulk, three times |
| `guns` later steps | an orange bracket closing on the mount and a thin aiming line; 1.5 s before the step ends a short bright shot and a flash; then sparks, and the mount is dark |
| `cells`, `cargo`, `plates`, `sleepers`, `survivors` | a soft blue tractor beam and one item per step riding to the ship (amber cell, brown box, grey plate, pale pod) |
| `reactor` | a pulsing glow cooling from orange to dark over the steps, three blinking work lights, the step's vent lines |
| `leak` | a flickering green sealing beam and a shrinking violet glow |
| `data` | a thin link with dashes running from the core to the ship, a ring at the core |
| `life`, `source` | a small scanning fan (green / pink) sweeping a framed area |
| `tow` | a tractor line from the stern that widens and a ring closing on the spot |

**Sounds** (existing set). A step finished: `ui/place` pitched down (guns, items, tow) or `ui/click` pitched up (the
rest); locked on: `ui/place`; the job's end keeps part 1's chime. No new feed lines: the ship log already writes
docking, docked, undocking, clear, and every job line.

**Not built / to know.**
- Spots are fractions of the hull's box, so a mount or an effect can sit inside the model or just off it; the effects
  are drawn through the hull so they always show.
- The approach is a straight line (no path round the hull). The tube is a plain cylinder with a collar.
- Picking a hulk by clicking it in the 3D view is still not built.
