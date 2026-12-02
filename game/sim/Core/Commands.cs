using System.Collections.Generic;
using FinalFrontier.Sim.Math;

namespace FinalFrontier.Sim.Core;

/// <summary>
/// A player order. Commands are the only thing sent over the network in lockstep:
/// every peer applies the same commands on the same tick and gets the same game.
/// </summary>
public abstract record Command(int Player);

/// <summary>Order ships to fly to a point. Ships the player doesn't own are ignored.</summary>
public sealed record MoveCommand(int Player, IReadOnlyList<int> ShipIds, FixVec2 Target) : Command(Player);

/// <summary>Send the colony pod down to a surface tile. Only valid from orbit, on a landing site.</summary>
public sealed record LandColonyCommand(int Player, int Tile) : Command(Player);

/// <summary>Drive surface units to a tile (each finds its own path). Units the player doesn't own are ignored.</summary>
public sealed record MoveUnitsCommand(int Player, IReadOnlyList<int> UnitIds, int Tile) : Command(Player);

/// <summary>Place a building on a surface tile, facing 0–5 (60° steps). The cost is paid when placed.</summary>
public sealed record PlaceBuildingCommand(int Player, string BuildingId, int Tile, int Facing) : Command(Player);

/// <summary>Cancel an unfinished building of your own; the full cost is refunded.</summary>
public sealed record CancelBuildingCommand(int Player, int StructureId) : Command(Player);

/// <summary>Start upgrading a finished colony core to its next level (pays that level's cost). Cancel with CancelBuildingCommand.</summary>
public sealed record UpgradeCommand(int Player, int StructureId) : Command(Player);

/// <summary>Send a mining crawler to a surveyed deposit; it unfurls and starts mining when it gets there (or at once if it's on it).</summary>
public sealed record MineCommand(int Player, int UnitId, int Tile) : Command(Player);

/// <summary>Fold up deployed mining crawlers so they can drive again.</summary>
public sealed record PackUpCommand(int Player, IReadOnlyList<int> UnitIds) : Command(Player);

/// <summary>Order a unit at a finished Vehicle Bay; the cost is paid now and it joins the bay's queue.</summary>
public sealed record BuildUnitCommand(int Player, int StructureId, string UnitId) : Command(Player);

/// <summary>Cancel the last order in a Vehicle Bay's queue (the one in progress if it's the only one); full refund.</summary>
public sealed record CancelUnitCommand(int Player, int StructureId) : Command(Player);

/// <summary>Drop another Colony Hub from orbit to found a new outpost (after the first landing).</summary>
public sealed record OutpostDropCommand(int Player, int Tile) : Command(Player);

/// <summary>Fly the ship's shuttle down to a tile with a new unit (paid now).</summary>
public sealed record ShuttleCommand(int Player, int Tile, string UnitId) : Command(Player);

/// <summary>Beam a team (a unit id) or "supplies" from the hold down to a tile.</summary>
public sealed record BeamCommand(int Player, int Tile, string Payload) : Command(Player);

/// <summary>Put a survey satellite into orbit over the band of rows centred on Row; it unfolds over Column (the spot
/// the player clicked, so it is seen arriving there) and its first sweep starts from that column.</summary>
public sealed record SatelliteCommand(int Player, int Row, int Column = 0) : Command(Player);

/// <summary>Move one of your survey satellites to the band centred on Row (refused while it is deploying or manoeuvring).</summary>
public sealed record RetaskSatelliteCommand(int Player, int SatelliteId, int Row) : Command(Player);

/// <summary>Pick the surface tech the Research Labs work on (progress on others is kept).</summary>
public sealed record ResearchCommand(int Player, string TechId) : Command(Player);

/// <summary>Ask the base's crew to maintain a building (again to cancel, if they haven't started on it).</summary>
public sealed record MaintainCommand(int Player, int StructureId) : Command(Player);

/// <summary>Send damaged units to the nearest colony core's repair pad; repair starts when they get there.</summary>
public sealed record RepairCommand(int Player, IReadOnlyList<int> UnitIds) : Command(Player);

/// <summary>The crews of these rovers change a flat tyre where they stand (parked for the tyres' change_seconds, uses a spare).</summary>
public sealed record ChangeTyreCommand(int Player, IReadOnlyList<int> UnitIds) : Command(Player);

/// <summary>Switch a building off (Pause = true) or back on (false): a paused building uses no input, makes nothing, pays no
/// upkeep, doesn't wear and neither uses nor supplies power. Any building that does work except a colony core.</summary>
public sealed record PauseCommand(int Player, int StructureId, bool Pause) : Command(Player);

/// <summary>Take down a finished building (not a colony core) for part of its cost back; frees the tile.</summary>
public sealed record SalvageCommand(int Player, int StructureId) : Command(Player);

/// <summary>Send a construction rover to found a new outpost on a tile: it drives there, unfolds (paying the founding
/// cost) and is used up as a new Colony Hub under construction (or starts at once if it is on the tile).</summary>
public sealed record FoundOutpostCommand(int Player, int UnitId, int Tile) : Command(Player);

// ---- parts economy (Surface/Fabrication.cs; docs/parts-contract.md)

/// <summary>Queue Count orders of a recipe (its id = the item it makes) at a finished Machine Shop, or at a finished colony
/// core's small workshop (the four spare kits only). Inputs are taken when an order starts, not when it is queued.</summary>
public sealed record FabricateCommand(int Player, int StructureId, string RecipeId, int Count) : Command(Player);

/// <summary>Cancel one order (FabOrder.Id) in a fabricator's queue; a started order gives its inputs back.</summary>
public sealed record CancelFabricateCommand(int Player, int StructureId, int OrderId) : Command(Player);

/// <summary>Keep-in-stock target for one part, kit or construction part (0 = none): the player's fabricators queue
/// more on their own whenever stock + queued falls below it (Machine Shops first, else a core's workshop for kits).</summary>
public sealed record StockTargetCommand(int Player, string ItemId, int Target) : Command(Player);

/// <summary>Repair a building without spare kits: the crew patch it up to jury_rig.max_condition, slower, and it wears
/// faster until it gets a proper repair. Again to cancel before the crew start.</summary>
public sealed record JuryRigCommand(int Player, int StructureId) : Command(Player);

/// <summary>Repair these vehicles on their repair pad without spare kits (integrity up to jury_rig.max_condition, slower;
/// breakdowns and wear more likely until a proper repair).</summary>
public sealed record JuryRigUnitsCommand(int Player, IReadOnlyList<int> UnitIds) : Command(Player);

// ---- the star system (Space/StarSystem.cs; refused in games without one)

/// <summary>Send one of your ships from the body it orbits to another body (impulse, 20-90 s by distance; it arrives in
/// orbit there and charts it). Refused while it is in flight.</summary>
public sealed record SetCourseCommand(int Player, int ShipId, string BodyId) : Command(Player);

/// <summary>Run a long-range scan from one of your ships in orbit: charts every body within range (then a cooldown).</summary>
public sealed record LongRangeScanCommand(int Player, int ShipId) : Command(Player);

/// <summary>Leave a satellite at the body your flagship orbits (paid from stock): live readings there for good.</summary>
public sealed record SystemSatelliteCommand(int Player, string BodyId) : Command(Player);

// ---- civilizations (Space/Civilizations.cs; docs/civilizations-contract.md)

/// <summary>Place a hidden observation post ("duck blind") on the body your flagship orbits, from orbit like a satellite
/// (paid from stock): studies the civilization there fastest and adds research, but each 10 minutes it may be found.</summary>
public sealed record ObservationPostCommand(int Player, string BodyId) : Command(Player);

// ---- civilizations phase 2 (Space/Contact.cs, Surface/Excavation.cs; docs/civilizations-phase2-contract.md)

/// <summary>Start a first-contact event with the civilization on the body your flagship orbits (L5+; below L5 it
/// breaks General Order 1 in a Prime Directive era). The event runs ~4 minutes with choices along the way.</summary>
public sealed record FirstContactCommand(int Player, string BodyId) : Command(Player);

/// <summary>Pick option Choice (0-based) at the current step of your first-contact event at the body.</summary>
public sealed record ContactChoiceCommand(int Player, string BodyId, int Choice) : Command(Player);

/// <summary>Take relations with a contacted civilization one step further (Trade partner → Candidate → Allied world).</summary>
public sealed record MembershipCommand(int Player, string BodyId) : Command(Player);

/// <summary>Order an allied native ship: BodyId null = escort your flagship, else fly to that body and scout (chart) it.</summary>
public sealed record AllyShipOrderCommand(int Player, int ShipId, string? BodyId) : Command(Player);

// ---- drones, comms relays, missions (docs/missions-contract.md; stubs until the sim agents fill them in)

/// <summary>Launch a charged drone docked at your Drone Pad toward a tile inside comms coverage: it flies straight
/// there (over anything), surveys on the way, loiters, flies home and recharges (Surface/Drones.cs).</summary>
public sealed record LaunchDroneCommand(int Player, int PadId, int Tile) : Command(Player);

/// <summary>Send these flying drones straight home to their pads.</summary>
public sealed record RecallDroneCommand(int Player, IReadOnlyList<int> UnitIds) : Command(Player);

/// <summary>Put a comms relay satellite into a stationary orbit over this tile (paid from the orbit hold): comms
/// coverage round it (Surface/Comms.cs).</summary>
public sealed record RelaySatelliteCommand(int Player, int Tile) : Command(Player);

/// <summary>Answer a mission: Option "accept" / "decline" for an offer, or a branch option id at a choice
/// (Missions/MissionBook.cs).</summary>
public sealed record MissionChoiceCommand(int Player, string MissionId, string Option) : Command(Player);

// ---- space jobs (Space/SpaceSites.cs, Space/ShipStatus.cs, Space/AwayTeam.cs; docs/space-jobs-contract.md; refused in
// games without a star system)

/// <summary>Send one of your ships to a space site (a wreck, debris field, asteroid, anomaly…) it knows of: it flies
/// there like to a body and holds position at the site. Refused while it is in flight or crippled.</summary>
public sealed record SiteCourseCommand(int Player, int ShipId, string SiteId) : Command(Player);

/// <summary>Scan a detected site from within scan range (takes the site's scan seconds; the ship must stay in range):
/// it becomes Identified (kind, size, hazards, what is there).</summary>
public sealed record SiteScanCommand(int Player, int ShipId, string SiteId) : Command(Player);

/// <summary>Work the site the ship holds at: Action is one of the site's work actions ("alongside", "sweep",
/// "restore_power", "mine", "record:outer|middle|inner", "sample", "tow", "push", "pickup", "dock", "stop").</summary>
public sealed record SiteWorkCommand(int Player, int ShipId, string SiteId, string Action) : Command(Player);

/// <summary>Send an away team to the site the ship holds alongside: Crew = how many from each division, in
/// fit_out.json division order (exploration, engineering, science, defense). Starts the timed away-team event.</summary>
public sealed record AwayTeamCommand(int Player, int ShipId, string SiteId, IReadOnlyList<int> Crew) : Command(Player);

/// <summary>Pick option Choice (0-based) at the current step of your away-team event at the site.</summary>
public sealed record AwayTeamChoiceCommand(int Player, string SiteId, int Choice) : Command(Player);

/// <summary>Ship repairs: Action "patch" (fit a hull patch kit from the hold), "fix:&lt;system&gt;" (a patch kit fixes a
/// knocked-out system at once), "dock" (full repair at a dockyard the ship is at).</summary>
public sealed record ShipRepairCommand(int Player, int ShipId, string Action) : Command(Player);

/// <summary>The ship's hold: Action "sell" (ore/salvage to a buyer the ship is at), "drop" (survivors, ore or salvage
/// at a body or station that takes them), "jettison" (throw it away), "hire" (crew at a station; Item = division id).</summary>
public sealed record ShipHoldCommand(int Player, int ShipId, string Action, string Item, int Count) : Command(Player);

// ---- the Graveyard (Space/Graveyard.cs; docs/graveyard-contract.md; refused in games without a star system)

/// <summary>Scan hulk Hulk (0-based) of the derelict field your flagship holds at: three passes, ten readings, progress
/// kept. The same order again on the hulk being scanned stops the scan; an order for another hulk moves the scan there.</summary>
public sealed record HulkScanCommand(int Player, int ShipId, string SiteId, int Hulk) : Command(Player);

/// <summary>Start job JobId on a scanned hulk of the derelict field your flagship holds at. The same order again on the
/// running job calls it off (its progress is lost).</summary>
public sealed record HulkJobCommand(int Player, int ShipId, string SiteId, int Hulk, string JobId) : Command(Player);

/// <summary>Graveyard part 2: dock your flagship with hulk Hulk of the derelict field it holds at (the tractor must work;
/// never a wreckage hulk). The same order again on that hulk undocks. A course order while docked undocks first.</summary>
public sealed record HulkDockCommand(int Player, int ShipId, string SiteId, int Hulk) : Command(Player);
