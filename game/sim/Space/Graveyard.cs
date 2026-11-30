using System.Collections.Generic;
using System.Linq;
using FinalFrontier.Sim.Core;
using FinalFrontier.Sim.Data;
using FinalFrontier.Sim.Math;

namespace FinalFrontier.Sim.Space;

// The Graveyard (docs/graveyard-contract.md; data maps/graveyard.json): a derelict field is one space site with 3 to 6
// hulks. Each hulk is rolled from the site's hash (maker, design, damage band, ten readings); a hulk scan from the flagship
// holding at the field reads them in three passes (progress kept per player); once a hulk is scanned its readings offer
// jobs, which the ship can do or not by its capabilities. Hulks, their jobs done and their timers are shared by every
// player; scan progress, log pieces and the story are each player's own. Rolls are the site's hash; only the hull damage
// of live guns is on sim.Rng. Hashed with the star system, and only in a system that has a graveyard.

/// <summary>A hulk's damage band (the cuts of our own hull): Scarred 75-100, Holed 50-75, Gutted 25-50, Broken 5-25, Wreckage below 5.</summary>
public enum HulkBand { Scarred = 1, Holed, Gutted, Broken, Wreckage }

/// <summary>The ten readings of a hulk scan, in the order they become known.</summary>
public enum ScanReading { Structure, Radiation, Signals, Energy, Weapons, Air, Cargo, Life, Data, Unknown }

/// <summary>The three scan passes: Surface (structure, radiation, signals), Deep (energy, weapons, air, cargo), Focus (life, data, unknown).</summary>
public enum ScanPass { Surface, Deep, Focus }

/// <summary>One reading on the readout. Until Known: State and Text "", Level 0, no pin. Level 0..100 for the bar. The pin
/// is a spot on the hull in fractions of its half size (x across, y up, z along; each -0.9..0.9), only when HasPin.</summary>
public sealed record ReadingView(ScanReading Kind, ScanPass Pass, bool Known, string State, string Text, int Level, float PinX, float PinY, float PinZ, bool HasPin);

/// <summary>A job a scanned hulk offers. Open = it can be started now (or is running); Problem = why not (null when Open or
/// Done); Seconds = how long it takes now (a radiation leak included); Progress 0..1; TimerSeconds = seconds left on its
/// timer (0 = it ran out, -1 = no timer, or done).</summary>
public sealed record HulkJobView(string Id, string Title, string Text, bool Open, string? Problem, int Seconds, float Progress, bool Active, bool Done, string Reward, int TimerSeconds);

/// <summary>One hulk as the player knows it. Maker, Design, Size are always given (the hull can be seen); Band and
/// HullPercent are real but only to be shown when BandKnown (the structure reading is in); Origin is "" until the surface
/// sweep is done. ScanPercent 0..100. Jobs are empty until the scan is complete, and for a lost or towed hulk. LogPiece =
/// the data reading is known and the hulk carries a log piece (it stays true once the piece is taken).</summary>
public sealed record HulkView(int Index, string Name, string Maker, int Design, HulkBand Band, int HullPercent, bool BandKnown, string Origin, int Size,
    float ScanPercent, bool Scanning, ScanPass? ActivePass, bool Lost, IReadOnlyList<ReadingView> Readings, IReadOnlyList<HulkJobView> Jobs, bool LogPiece)
{
    /// <summary>The hulk left the field in tow (it is a derelict site of its own now).</summary>
    public bool Towed { get; init; }
}

/// <summary>A derelict field as the player knows it. Capabilities: sensors, engineering, science, defense, tractor, medical
/// (levels 0..3) and hold (free containers).</summary>
public sealed record GraveyardView(string SiteId, string Title, IReadOnlyList<HulkView> Hulks, int LogPieces, int LogPiecesNeeded, bool StoryKnown, string StoryText,
    IReadOnlyDictionary<string, int> Capabilities);

public sealed partial class StarSystemState
{
    private const ulong GraveyardSalt = 0x5_17E5_0006UL;

    /// <summary>The site number of the graveyard rolled with a system: its own, so the other sites keep their ids, seeds and
    /// places whether the system has one or not.</summary>
    private const int GraveyardNumber = 9000;

    /// <summary>Scan progress is counted in units: a whole scan, one reading (a tenth), and where the focus beam starts.</summary>
    private const int ScanFull = 1_000_000, ReadingUnits = ScanFull / 10, FocusUnits = 7 * ReadingUnits;

    private sealed class Hulk
    {
        public ulong Seed;
        public string Maker = "", Origin = "";
        public int Design, Size, Hull;
        public HulkBand Band;
        /// <summary>Its data reading is always one that carries a log piece (the first story.pieces hulks rolled).</summary>
        public bool ForcePiece;
        public bool Lost, Towed, Sealed, Disarmed;
        /// <summary>Players its live guns have fired at (bit = player slot).</summary>
        public int FiredAt;
        public readonly List<string> Done = new();
        public readonly List<(string Job, long End)> Timers = new();
    }

    /// <summary>One player's own part of a field: scan units per hulk, the hulks whose log piece they hold, the story.</summary>
    private sealed class YardPlayer
    {
        public int[] Scan = System.Array.Empty<int>();
        public readonly List<int> Pieces = new();
        public bool Story;
    }

    private sealed class Yard
    {
        public string Site = "";
        public readonly List<Hulk> Hulks = new();
        public readonly List<YardPlayer?> Players = new();
    }

    /// <summary>A hulk scan or job running from a flagship (Job "" for a scan; End unused for a scan).</summary>
    private sealed class HulkRun
    {
        public string Site = "", Job = "";
        public int Hulk;
        public long Start, End;

        public void AddToHash(ref StateHasher h)
        {
            h.Add(Site);
            h.Add(Hulk);
            h.Add(Job);
            h.Add(Start);
            h.Add(End);
        }
    }

    private readonly List<Yard> _yards = new();

    private Yard? YardOf(string? siteId)
    {
        if (siteId == null) return null;
        foreach (var y in _yards)
            if (y.Site == siteId) return y;
        return null;
    }

    /// <summary>The field's hulks as the player may see them: only once the site is Identified.</summary>
    private Yard? YardKnown(int player, string? siteId) =>
        siteId != null && Site(siteId) is { Kind: SiteKind.Graveyard } && SiteKnowledgeOf(player, siteId) >= SiteKnowledge.Identified ? YardOf(siteId) : null;

    private static int ScanOf(Yard yard, int player, int hulk) =>
        player >= 0 && player < yard.Players.Count && yard.Players[player] is { } yp && hulk < yp.Scan.Length ? yp.Scan[hulk] : 0;

    /// <summary>The player's own record of a field (made here: call it only from commands and ticks, never from a view).</summary>
    private static YardPlayer YardPlayerFor(Yard yard, int player)
    {
        while (yard.Players.Count <= player) yard.Players.Add(null);
        return yard.Players[player] ??= new YardPlayer { Scan = new int[yard.Hulks.Count] };
    }

    private string HulkName(SpaceSite site, int hulk) => $"{SiteKindOf(site)?.Letter ?? "G"}-{hulk + 1}";

    private static ScanPass PassOf(int reading) => reading < 3 ? ScanPass.Surface : reading < 7 ? ScanPass.Deep : ScanPass.Focus;

    // ---------------------------------------------------------------- generation

    /// <summary>With the system, after every other site (own salt, own site number): generation.chance percent have a field.</summary>
    private void InitGraveyard(SpaceSiteRules r)
    {
        if (Data?.Graveyard is not { } g || r.Kind(SiteKind.Graveyard) is not { } def || (int)(Hash(GraveyardSalt, 1) % 100) >= g.Chance) return;
        if (PlaceBy(r, GraveyardSalt, 1000, r.OrbitMin, r.OrbitMax, r.Spacing) is not { } at) return;
        var variant = def.Variants.Count > 0 ? SystemGenerator.Pick(def.Variants, Hash(GraveyardSalt, 2)) : "";
        AddSite(SiteKind.Graveyard, variant, $"{def.Name} {def.Letter}", at, SystemGenerator.Int(Hash(GraveyardSalt, 3), def.SizeMin, def.SizeMax), 0, GraveyardNumber);
    }

    /// <summary>The hulks of a new graveyard site (AddSite calls it), rolled from the site's seed: bands in turn from a
    /// rolled start (a spread), least damaged first.</summary>
    private void AddYard(SpaceSite site)
    {
        if (Data?.Graveyard is not { } g || g.Makers.Count == 0) return;
        ulong Roll(long k) => SystemGenerator.H(site.Seed, GraveyardSalt, k);
        var yard = new Yard { Site = site.Id };
        var n = SystemGenerator.Int(Roll(1), g.HulksMin, g.HulksMax);
        var first = (int)(Roll(2) % 5);
        var weights = g.Makers.Select(m => new Weighted(m.Id, m.Weight)).ToList();
        for (var k = 0; k < n; k++)
        {
            var maker = g.Maker(SystemGenerator.Pick(weights, Roll(100 + k))) ?? g.Makers[0];
            var band = (HulkBand)(1 + (first + k) % 5);
            var range = g.Band(band);
            var place = System.Math.Max(0, GraveyardRules.MakerIds.ToList().IndexOf(maker.Id));
            yard.Hulks.Add(new Hulk
            {
                Seed = Roll(200 + k), Maker = maker.Id, Band = band, ForcePiece = k < g.Pieces,
                Design = place * 10 + 1 + (int)(Roll(300 + k) % 10),
                Size = SystemGenerator.Int(Roll(400 + k), maker.SizeMin, maker.SizeMax),
                Hull = SystemGenerator.Int(Roll(500 + k), range?.HullMin ?? 0, range?.HullMax ?? 0),
                Origin = maker.Origins.Count > 0 ? maker.Origins[(int)(Roll(600 + k) % (ulong)maker.Origins.Count)] : "",
            });
        }
        yard.Hulks.Sort((a, b) => a.Hull != b.Hull ? b.Hull.CompareTo(a.Hull) : a.Seed.CompareTo(b.Seed));
        _yards.Add(yard);
    }

    // ---------------------------------------------------------------- what a hulk reads (pure: its seed, band and maker)

    private readonly record struct Reading(ReadingStateDef? State, int N, int Level, Fix64 X, Fix64 Y, Fix64 Z)
    {
        public string Id => State?.Id ?? "";
    }

    private static Reading ReadingOf(GraveyardRules g, Hulk h, ScanReading kind)
    {
        var states = g.States(kind);
        if (states.Count == 0) return default;
        ulong Roll(long k) => SystemGenerator.H(h.Seed, GraveyardSalt, 1000 + (int)kind * 16 + k);
        var band = (int)h.Band - 1;
        var force = kind == ScanReading.Data && h.ForcePiece;
        long Weight(ReadingStateDef s) => force && !s.Piece ? 0 : (long)(band >= 0 && band < s.Bands.Count ? s.Bands[band] : 0) * s.MakerWeight(h.Maker);
        long total = 0;
        foreach (var s in states) total += Weight(s);
        var pick = force ? states.FirstOrDefault(s => s.Piece) ?? states[0] : states[0];
        if (total > 0)
        {
            var at = (long)(Roll(0) % (ulong)total);
            foreach (var s in states)
            {
                var w = Weight(s);
                if (at < w)
                {
                    pick = s;
                    break;
                }
                at -= w;
            }
        }
        Fix64 Spot(long k) => (SystemGenerator.Unit(Roll(k)) * Fix64.FromInt(2) - Fix64.One) * Fix64.Ratio(9, 10);
        return new Reading(pick, pick.NMax > 0 ? SystemGenerator.Int(Roll(1), pick.NMin, pick.NMax) : 0,
            kind == ScanReading.Structure ? h.Hull : SystemGenerator.Int(Roll(2), pick.LevelMin, pick.LevelMax), Spot(3), Spot(4), Spot(5));
    }

    private static string ReadingText(Hulk h, Reading r) =>
        (r.State?.Text ?? "").Replace("{hull}", h.Hull.ToString(System.Globalization.CultureInfo.InvariantCulture))
            .Replace("{n}", r.N.ToString(System.Globalization.CultureInfo.InvariantCulture));

    private static ScanReading? ReadingKind(string id)
    {
        foreach (var r in System.Enum.GetValues<ScanReading>())
            if (GraveyardRules.ReadingId(r) == id) return r;
        return null;
    }

    /// <summary>Whether the hulk's readings offer the job.</summary>
    private static bool Offers(GraveyardRules g, Hulk h, HulkJobDef job) =>
        ReadingKind(job.Reading) is { } kind && job.States.Contains(ReadingOf(g, h, kind).Id);

    /// <summary>What the job pays on this hulk (by its hash): latinum, research, and how many of its salvage, ore
    /// containers or survivors (the reading's n, at least 1).</summary>
    private static (int Latinum, int Research, int Count) JobRolls(GraveyardRules g, Hulk h, HulkJobDef job)
    {
        var index = 0;
        for (var i = 0; i < g.Jobs.Count; i++)
            if (g.Jobs[i].Id == job.Id) index = i;
        ulong Roll(long k) => SystemGenerator.H(h.Seed, GraveyardSalt, 5000 + index * 4 + k);
        var n = ReadingKind(job.Reading) is { } kind ? ReadingOf(g, h, kind).N : 0;
        return (SystemGenerator.Int(Roll(0), job.LatinumMin, job.LatinumMax), SystemGenerator.Int(Roll(1), job.ResearchMin, job.ResearchMax), System.Math.Max(1, n));
    }

    /// <summary>Containers the job's reward takes in the hold.</summary>
    private int JobHold(HulkJobDef job, int count)
    {
        var need = 0;
        if (job.Salvage.Length > 0) need += Containers(SalvageItemId(job.Salvage), count);
        if (job.Ore.Length > 0) need += count;
        if (job.Survivors) need += Containers(SurvivorsPrefix, count);
        return need;
    }

    private string JobReward(GraveyardRules g, Hulk h, HulkJobDef job)
    {
        var (latinum, research, count) = JobRolls(g, h, job);
        var parts = new List<string>();
        if (job.Survivors) parts.Add($"{count} survivor{(count == 1 ? "" : "s")}");
        if (job.Salvage.Length > 0) parts.Add($"{count} × {SiteRules?.SalvageItem(job.Salvage)?.Name ?? job.Salvage}");
        if (job.Ore.Length > 0) parts.Add($"{count * (SiteRules?.OrePerContainer ?? 30)} {SiteRules?.Ore(job.Ore)?.Name ?? job.Ore}");
        if (latinum > 0) parts.Add($"{latinum} latinum");
        if (research > 0) parts.Add($"+{research} research");
        if (job.Piece && ReadingOf(g, h, ScanReading.Data).State is { Piece: true }) parts.Add("a log piece");
        if (parts.Count == 0 && job.Gain.Length > 0) parts.Add(job.Gain);
        return string.Join(" · ", parts);
    }

    /// <summary>Seconds the job takes on this hulk now: three times (risks.leak_slow) while its radiation leak isn't sealed.</summary>
    private static int JobSeconds(GraveyardRules g, Hulk h, HulkJobDef job) =>
        job.Effect != "seal" && !h.Sealed && ReadingOf(g, h, ScanReading.Radiation).State is { Leak: true } ? job.Seconds * System.Math.Max(1, g.LeakSlow) : job.Seconds;

    private static long? TimerOf(Hulk h, string job)
    {
        foreach (var (id, end) in h.Timers)
            if (id == job) return end;
        return null;
    }

    // ---------------------------------------------------------------- capabilities

    private static string CapabilityName(string id) => id == "hold" ? "Hold room" : char.ToUpperInvariant(id[0]) + id[1..];

    /// <summary>What the player's ship can do, worked out from what exists: sensors / engineering / science / defense = how
    /// many of the data's cuts the division's share of the crew passes (0..3); tractor = 0 while it is down, else the
    /// engineering level (at least 1); medical = 1 with enough science + 1 per medical store (at most 3); hold = free
    /// containers. 0 for anything else.</summary>
    public int Capability(int player, string id)
    {
        if (Status(player) is not { } st || Data?.Graveyard is not { } g) return 0;
        switch (id)
        {
            case "hold": return System.Math.Max(0, st.HoldSize - HoldUsed(player, st));
            case "tractor": return IsDown(st, ShipSystem.Tractor) ? 0 : System.Math.Max(1, Capability(player, "engineering"));
            case "medical": return System.Math.Min(3, (Capability(player, "science") >= g.MedicalScience ? 1 : 0) + Count(st, MedicalItem));
        }
        foreach (var (capability, division) in g.Divisions)
        {
            if (capability != id) continue;
            var share = st.StartTotal > 0 ? OnDuty(st, division) * 100 / st.StartTotal : 0;
            return g.Cuts.Count(cut => share >= cut);
        }
        return 0;
    }

    // ---------------------------------------------------------------- the view

    /// <summary>The field as the player knows it; null when the site is not a graveyard they have identified.</summary>
    public GraveyardView? GraveyardOf(int player, string siteId)
    {
        if (YardKnown(player, siteId) is not { } yard || Data?.Graveyard is not { } g || Site(siteId) is not { } site) return null;
        var hulks = new List<HulkView>();
        for (var i = 0; i < yard.Hulks.Count; i++) hulks.Add(ViewOf(g, player, site, yard, i));
        var yp = player < yard.Players.Count ? yard.Players[player] : null;
        var caps = new Dictionary<string, int>(System.StringComparer.Ordinal);
        foreach (var c in GraveyardRules.Capabilities) caps[c] = Capability(player, c);
        var story = yp?.Story == true;
        return new GraveyardView(siteId, site.Name, hulks, yp?.Pieces.Count ?? 0, g.Pieces, story, story ? g.LineOf(site.Variant) : "", caps);
    }

    private HulkView ViewOf(GraveyardRules g, int player, SpaceSite site, Yard yard, int i)
    {
        var h = yard.Hulks[i];
        var scan = ScanOf(yard, player, i);
        var known = System.Math.Min(10, scan / ReadingUnits);
        var scanning = Status(player)?.HulkScan is { } run && run.Site == site.Id && run.Hulk == i;
        var readings = new List<ReadingView>();
        foreach (var kind in System.Enum.GetValues<ScanReading>())
        {
            var k = (int)kind;
            if (k >= known || ReadingOf(g, h, kind) is not { State: { } state } r)
            {
                readings.Add(new ReadingView(kind, PassOf(k), false, "", "", 0, 0f, 0f, 0f, false));
                continue;
            }
            readings.Add(new ReadingView(kind, PassOf(k), true, state.Id, ReadingText(h, r), r.Level,
                state.Pin ? r.X.ToFloat() : 0f, state.Pin ? r.Y.ToFloat() : 0f, state.Pin ? r.Z.ToFloat() : 0f, state.Pin));
        }
        var jobs = new List<HulkJobView>();
        if (scan >= ScanFull && !h.Lost && !h.Towed)
            foreach (var job in g.Jobs)
            {
                if (!Offers(g, h, job)) continue;
                var done = h.Done.Contains(job.Id);
                var active = Status(player)?.HulkJob is { } jr && jr.Site == site.Id && jr.Hulk == i && jr.Job == job.Id;
                var problem = done ? null : HulkJobProblem(player, site.Id, i, job.Id);
                jobs.Add(new HulkJobView(job.Id, job.Title, job.Text, !done && problem == null, problem, JobSeconds(g, h, job),
                    done ? 1f : active ? Share(Status(player)!.HulkJob!.Start, Status(player)!.HulkJob!.End).ToFloat() : 0f, active, done, JobReward(g, h, job),
                    !done && TimerOf(h, job.Id) is { } end ? SecondsUntil(end) : -1));
            }
        return new HulkView(i, HulkName(site, i), h.Maker, h.Design, h.Band, h.Hull, known >= 1, known >= 3 ? h.Origin : "", h.Size,
            (Fix64.FromInt(System.Math.Min(scan, ScanFull)) / Fix64.FromInt(ScanFull / 100)).ToFloat(), scanning,
            scanning ? PassOf(System.Math.Min(9, known)) : null, h.Lost, readings, jobs,
            known > (int)ScanReading.Data && ReadingOf(g, h, ScanReading.Data).State is { Piece: true }) { Towed = h.Towed };
    }

    /// <summary>Seconds a whole scan of the hulk takes this player now (size, the sweep_time lever, sensors down), or -1.</summary>
    public int HulkScanSeconds(int player, string siteId, int hulk)
    {
        if (YardKnown(player, siteId) is not { } yard || hulk < 0 || hulk >= yard.Hulks.Count || Status(player) is not { } st) return -1;
        return (int)((HulkScanTicks(player, yard.Hulks[hulk], IsDown(st, ShipSystem.Sensors)) + Simulation.TickRate - 1) / Simulation.TickRate);
    }

    private long HulkScanTicks(int player, Hulk h, bool sensorsDown)
    {
        var g = Data?.Graveyard;
        var ticks = Scaled((long)((g?.ScanSeconds ?? 25) + (g?.ScanSecondsPerSize ?? 0) * h.Size) * Simulation.TickRate, Fit(player, FitOutRules.SweepTime));
        if (sensorsDown && StatusRules?.System(ShipSystem.Sensors) is { } sensors) ticks = Scaled(ticks, sensors.Scan);
        return System.Math.Max(1L, ticks);
    }

    /// <summary>Where the player stands with a field (for missions and cards): hulks scanned (lost or towed ones count),
    /// hulks, log pieces held, pieces the story needs, pieces they can still get (held + still to be read), the story known. Null when the site is
    /// not a graveyard they have identified.</summary>
    public (int Scanned, int Hulks, int Pieces, int PiecesNeeded, int PiecesInReach, bool Story)? GraveyardProgress(int player, string siteId)
    {
        if (YardKnown(player, siteId) is not { } yard || Data?.Graveyard is not { } g) return null;
        var yp = player < yard.Players.Count ? yard.Players[player] : null;
        int scanned = 0, reach = yp?.Pieces.Count ?? 0;
        for (var i = 0; i < yard.Hulks.Count; i++)
        {
            var h = yard.Hulks[i];
            if (h.Lost || h.Towed || ScanOf(yard, player, i) >= ScanFull) scanned++;
            if (h.Lost || h.Towed || yp?.Pieces.Contains(i) == true || ReadingOf(g, h, ScanReading.Data).State is not { Piece: true }) continue;
            if (g.Jobs.Any(j => j.Piece && Offers(g, h, j) && !h.Done.Contains(j.Id))) reach++;
        }
        return (scanned, yard.Hulks.Count, yp?.Pieces.Count ?? 0, g.Pieces, reach, yp?.Story == true);
    }

    private void GraveyardRows(int player, SpaceSite site, List<SiteRow> rows)
    {
        if (GraveyardProgress(player, site.Id) is not { } p) return;
        rows.Add(new SiteRow("HULKS", $"{p.Hulks}"));
        rows.Add(new SiteRow("SCANNED", $"{p.Scanned} of {p.Hulks}", p.Scanned >= p.Hulks ? "good" : ""));
        rows.Add(new SiteRow("LOG PIECES", p.Story ? "we know what happened here" : $"{p.Pieces} of {p.PiecesNeeded}", p.Story ? "good" : ""));
    }

    // ---------------------------------------------------------------- problems

    /// <summary>Why the player's flagship can't scan the hulk now, or null. Null too for the hulk being scanned: a second
    /// order stops the scan.</summary>
    public string? HulkScanProblem(int player, string siteId, int hulk)
    {
        if (YardKnown(player, siteId) is not { } yard || Site(siteId) is not { } site) return "no such derelict field (scan the site first)";
        if (hulk < 0 || hulk >= yard.Hulks.Count) return "no such hulk";
        if (Status(player) is not { } st || FlagshipOf(player) is not { } ship) return "no ship";
        if (st.HulkScan is { } run && run.Site == siteId && run.Hulk == hulk) return null;
        var h = yard.Hulks[hulk];
        var name = HulkName(site, hulk);
        if (h.Lost) return $"{name} is lost";
        if (h.Towed) return $"{name} was towed away";
        var scan = ScanOf(yard, player, hulk);
        if (scan >= ScanFull) return $"{name} is scanned";
        if (ship.AtSite != siteId) return $"the ship must be at {site.Name}";
        if (StarfleetHoldProblem(player) is { } held) return held;
        if (st.Crippled) return "the ship is crippled";
        if (scan >= FocusUnits && IsDown(st, ShipSystem.Sensors)) return "the sensors are down: the focus beam needs them";
        return null;
    }

    /// <summary>Why the player's flagship can't start the job on the hulk now, or null. Null too for the job that is
    /// running: a second order calls it off. What the ship lacks comes first ("needs Defense 2 (you have 1)").</summary>
    public string? HulkJobProblem(int player, string siteId, int hulk, string jobId)
    {
        if (YardKnown(player, siteId) is not { } yard || Site(siteId) is not { } site || Data?.Graveyard is not { } g) return "no such derelict field (scan the site first)";
        if (hulk < 0 || hulk >= yard.Hulks.Count) return "no such hulk";
        if (Status(player) is not { } st || FlagshipOf(player) is not { } ship) return "no ship";
        if (st.HulkJob is { } run && run.Site == siteId && run.Hulk == hulk && run.Job == jobId) return null;
        var h = yard.Hulks[hulk];
        var name = HulkName(site, hulk);
        if (h.Lost) return $"{name} is lost";
        if (h.Towed) return $"{name} was towed away";
        if (ScanOf(yard, player, hulk) < ScanFull) return "finish the scan first";
        if (g.Job(jobId) is not { } job || !Offers(g, h, job)) return "no such job on this hulk";
        if (h.Done.Contains(job.Id)) return "done already";
        if (TimerOf(h, job.Id) is { } end && Now >= end) return "too late: the time ran out";
        foreach (var need in job.Needs)
            if (Capability(player, need.Id) is var have && have < need.Weight) return $"needs {CapabilityName(need.Id)} {need.Weight} (you have {have})";
        if (JobHold(job, JobRolls(g, h, job).Count) is var room && Capability(player, "hold") is var free && free < room) return $"needs {CapabilityName("hold")} {room} (you have {free})";
        if (ship.AtSite != siteId) return $"the ship must be at {site.Name}";
        if (StarfleetHoldProblem(player) is { } held) return held;
        if (st.Crippled) return "the ship is crippled";
        if (st.HulkJob != null) return "busy: another job is running";
        if (SiteKindOf(site) is { Hazardous: true } && !HazardousOk(st)) return "the hull is critical: no hazardous jobs until it is repaired";
        if (job.Effect == "tow")
        {
            if (st.Tow.Length > 0) return $"towing {SiteNameFor(player, st.Tow)} already: drop or release it first";
            if (st.Escort.Length > 0) return $"escorting {SiteNameFor(player, st.Escort)}: stop the escort first";
        }
        return null;
    }

    // ---------------------------------------------------------------- commands

    private string? FlagshipProblem(int player, int shipId)
    {
        var ship = FindShip(shipId);
        if (ship == null) return "no such ship";
        return ship.Owner != player || player < 0 || FlagshipOf(player) != ship ? "not your flagship" : null;
    }

    private void ApplyHulkScan(Simulation sim, HulkScanCommand c)
    {
        if ((FlagshipProblem(c.Player, c.ShipId) ?? HulkScanProblem(c.Player, c.SiteId, c.Hulk)) is { } problem)
        {
            sim.Refuse(c, problem);
            return;
        }
        var st = Status(c.Player)!;
        var yard = YardOf(c.SiteId)!;
        Version++;
        if (st.HulkScan is { } run && run.Site == c.SiteId && run.Hulk == c.Hulk)
        {
            st.HulkScan = null; // the progress stays
            return;
        }
        YardPlayerFor(yard, c.Player);
        st.HulkScan = new HulkRun { Site = c.SiteId, Hulk = c.Hulk, Start = sim.Tick };
    }

    private void ApplyHulkJob(Simulation sim, HulkJobCommand c)
    {
        if ((FlagshipProblem(c.Player, c.ShipId) ?? HulkJobProblem(c.Player, c.SiteId, c.Hulk, c.JobId)) is { } problem)
        {
            sim.Refuse(c, problem);
            return;
        }
        var st = Status(c.Player)!;
        var g = Data!.Graveyard!;
        var site = Site(c.SiteId)!;
        var h = YardOf(c.SiteId)!.Hulks[c.Hulk];
        var job = g.Job(c.JobId)!;
        var name = HulkName(site, c.Hulk);
        Version++;
        if (st.HulkJob is { } run && run.Site == c.SiteId && run.Hulk == c.Hulk && run.Job == c.JobId)
        {
            st.HulkJob = null; // the progress is lost
            ShipLog(c.Player, $"{name}: \"{job.Title}\" called off", "warn");
            return;
        }
        var bit = 1 << (c.Player & 31);
        if (job.Effect != "disarm" && !h.Disarmed && (h.FiredAt & bit) == 0 && ReadingOf(g, h, ScanReading.Weapons).State is { Guns: true })
        {
            h.FiredAt |= bit; // live guns fire once at a ship that starts work on her
            Damage(sim, c.Player, Fix64.FromInt(sim.Rng.NextInt(g.GunsHullMin, g.GunsHullMax + 1)), $"{name}'s automatic guns opened fire");
            if (st.Crippled) return;
        }
        st.HulkJob = new HulkRun { Site = c.SiteId, Hulk = c.Hulk, Job = job.Id, Start = sim.Tick, End = sim.Tick + (long)JobSeconds(g, h, job) * Simulation.TickRate };
    }

    /// <summary>The ship left the site (or can't work): a scan stops and keeps its progress, a job loses its own.</summary>
    private void StopHulkRuns(int player, ShipState st, string? siteId, string why)
    {
        if (st.HulkScan != null && (siteId == null || st.HulkScan.Site == siteId))
        {
            st.HulkScan = null;
            Version++;
        }
        if (st.HulkJob is { } job && (siteId == null || job.Site == siteId))
        {
            st.HulkJob = null;
            Version++;
            ShipLog(player, $"\"{Data?.Graveyard?.Job(job.Job)?.Title ?? job.Job}\" called off: {why}", "warn");
        }
    }

    // ---------------------------------------------------------------- ticks

    /// <summary>Once a tick: job timers running out (a failing reactor loses the hulk and hurts a ship working on it).</summary>
    private void StepYards(Simulation sim)
    {
        if (_yards.Count == 0 || Data?.Graveyard is not { } g) return;
        foreach (var yard in _yards)
        {
            if (Site(yard.Site) is not { } site) continue;
            for (var i = 0; i < yard.Hulks.Count; i++)
            {
                var h = yard.Hulks[i];
                for (var t = 0; t < h.Timers.Count && !h.Lost && !h.Towed; t++)
                {
                    var (id, end) = h.Timers[t];
                    if (sim.Tick != end || h.Done.Contains(id) || g.Job(id) is not { } job || !Offers(g, h, job)) continue;
                    var name = HulkName(site, i);
                    Version++;
                    for (var p = 0; p < _status.Count; p++)
                    {
                        if (_status[p] is not { } st) continue;
                        var working = st.HulkJob is { } run && run.Site == yard.Site && run.Hulk == i && (job.LoseHulk || run.Job == id);
                        if (working) st.HulkJob = null;
                        if (job.LoseHulk && st.HulkScan is { } scan && scan.Site == yard.Site && scan.Hulk == i) st.HulkScan = null;
                        if (SiteKnowledgeOf(p, yard.Site) >= SiteKnowledge.Identified)
                            ShipLog(p, $"{name}: time ran out for \"{job.Title}\"{(job.LoseHulk ? ": the hulk is lost with everything aboard" : "")}", job.LoseHulk ? "bad" : "warn");
                        if (working && job.TimeoutHull > 0) Damage(sim, p, Fix64.FromInt(job.TimeoutHull), $"{name} blew up next to us");
                    }
                    if (job.LoseHulk) h.Lost = true;
                }
            }
        }
    }

    /// <summary>A reading became known to someone: the timers of the jobs it offers start (once, for everyone).</summary>
    private static void Reveal(Simulation sim, GraveyardRules g, Hulk h, ScanReading kind)
    {
        foreach (var job in g.Jobs)
            if (job.Timer > 0 && ReadingKind(job.Reading) == kind && TimerOf(h, job.Id) == null && Offers(g, h, job))
                h.Timers.Add((job.Id, sim.Tick + (long)job.Timer * Simulation.TickRate));
    }

    /// <summary>One tick of a flagship's hulk scan and hulk job.</summary>
    private void StepHulkRuns(Simulation sim, int player, ShipState st)
    {
        if (st.HulkScan == null && st.HulkJob == null) return;
        var g = Data?.Graveyard;
        var ship = FlagshipOf(player);
        if (st.HulkScan is { } scan)
        {
            var yard = YardOf(scan.Site);
            if (g == null || yard == null || Site(scan.Site) is not { } site || ship?.AtSite != scan.Site || scan.Hulk >= yard.Hulks.Count || yard.Hulks[scan.Hulk] is { Lost: true } or { Towed: true })
            {
                st.HulkScan = null;
                Version++;
            }
            else
            {
                var h = yard.Hulks[scan.Hulk];
                var yp = YardPlayerFor(yard, player);
                var down = IsDown(st, ShipSystem.Sensors);
                var before = yp.Scan[scan.Hulk];
                var cap = down ? FocusUnits : ScanFull; // sensors down: the scan waits where the focus beam starts
                if (before < cap)
                {
                    var need = HulkScanTicks(player, h, down);
                    var now = (int)System.Math.Min(cap, before + (ScanFull + need - 1) / need);
                    yp.Scan[scan.Hulk] = now;
                    for (var k = before / ReadingUnits; k < now / ReadingUnits; k++)
                    {
                        Reveal(sim, g, h, (ScanReading)k);
                        Version++;
                    }
                    if (now >= ScanFull)
                    {
                        st.HulkScan = null;
                        ShipLog(player, $"Scan of {HulkName(site, scan.Hulk)} complete", "good");
                    }
                }
            }
        }
        if (st.HulkJob is not { } run) return;
        var field = YardOf(run.Site);
        if (g == null || field == null || Site(run.Site) is not { } at || ship?.AtSite != run.Site || run.Hulk >= field.Hulks.Count || g.Job(run.Job) is not { } job
            || field.Hulks[run.Hulk] is { Lost: true } or { Towed: true } || field.Hulks[run.Hulk].Done.Contains(run.Job))
        {
            st.HulkJob = null;
            Version++;
            return;
        }
        if (sim.Tick >= run.End) FinishHulkJob(sim, player, st, g, at, field, run.Hulk, job);
    }

    private void FinishHulkJob(Simulation sim, int player, ShipState st, GraveyardRules g, SpaceSite site, Yard yard, int index, HulkJobDef job)
    {
        var h = yard.Hulks[index];
        var name = HulkName(site, index);
        var (latinum, research, count) = JobRolls(g, h, job);
        st.HulkJob = null;
        Version++;
        if (JobHold(job, count) > Capability(player, "hold"))
        {
            ShipLog(player, $"{name}: \"{job.Title}\" stopped: the hold is full", "warn");
            return;
        }
        h.Done.Add(job.Id);
        var reward = JobReward(g, h, job);
        GiveLatinum(sim, player, latinum);
        GiveSpaceResearch(sim, player, Fix64.FromInt(research));
        if (job.Salvage.Length > 0) Add(st, SalvageItemId(job.Salvage), count);
        if (job.Ore.Length > 0) Add(st, OrePrefix + job.Ore, count * (SiteRules?.OrePerContainer ?? 30));
        if (job.Survivors && DivisionIds() is { Count: > 0 } divisions)
            for (var k = 0; k < count; k++)
                TakeSurvivor(sim, player, divisions[(int)(SystemGenerator.H(h.Seed, GraveyardSalt, 7000 + k) % (ulong)divisions.Count)], name);
        ShipLog(player, $"{name}: \"{job.Title}\" done{(reward.Length > 0 ? $": {reward}" : "")}", "good");
        switch (job.Effect)
        {
            case "seal": h.Sealed = true; break;
            case "disarm": h.Disarmed = true; break;
            case "tow": TowHulkAway(sim, player, site, h, name); break;
        }
        if (!job.Piece || ReadingOf(g, h, ScanReading.Data).State is not { Piece: true }) return;
        var yp = YardPlayerFor(yard, player);
        if (yp.Pieces.Contains(index)) return;
        yp.Pieces.Add(index);
        if (yp.Story || yp.Pieces.Count < g.Pieces) return;
        // Enough pieces: the player knows what happened here. Research, and a follow-up site on their plot.
        yp.Story = true;
        var text = GiveSpaceResearch(sim, player, Fix64.FromInt(g.StoryResearch));
        ShipLog(player, $"{site.Name}: we know what happened here{(text.Length > 0 ? $" · {text}" : "")}", "good");
        if (SpaceSiteRules.KindOf(g.FollowUpKind) is { } kind && SpawnSite(kind, null, site.Position, g.FollowUpMin, g.FollowUpMax) is { } next)
        {
            SetKnowledge(player, next.Id, SiteKnowledge.Detected);
            ShipLog(player, "The logs give a course: a new contact is on the plot", "");
        }
    }

    /// <summary>A sound hulk leaves the field in tow: it becomes a derelict site of its own (worked out, a cold reactor), in
    /// tow behind the ship at once, and the towing rules take over (Towing.cs).</summary>
    private void TowHulkAway(Simulation sim, int player, SpaceSite field, Hulk h, string name)
    {
        if (SiteRules?.Kind(SiteKind.KnownDerelict) is not { } def) return;
        var variant = def.Variants.Count > 0 ? SystemGenerator.Pick(def.Variants, SystemGenerator.H(h.Seed, GraveyardSalt, 9000)) : "";
        var wreck = AddSite(SiteKind.KnownDerelict, variant, $"Hulk {name}", field.Position, h.Size, sim.Tick);
        wreck.NoReactor = true;
        var r = RecordFor(player, wreck.Id);
        r.Knowledge = SiteKnowledge.Spent; // nothing left to work: it can only be towed in
        r.SpentTick = sim.Tick;
        h.Towed = true;
        BeginTow(sim, player, wreck);
    }

    // ---------------------------------------------------------------- debug (test panel SPACE tab)

    private string? DebugHulkProblem(int player, DebugSpaceCommand c)
    {
        if (Site(c.Id) is not { Kind: SiteKind.Graveyard } || YardOf(c.Id) is not { } yard) return $"no derelict field '{c.Id}'";
        var hulk = c.Field == DebugSpaceField.HulkBand ? c.Value / 10 : c.Value;
        if (c.Value < 0 || hulk >= yard.Hulks.Count) return $"hulk 0..{yard.Hulks.Count - 1}";
        var h = yard.Hulks[hulk];
        if (h.Lost || h.Towed) return "that hulk is gone";
        if (c.Field == DebugSpaceField.HulkBand) return System.Enum.IsDefined((HulkBand)(c.Value % 10)) ? null : "value = hulk × 10 + band 1..5";
        return ScanOf(yard, player, hulk) >= ScanFull ? "scanned already" : null;
    }

    private void ApplyDebugHulk(Simulation sim, int player, DebugSpaceCommand c)
    {
        var yard = YardOf(c.Id)!;
        var g = Data?.Graveyard;
        if (c.Field == DebugSpaceField.HulkBand)
        {
            var h = yard.Hulks[c.Value / 10];
            h.Band = (HulkBand)(c.Value % 10);
            h.Hull = g?.Band(h.Band)?.HullMax ?? h.Hull;
            return;
        }
        SetKnowledge(player, c.Id!, SiteKnowledge.Identified);
        YardPlayerFor(yard, player).Scan[c.Value] = ScanFull;
        if (g != null)
            foreach (var kind in System.Enum.GetValues<ScanReading>()) Reveal(sim, g, yard.Hulks[c.Value], kind);
        if (Status(player) is { HulkScan: { } run } st && run.Site == c.Id && run.Hulk == c.Value) st.HulkScan = null;
    }

    // ---------------------------------------------------------------- hash

    private void AddGraveyardsToHash(ref StateHasher h)
    {
        if (_yards.Count == 0) return; // a system without a graveyard keeps its hash
        h.Add("graveyards");
        h.Add(_yards.Count);
        foreach (var yard in _yards)
        {
            h.Add(yard.Site);
            h.Add(yard.Hulks.Count);
            foreach (var x in yard.Hulks)
            {
                h.Add(x.Seed);
                h.Add(x.Maker);
                h.Add(x.Origin);
                h.Add(x.Design);
                h.Add(x.Size);
                h.Add(x.Hull);
                h.Add((int)x.Band);
                h.Add(x.ForcePiece);
                h.Add(x.Lost);
                h.Add(x.Towed);
                h.Add(x.Sealed);
                h.Add(x.Disarmed);
                h.Add(x.FiredAt);
                h.Add(x.Done.Count);
                foreach (var d in x.Done) h.Add(d);
                h.Add(x.Timers.Count);
                foreach (var (job, end) in x.Timers)
                {
                    h.Add(job);
                    h.Add(end);
                }
            }
            h.Add(yard.Players.Count);
            foreach (var yp in yard.Players)
            {
                h.Add(yp != null);
                if (yp == null) continue;
                h.Add(yp.Scan.Length);
                foreach (var s in yp.Scan) h.Add(s);
                h.Add(yp.Pieces.Count);
                foreach (var p in yp.Pieces) h.Add(p);
                h.Add(yp.Story);
            }
        }
    }
}
