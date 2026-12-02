using System;
using System.Collections.Generic;
using System.Linq;
using System.Text.Json;
using FinalFrontier.Sim.Math;
using FinalFrontier.Sim.Space;

namespace FinalFrontier.Sim.Data;

// The Graveyard (docs/graveyard-contract.md): the maps document's "graveyard" (maps/graveyard.json), read and checked here.
// Used by Space/Graveyard.cs.

/// <summary>A damage band of a hulk: hull percent HullMin..HullMax.</summary>
public sealed record HulkBandDef(HulkBand Band, string Id, int HullMin, int HullMax);

/// <summary>A maker (model family) of hulks: Weight, size SizeMin..SizeMax (1..5), origin lines.</summary>
public sealed record HulkMakerDef(string Id, int Weight, int SizeMin, int SizeMax, IReadOnlyList<string> Origins);

/// <summary>One state a reading can be in: Bands = weight per damage band (scarred..wreckage), Makers = weight multipliers
/// by maker (1 when not listed); Text for the card ({hull}, {n}); n NMin..NMax; the bar's Level; Pin = a spot on the hull;
/// Leak, Guns, Piece = what it means (a radiation leak, live guns, a log piece).</summary>
public sealed record ReadingStateDef(string Id, string Text, IReadOnlyList<int> Bands, IReadOnlyList<Weighted> Makers, int NMin, int NMax,
    int LevelMin, int LevelMax, bool Pin, bool Leak, bool Guns, bool Piece)
{
    public int MakerWeight(string maker)
    {
        foreach (var m in Makers)
            if (m.Id == maker) return m.Weight;
        return 1;
    }
}

/// <summary>A job a hulk offers when its Reading is in one of States: Needs = capability levels; Seconds of work; Timer
/// seconds from the first scan that reads it (0 = none; LoseHulk / TimeoutHull when it runs out); Effect "" | seal | disarm |
/// safe | tow; Piece = gives the hulk's log piece; the reward (latinum, research, Salvage id, Ore id, Survivors); Gain = the
/// reward line when nothing is paid.</summary>
public sealed record HulkJobDef(string Id, string Title, string Text, string Reading, IReadOnlyList<string> States, IReadOnlyList<Weighted> Needs,
    int Seconds, int Timer, bool LoseHulk, int TimeoutHull, string Effect, bool Piece, string Gain, int LatinumMin, int LatinumMax,
    int ResearchMin, int ResearchMax, string Salvage, string Ore, bool Survivors)
{
    /// <summary>Part 2: what the ship is seen doing (GraveyardRules.JobKinds).</summary>
    public string Kind { get; init; } = "";
    /// <summary>Part 2: the ship must be docked with the hulk (never for a wreckage hulk: it can't be docked).</summary>
    public bool Dock { get; init; }
    /// <summary>Part 2: steps StepsMin..StepsMax by the hulk's hash (a job that pays items has one per item; guns: 1 + mounts).</summary>
    public int StepsMin { get; init; } = 1;
    public int StepsMax { get; init; } = 1;
}

/// <summary>maps/graveyard.json "graveyard".</summary>
public sealed class GraveyardRules
{
    public int Chance { get; init; }
    public int HulksMin { get; init; } = 3;
    public int HulksMax { get; init; } = 6;
    public int ScanSeconds { get; init; } = 25;
    public int ScanSecondsPerSize { get; init; } = 4;
    public IReadOnlyList<HulkBandDef> Bands { get; init; } = Array.Empty<HulkBandDef>();
    public IReadOnlyList<HulkMakerDef> Makers { get; init; } = Array.Empty<HulkMakerDef>();
    public IReadOnlyList<int> Cuts { get; init; } = Array.Empty<int>();
    public int MedicalScience { get; init; } = 1;
    /// <summary>Capability id (sensors, engineering, science, defense) → fit-out division id.</summary>
    public IReadOnlyList<(string Capability, string Division)> Divisions { get; init; } = Array.Empty<(string, string)>();
    public int GunsHullMin { get; init; }
    public int GunsHullMax { get; init; }
    public int LeakSlow { get; init; } = 3;
    /// <summary>Part 2: gun mounts of a hulk with live guns (by its hash).</summary>
    public int GunMountsMin { get; init; } = 2;
    public int GunMountsMax { get; init; } = 2;
    /// <summary>Part 2 (dock): seconds to dock (x the alongside_time lever) and to undock; docked, the range jobs of that
    /// hulk take 1 / RangeSpeed of their time; a reactor failing on the hulk you are docked with: timeout hull x DockReactorHull.</summary>
    public int DockSeconds { get; init; } = 20;
    public int UndockSeconds { get; init; } = 8;
    public int RangeSpeed { get; init; } = 1;
    public int DockReactorHull { get; init; } = 1;
    /// <summary>The ten readings' states, indexed by (int)ScanReading (empty when the data has none for it).</summary>
    public IReadOnlyList<IReadOnlyList<ReadingStateDef>> Readings { get; init; } = Array.Empty<IReadOnlyList<ReadingStateDef>>();
    public IReadOnlyList<HulkJobDef> Jobs { get; init; } = Array.Empty<HulkJobDef>();
    public int Pieces { get; init; } = 3;
    public int StoryResearch { get; init; }
    public string FollowUpKind { get; init; } = "";
    public Fix64 FollowUpMin { get; init; }
    public Fix64 FollowUpMax { get; init; }
    public IReadOnlyList<(string Variant, string Text)> Lines { get; init; } = Array.Empty<(string, string)>();

    public HulkBandDef? Band(HulkBand band) => Bands.FirstOrDefault(b => b.Band == band);
    public HulkMakerDef? Maker(string id) => Makers.FirstOrDefault(m => m.Id == id);
    public HulkJobDef? Job(string? id) => id == null ? null : Jobs.FirstOrDefault(j => j.Id == id);
    public IReadOnlyList<ReadingStateDef> States(ScanReading r) => (int)r < Readings.Count ? Readings[(int)r] : Array.Empty<ReadingStateDef>();

    public string LineOf(string variant)
    {
        foreach (var (v, t) in Lines)
            if (v == variant) return t;
        return "";
    }

    /// <summary>The capabilities a job may need, and their names on the card.</summary>
    public static readonly IReadOnlyList<string> Capabilities = new[] { "sensors", "engineering", "science", "defense", "tractor", "medical", "hold" };

    /// <summary>The makers (blender/build_fleet.py MAKERS, in its order: design = 10 × place + 1..10).</summary>
    public static readonly IReadOnlyList<string> MakerIds = new[] { "hauler", "blade", "manta", "trader", "needle", "bubble", "radial", "lattice", "ark", "shard" };

    public static readonly IReadOnlyList<string> Effects = new[] { "", "seal", "disarm", "safe", "tow" };

    /// <summary>Part 2: what a job looks like (HulkJobView.Kind).</summary>
    public static readonly IReadOnlyList<string> JobKinds = new[] { "guns", "reactor", "leak", "cells", "cargo", "plates", "sleepers", "survivors", "data", "life", "source", "tow" };

    /// <summary>Part 2: the most steps a job can have.</summary>
    public const int MaxSteps = 8;

    public static string ReadingId(ScanReading r) => r.ToString().ToLowerInvariant();
}

public sealed partial class GameData
{
    /// <summary>maps/graveyard.json, or null when the data set has none (then no system has a graveyard).</summary>
    public GraveyardRules? Graveyard { get; private init; }

    private static GraveyardRules? ReadGraveyard(JsonElement maps)
    {
        if (maps.ValueKind != JsonValueKind.Object || !maps.TryGetProperty("graveyard", out var g) || g.ValueKind != JsonValueKind.Object) return null;
        IEnumerable<JsonElement> List(JsonElement e, string p) =>
            e.ValueKind == JsonValueKind.Object && e.TryGetProperty(p, out var v) && v.ValueKind == JsonValueKind.Array ? v.EnumerateArray() : Enumerable.Empty<JsonElement>();
        List<int> Ints(JsonElement e, string p) => List(e, p).Select(x => x.ValueKind == JsonValueKind.Number && x.TryGetInt32(out var i) ? i : -1).ToList();
        var gen = JObj(g, "generation");
        var scan = JObj(g, "scan");
        var caps = JObj(g, "capabilities");
        var risks = JObj(g, "risks");
        var story = JObj(g, "story");
        var dock = JObj(g, "dock");
        var follow = JObj(story, "follow_up");
        var distance = JFixPair(follow, "distance", Fix64.Zero, Fix64.Zero);
        var readingsEl = JObj(g, "readings");
        var readings = new List<IReadOnlyList<ReadingStateDef>>();
        foreach (var r in Enum.GetValues<ScanReading>())
            readings.Add(List(readingsEl, GraveyardRules.ReadingId(r)).Select(s => new ReadingStateDef(JStr(s, "id"), JStr(s, "text"), Ints(s, "bands"), JWeights(s, "makers"),
                JPair(s, "n", 0, 0).Min, JPair(s, "n", 0, 0).Max, JPair(s, "level", 0, 0).Min, JPair(s, "level", 0, 0).Max,
                JBool(s, "pin"), JBool(s, "leak"), JBool(s, "guns"), JBool(s, "piece"))).ToList());
        var divisions = JObj(caps, "divisions");
        var lines = JObj(story, "lines");
        return new GraveyardRules
        {
            Chance = JInt(gen, "chance", 0),
            HulksMin = JPair(gen, "hulks", 3, 6).Min,
            HulksMax = JPair(gen, "hulks", 3, 6).Max,
            ScanSeconds = JInt(scan, "seconds", 25),
            ScanSecondsPerSize = JInt(scan, "seconds_per_size", 4),
            Bands = List(g, "bands").Select(b => new HulkBandDef(
                Enum.GetValues<HulkBand>().Where(x => x.ToString().ToLowerInvariant() == JStr(b, "id")).Select(x => (HulkBand?)x).FirstOrDefault() ?? 0,
                JStr(b, "id"), JPair(b, "hull", 0, 0).Min, JPair(b, "hull", 0, 0).Max)).ToList(),
            Makers = List(g, "makers").Select(m => new HulkMakerDef(JStr(m, "id"), JInt(m, "weight", 0), JPair(m, "size", 1, 1).Min, JPair(m, "size", 1, 1).Max, JStrings(m, "origins"))).ToList(),
            Cuts = Ints(caps, "cuts"),
            MedicalScience = JInt(caps, "medical_science", 1),
            Divisions = divisions.ValueKind == JsonValueKind.Object
                ? divisions.EnumerateObject().Select(d => (d.Name, d.Value.ValueKind == JsonValueKind.String ? d.Value.GetString()! : "")).ToList() : new List<(string, string)>(),
            GunsHullMin = JPair(risks, "guns_hull", 0, 0).Min,
            GunsHullMax = JPair(risks, "guns_hull", 0, 0).Max,
            LeakSlow = JInt(risks, "leak_slow", 1),
            GunMountsMin = JPair(risks, "gun_mounts", 2, 2).Min,
            GunMountsMax = JPair(risks, "gun_mounts", 2, 2).Max,
            DockSeconds = JInt(dock, "seconds", 20),
            UndockSeconds = JInt(dock, "undock_seconds", 8),
            RangeSpeed = JInt(dock, "range_speed", 1),
            DockReactorHull = JInt(dock, "reactor_hull", 1),
            Readings = readings,
            Jobs = List(g, "jobs").Select(j =>
            {
                var reward = JObj(j, "reward");
                var timeout = JObj(j, "timeout");
                return new HulkJobDef(JStr(j, "id"), JStr(j, "title"), JStr(j, "text"), JStr(j, "reading"), JStrings(j, "states"), JWeights(j, "needs"), JInt(j, "seconds", 0),
                    JInt(j, "timer", 0), JBool(timeout, "lose_hulk"), JInt(timeout, "hull", 0), JStr(j, "effect"), JBool(j, "piece"), JStr(j, "gain"),
                    JPair(reward, "latinum", 0, 0).Min, JPair(reward, "latinum", 0, 0).Max, JPair(reward, "research", 0, 0).Min, JPair(reward, "research", 0, 0).Max,
                    JStr(reward, "salvage"), JStr(reward, "ore"), JBool(reward, "survivors"))
                {
                    Kind = JStr(j, "kind"), Dock = JBool(j, "dock"), StepsMin = JPair(j, "steps", 1, 1).Min, StepsMax = JPair(j, "steps", 1, 1).Max,
                };
            }).ToList(),
            Pieces = JInt(story, "pieces", 3),
            StoryResearch = JInt(story, "research", 0),
            FollowUpKind = JStr(follow, "kind"),
            FollowUpMin = distance.Min,
            FollowUpMax = distance.Max,
            Lines = lines.ValueKind == JsonValueKind.Object
                ? lines.EnumerateObject().Select(l => (l.Name, l.Value.ValueKind == JsonValueKind.String ? l.Value.GetString()! : "")).ToList() : new List<(string, string)>(),
        };
    }

    private void ValidateGraveyard(List<string> problems)
    {
        const string w = "Graveyard";
        var kind = SpaceSites?.Kind(SiteKind.Graveyard);
        if (Graveyard is not { } g)
        {
            if (kind != null) problems.Add($"{w}: space_sites has a graveyard kind but the maps document has no graveyard rules.");
            return;
        }
        static bool Range(int min, int max, int lo, int hi) => min >= lo && max >= min && max <= hi;
        if (SpaceSites is not { } sites || kind == null)
        {
            problems.Add($"{w}: needs a graveyard kind in space_sites kinds.");
            return;
        }
        if (kind.Alongside != null || kind.AnyAway || kind.Tow != null || kind.Mining != null || kind.Sweep != null || kind.Logs != null || kind.Reactor != null || kind.RestorePower != null)
            problems.Add($"{w}: the graveyard kind is worked hulk by hulk: no alongside, away team, tow, mining, sweep, logs, reactor or restore_power.");
        if (sites.Weights.Any(x => x.Id == "graveyard")) problems.Add($"{w}: graveyards are rolled by graveyard.generation, not by the space_sites weights.");
        if (sites.Events?.Weights.Any(x => x.Id == "graveyard") == true) problems.Add($"{w}: a graveyard is not an event.");
        if (g.Chance < 0 || g.Chance > 100) problems.Add($"{w}: generation chance must be 0..100.");
        if (!Range(g.HulksMin, g.HulksMax, 1, 12)) problems.Add($"{w}: generation hulks needs 1 <= min <= max <= 12.");
        if (g.ScanSeconds < 1 || g.ScanSeconds > 3600 || g.ScanSecondsPerSize < 0 || g.ScanSecondsPerSize > 600) problems.Add($"{w}: scan seconds 1..3600 and seconds_per_size 0..600.");
        foreach (var b in Enum.GetValues<HulkBand>())
            if (g.Bands.Count(x => x.Band == b) != 1) problems.Add($"{w}: bands need each of scarred, holed, gutted, broken, wreckage once.");
        var top = 101;
        foreach (var b in g.Bands.OrderBy(x => (int)x.Band))
        {
            if (!Enum.IsDefined(b.Band)) problems.Add($"{w}: band '{b.Id}' is unknown.");
            if (!Range(b.HullMin, b.HullMax, 0, 100) || b.HullMax >= top) problems.Add($"{w}: band {b.Id}: hull needs 0 <= min <= max <= 100, below the band before it.");
            top = b.HullMin;
        }
        var makers = new HashSet<string>(StringComparer.Ordinal);
        foreach (var m in g.Makers)
        {
            if (!GraveyardRules.MakerIds.Contains(m.Id) || !makers.Add(m.Id)) problems.Add($"{w}: maker '{m.Id}' must be one of {string.Join(", ", GraveyardRules.MakerIds)}, once.");
            if (m.Weight < 0 || !Range(m.SizeMin, m.SizeMax, 1, 5)) problems.Add($"{w}: maker {m.Id}: weight >= 0 and size 1 <= min <= max <= 5.");
            if (m.Origins.Count == 0 || m.Origins.Any(string.IsNullOrWhiteSpace)) problems.Add($"{w}: maker {m.Id} needs origin lines.");
        }
        if (g.Makers.Sum(m => System.Math.Max(0, m.Weight)) <= 0) problems.Add($"{w}: makers need weights with a positive sum.");
        if (g.Cuts.Count != 3 || g.Cuts.Any(c => c < 0 || c > 100) || g.Cuts.Zip(g.Cuts.Skip(1)).Any(p => p.Second <= p.First)) problems.Add($"{w}: capabilities cuts needs three rising shares 0..100.");
        if (g.MedicalScience < 0 || g.MedicalScience > 3) problems.Add($"{w}: capabilities medical_science must be 0..3.");
        foreach (var c in new[] { "sensors", "engineering", "science", "defense" })
            if (g.Divisions.Count(d => d.Capability == c) != 1) problems.Add($"{w}: capabilities divisions needs {c} once.");
        foreach (var (c, d) in g.Divisions)
            if (FitOut is { } fit && fit.DivisionIndex(d) < 0) problems.Add($"{w}: capabilities divisions {c}: '{d}' is not a fit-out division.");
        if (!Range(g.GunsHullMin, g.GunsHullMax, 0, 100) || g.LeakSlow < 1 || g.LeakSlow > 20) problems.Add($"{w}: risks guns_hull 0 <= min <= max <= 100 and leak_slow 1..20.");
        foreach (var r in Enum.GetValues<ScanReading>())
        {
            var rw = $"{w} reading {GraveyardRules.ReadingId(r)}";
            var states = g.States(r);
            if (states.Count == 0) problems.Add($"{rw}: needs states.");
            var ids = new HashSet<string>(StringComparer.Ordinal);
            foreach (var s in states)
            {
                if (!SnakeId.IsMatch(s.Id) || !ids.Add(s.Id) || s.Text.Length == 0) problems.Add($"{rw}: state '{s.Id}' needs a unique lower-case id and a text.");
                if (s.Bands.Count != 5 || s.Bands.Any(x => x < 0)) problems.Add($"{rw} state {s.Id}: bands needs five weights >= 0 (scarred, holed, gutted, broken, wreckage).");
                foreach (var m in s.Makers)
                    if (!GraveyardRules.MakerIds.Contains(m.Id) || m.Weight < 0) problems.Add($"{rw} state {s.Id}: makers '{m.Id}' must be a maker with a multiplier >= 0.");
                if (!Range(s.NMin, s.NMax, 0, 1000) || !Range(s.LevelMin, s.LevelMax, 0, 100)) problems.Add($"{rw} state {s.Id}: n 0 <= min <= max <= 1000 and level 0 <= min <= max <= 100.");
                if (s.Text.Contains("{n}", StringComparison.Ordinal) && s.NMax == 0) problems.Add($"{rw} state {s.Id}: the text uses {{n}} but n is missing.");
                if ((s.Leak && r != ScanReading.Radiation) || (s.Guns && r != ScanReading.Weapons) || (s.Piece && r != ScanReading.Data))
                    problems.Add($"{rw} state {s.Id}: leak belongs to radiation, guns to weapons, piece to data.");
            }
            // Every band and maker must be able to roll a state (a maker multiplier of 0 may not empty a band).
            for (var b = 0; b < 5; b++)
                foreach (var m in g.Makers)
                    if (states.Count > 0 && states.Sum(s => b < s.Bands.Count ? s.Bands[b] * s.MakerWeight(m.Id) : 0) <= 0)
                        problems.Add($"{rw}: no state can be rolled for band {b + 1} and maker {m.Id}.");
        }
        if (g.States(ScanReading.Data).All(s => !s.Piece)) problems.Add($"{w}: no data state carries a log piece.");
        if (!Range(g.GunMountsMin, g.GunMountsMax, 1, GraveyardRules.MaxSteps - 1)) problems.Add($"{w}: risks gun_mounts needs 1 <= min <= max <= {GraveyardRules.MaxSteps - 1}.");
        if (g.DockSeconds < 1 || g.DockSeconds > 600 || g.UndockSeconds < 1 || g.UndockSeconds > 600) problems.Add($"{w}: dock seconds and undock_seconds must be 1..600.");
        if (g.RangeSpeed < 1 || g.RangeSpeed > 10 || g.DockReactorHull < 1 || g.DockReactorHull > 10) problems.Add($"{w}: dock range_speed and reactor_hull must be 1..10.");
        var jobs = new HashSet<string>(StringComparer.Ordinal);
        foreach (var j in g.Jobs)
        {
            var jw = $"{w} job {j.Id}";
            if (!SnakeId.IsMatch(j.Id) || !jobs.Add(j.Id) || j.Title.Length == 0 || j.Text.Length == 0) problems.Add($"{jw}: needs a unique lower-case id, a title and a text.");
            var reading = Enum.GetValues<ScanReading>().Where(r => GraveyardRules.ReadingId(r) == j.Reading).Select(r => (ScanReading?)r).FirstOrDefault();
            if (reading == null) problems.Add($"{jw}: reading '{j.Reading}' is not a reading.");
            if (j.States.Count == 0) problems.Add($"{jw}: needs states.");
            foreach (var s in j.States)
                if (reading is { } rr && g.States(rr).All(x => x.Id != s)) problems.Add($"{jw}: '{s}' is not a state of {j.Reading}.");
            foreach (var n in j.Needs)
                if (!GraveyardRules.Capabilities.Contains(n.Id) || n.Id == "hold" || n.Weight < 1 || n.Weight > 3)
                    problems.Add($"{jw}: needs '{n.Id}' must be one of sensors, engineering, science, defense, tractor, medical, at level 1..3 (hold room comes from the reward).");
            if (j.Seconds < 1 || j.Seconds > 3600 || j.Timer < 0 || j.Timer > 36000 || j.TimeoutHull < 0 || j.TimeoutHull > 100) problems.Add($"{jw}: seconds 1..3600, timer 0..36000, timeout hull 0..100.");
            if (j.Timer == 0 && (j.LoseHulk || j.TimeoutHull > 0)) problems.Add($"{jw}: a timeout needs a timer.");
            if (j.Timer > 0 && j.Timer <= j.Seconds) problems.Add($"{jw}: the timer must be longer than the job's seconds.");
            if (!GraveyardRules.Effects.Contains(j.Effect)) problems.Add($"{jw}: effect '{j.Effect}' is not one of seal, disarm, safe, tow.");
            if (j.Effect == "tow" && sites.Kind(SiteKind.KnownDerelict)?.Tow == null) problems.Add($"{jw}: effect tow needs the known_derelict kind with tow rules (the hulk leaves as one).");
            if (!Range(j.LatinumMin, j.LatinumMax, 0, 100000) || !Range(j.ResearchMin, j.ResearchMax, 0, 100000)) problems.Add($"{jw}: reward needs 0 <= min <= max (latinum, research).");
            if (j.Salvage.Length > 0 && sites.SalvageItem(j.Salvage) == null) problems.Add($"{jw}: reward salvage '{j.Salvage}' is not in space_sites salvage.");
            if (j.Ore.Length > 0 && sites.Ore(j.Ore) == null) problems.Add($"{jw}: reward ore '{j.Ore}' is not in space_sites ore kinds.");
            if (j.Piece && j.Reading != "data") problems.Add($"{jw}: only a data job gives a log piece.");
            if (!GraveyardRules.JobKinds.Contains(j.Kind)) problems.Add($"{jw}: kind '{j.Kind}' is not one of {string.Join(", ", GraveyardRules.JobKinds)}.");
            if (!Range(j.StepsMin, j.StepsMax, 1, GraveyardRules.MaxSteps)) problems.Add($"{jw}: steps needs 1 <= min <= max <= {GraveyardRules.MaxSteps}.");
            if ((j.Kind == "guns") != (j.Effect == "disarm") || (j.Kind == "tow") != (j.Effect == "tow")) problems.Add($"{jw}: kind guns goes with effect disarm, kind tow with effect tow.");
            if (j.Dock && j.Effect is "disarm" or "tow") problems.Add($"{jw}: a disarm or tow job is done from range (no dock).");
            if (j.LatinumMax == 0 && j.ResearchMax == 0 && j.Salvage.Length == 0 && j.Ore.Length == 0 && !j.Survivors && j.Gain.Length == 0)
                problems.Add($"{jw}: needs a reward or a gain line.");
        }
        foreach (var s in g.States(ScanReading.Data))
            if (s.Piece && g.Jobs.All(j => !j.Piece || !j.States.Contains(s.Id))) problems.Add($"{w}: data state {s.Id} carries a log piece but no job gives it.");
        if (g.States(ScanReading.Radiation).Any(s => s.Leak) && g.Jobs.All(j => j.Effect != "seal")) problems.Add($"{w}: a radiation leak needs a job with effect seal.");
        if (g.States(ScanReading.Weapons).Any(s => s.Guns) && g.Jobs.All(j => j.Effect != "disarm")) problems.Add($"{w}: live guns need a job with effect disarm.");
        if (g.Pieces < 1 || g.Pieces > g.HulksMin) problems.Add($"{w}: story pieces must be 1..generation hulks min (every field must hold enough).");
        if (g.StoryResearch < 0 || g.StoryResearch > 100000) problems.Add($"{w}: story research must be 0..100000.");
        if (SpaceSiteRules.KindOf(g.FollowUpKind) is not { } fk || sites.Kind(fk) == null || fk is SiteKind.Station or SiteKind.Graveyard || EventKinds.Contains(fk) || ChainOnlyKinds.Contains(fk))
            problems.Add($"{w}: story follow_up kind '{g.FollowUpKind}' must be a site kind rolled with a system (derelict, known_derelict, debris, asteroid).");
        if (g.FollowUpMin < Fix64.Zero || g.FollowUpMax < g.FollowUpMin || g.FollowUpMax > Fix64.FromInt(2000)) problems.Add($"{w}: story follow_up distance needs 0 <= min <= max <= 2000.");
        foreach (var v in kind.Variants)
            if (g.LineOf(v.Id).Length == 0) problems.Add($"{w}: story lines has nothing for variant {v.Id}.");
    }
}
