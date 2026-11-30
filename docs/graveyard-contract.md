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

(the SIM agent writes this)
