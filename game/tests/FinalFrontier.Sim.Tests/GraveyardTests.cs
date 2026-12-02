using FinalFrontier.Sim.Core;
using FinalFrontier.Sim.Data;
using FinalFrontier.Sim.Math;
using FinalFrontier.Sim.Missions;
using FinalFrontier.Sim.Space;
using Xunit.Abstractions;
using static FinalFrontier.Sim.Tests.SpaceJobs;

namespace FinalFrontier.Sim.Tests;

/// <summary>The Graveyard (docs/graveyard-contract.md; data/maps/graveyard.json): a derelict field rolled with about one
/// system in three, the three-pass hulk scan with kept progress, jobs from readings and from what the ship can do, the
/// risks, the story; commands only (the test panel is used to put a field next to the ship and to give a ship what a job
/// needs).</summary>
public class GraveyardTests
{
    private readonly ITestOutputHelper _out;

    public GraveyardTests(ITestOutputHelper output) => _out = output;

    internal static GraveyardRules Rules => Campaign.Graveyard!;

    private static readonly string[] Ships = { "tereshkova", "armstrong", "bastion", "meridian", "horizon", "cochrane" };

    /// <summary>The first seed (from 1) whose system has a graveyard.</summary>
    private static readonly Lazy<ulong> FieldSeed = new(() =>
    {
        for (ulong seed = 1; seed < 200; seed++)
            if (First(Game(null, seed), SiteKind.Graveyard) != null) return seed;
        throw new InvalidOperationException("no seed with a graveyard");
    });

    internal static GraveyardView View(Simulation sim, string site) => sim.System!.GraveyardOf(0, site)!;

    internal static HulkView Hulk(Simulation sim, string site, int hulk) => View(sim, site).Hulks[hulk];

    /// <summary>At the field, identified (flown to and scanned as a player would).</summary>
    private static (Simulation Sim, string Site) AtField(string? ship = "tereshkova")
    {
        var sim = Game(ship, FieldSeed.Value);
        var site = First(sim, SiteKind.Graveyard)!.Id;
        Identify(sim, site);
        return (sim, site);
    }

    /// <summary>Puts fields next to the ship (test panel) until a hulk fits, with every hulk of it scanned. Each new field
    /// has its own seed, so its hulks differ.</summary>
    internal static (string Site, int Hulk) Find(Simulation sim, Func<HulkView, bool> fits, string what)
    {
        var sys = sim.System!;
        for (var tries = 0; tries < 150; tries++)
        {
            Debug(sim, DebugSpaceField.SpawnSite, "graveyard", -1);
            var site = sys.Sites[^1];
            Assert.Equal(SiteKind.Graveyard, site.Kind);
            Debug(sim, DebugSpaceField.IdentifySite, site.Id, 0);
            var n = sys.GraveyardOf(0, site.Id)!.Hulks.Count;
            for (var h = 0; h < n; h++) Debug(sim, DebugSpaceField.HulkScan, site.Id, h);
            if (sys.GraveyardOf(0, site.Id)!.Hulks.FirstOrDefault(fits) is { } hit) return (site.Id, hit.Index);
        }
        throw new InvalidOperationException($"no hulk found: {what}");
    }

    internal static (string Site, int Hulk) FindJob(Simulation sim, string job, int minJobs = 1) =>
        Find(sim, h => h.Jobs.Any(j => j.Id == job && !j.Done && j.TimerSeconds != 0) && h.Jobs.Count >= minJobs, job);

    /// <summary>Gives the ship what a job needs (test panel): crew for a division's level, medical stores, a working
    /// tractor, room in the hold; part 2: docked at once with the hulk when the job needs that. False when the hold can't be
    /// cleared enough.</summary>
    internal static bool Equip(Simulation sim, string site, int hulk, string job)
    {
        var sys = sim.System!;
        for (var guard = 0; guard < 12; guard++)
        {
            var problem = sys.HulkJobProblem(0, site, hulk, job);
            if (problem == "dock first") // part 2: a dock job (the test panel docks at once: no guns)
            {
                Debug(sim, DebugSpaceField.HulkDock, site, hulk);
                continue;
            }
            if (problem == null || !problem.StartsWith("needs ", StringComparison.Ordinal)) return true;
            var status = sys.StatusOf(0)!;
            void Crew(string division) => Debug(sim, DebugSpaceField.Crew, division, System.Math.Min(1000, status.CrewStart));
            if (problem.StartsWith("needs Sensors")) Crew("exploration");
            else if (problem.StartsWith("needs Engineering")) Crew("engineering");
            else if (problem.StartsWith("needs Science")) Crew("science");
            else if (problem.StartsWith("needs Defense")) Crew("defense");
            else if (problem.StartsWith("needs Tractor"))
            {
                if (status.Down.Any(d => d.System == ShipSystem.Tractor)) Debug(sim, DebugSpaceField.SystemDown, "tractor", 0);
                else Crew("engineering");
            }
            else if (problem.StartsWith("needs Medical"))
            {
                if (sys.Capability(0, "science") < Rules.MedicalScience) Crew("science");
                else Debug(sim, DebugSpaceField.HoldItem, "medical", System.Math.Max(1, int.Parse(problem.Split(' ')[2]) - 1));
            }
            else if (problem.StartsWith("needs Hold room"))
            {
                // Make room as a player would: throw out what can go (medical stores last: a job may need them).
                var line = status.Hold.OrderBy(l => l.Item == "medical").FirstOrDefault(l => l.Containers > 0 && sys.HoldProblem(0, "jettison", l.Item, 1) == null);
                if (line == null) return false;
                Do(sim, new ShipHoldCommand(0, Ship(sim).Id, "jettison", line.Item, 1));
            }
            else Assert.Fail($"unknown need: {problem}");
        }
        return sim.System!.HulkJobProblem(0, site, hulk, job) == null;
    }

    internal static HulkJobView JobOf(Simulation sim, string site, int hulk, string job) => Hulk(sim, site, hulk).Jobs.First(j => j.Id == job);

    private static int Held(Simulation sim, string item) => sim.System!.StatusOf(0)!.Hold.Where(l => l.Item == item).Sum(l => l.Count);

    // ---------------------------------------------------------------- generation

    [Fact]
    public void AboutOneSystemInThreeHasAFieldAndTheOtherSitesStayAsTheyWere()
    {
        var none = TestData.Patched(("maps/graveyard.json", "\"chance\": 33", "\"chance\": 0"));
        Assert.Empty(none.Validate());
        var with = 0;
        const int seeds = 120;
        var makers = new HashSet<string>();
        for (ulong seed = 1; seed <= seeds; seed++)
        {
            var sim = Game(null, seed, data: TestData.Real); // base data, as the copy without fields
            var sys = sim.System!;
            var plain = MatchSetup.CreateSystemGame(none, seed).System!;
            var fields = sys.Sites.Where(s => s.Kind == SiteKind.Graveyard).ToList();
            Assert.Equal(plain.Sites.Select(s => (s.Id, s.Kind, s.Variant, s.Name, s.Position, s.Size, s.Seed)),
                sys.Sites.Where(s => s.Kind != SiteKind.Graveyard).Select(s => (s.Id, s.Kind, s.Variant, s.Name, s.Position, s.Size, s.Seed)));
            Assert.InRange(fields.Count, 0, 1);
            if (fields.Count == 0)
            {
                Assert.Equal(MatchSetup.CreateSystemGame(none, seed).StateHash(), sim.StateHash()); // no field: the same game
                continue;
            }
            with++;
            var field = fields[0];
            Assert.Equal(SiteKnowledge.Unknown, sys.SiteKnowledgeOf(0, field.Id));
            Assert.Null(sys.GraveyardOf(0, field.Id)); // not identified yet
            Assert.All(sys.Bodies, b => Assert.True(FixVec2.Distance(b.Position, field.Position) >= Campaign.SpaceSites!.ClearOfBody));
            Debug(sim, DebugSpaceField.IdentifySite, field.Id, 0);
            var view = sys.GraveyardOf(0, field.Id)!;
            Assert.InRange(view.Hulks.Count, Rules.HulksMin, Rules.HulksMax);
            Assert.True(view.Hulks.Select(h => h.Band).Distinct().Count() >= System.Math.Min(5, view.Hulks.Count), "a spread of bands");
            Assert.Equal(view.Hulks.OrderByDescending(h => h.HullPercent).Select(h => h.Index), view.Hulks.Select(h => h.Index)); // least damage first
            for (var i = 0; i < view.Hulks.Count; i++)
            {
                var h = view.Hulks[i];
                Assert.Equal($"G-{i + 1}", h.Name);
                Assert.Contains(h.Maker, GraveyardRules.MakerIds);
                Assert.Equal(GraveyardRules.MakerIds.ToList().IndexOf(h.Maker), (h.Design - 1) / 10); // build_fleet.py: maker = (design - 1) / 10
                Assert.InRange(h.Design, 1, 100);
                Assert.InRange(h.Size, 1, 5);
                var band = Rules.Band(h.Band)!;
                Assert.InRange(h.HullPercent, band.HullMin, band.HullMax);
                Assert.False(h.BandKnown);
                Assert.Equal("", h.Origin);
                Assert.Empty(h.Jobs);
                Assert.Equal(10, h.Readings.Count);
                Assert.All(h.Readings, r => Assert.False(r.Known));
                makers.Add(h.Maker);
                Debug(sim, DebugSpaceField.HulkScan, field.Id, i);
            }
            view = sys.GraveyardOf(0, field.Id)!;
            Assert.True(view.Hulks.Count(h => h.LogPiece) >= Rules.Pieces, "enough log pieces for the story");
            foreach (var h in view.Hulks)
            {
                Assert.All(h.Readings, r => Assert.True(r.Known && r.State.Length > 0 && r.Text.Length > 0 && !r.Text.Contains('{') && r.Level is >= 0 and <= 100));
                Assert.All(h.Readings.Where(r => r.HasPin), r => Assert.True(System.Math.Abs(r.PinX) <= 0.9f && System.Math.Abs(r.PinY) <= 0.9f && System.Math.Abs(r.PinZ) <= 0.9f));
                Assert.Equal(h.HullPercent, h.Readings[0].Level);
                Assert.Equal(h.Band == HulkBand.Scarred, h.Jobs.Any(j => j.Id == "tow_hulk")); // only a sound hull tows
            }
        }
        Assert.InRange(with, seeds * 20 / 100, seeds * 46 / 100);
        Assert.True(makers.Count >= 8, $"makers seen: {string.Join(", ", makers)}");
    }

    [Fact]
    public void BadGraveyardDataIsReported()
    {
        Assert.Contains(TestData.Patched(("maps/graveyard.json", "\"chance\": 33", "\"chance\": 133")).Validate(), p => p.Contains("chance"));
        Assert.Contains(TestData.Patched(("maps/graveyard.json", "\"defense\": 2", "\"shields\": 2")).Validate(), p => p.Contains("shields"));
        Assert.Contains(TestData.Patched(("maps/graveyard.json", "\"salvage\": \"power_cell\"", "\"salvage\": \"nope\"")).Validate(), p => p.Contains("nope"));
        Assert.Contains(TestData.Patched(("maps/graveyard.json", "\"pieces\": 3", "\"pieces\": 9")).Validate(), p => p.Contains("pieces"));
        Assert.Contains(TestData.Patched(("missions/space_jobs.json", "\"state\": \"scanned\"", "\"state\": \"dusted\"")).Validate(), p => p.Contains("scanned, pieces, story"));
    }

    [Fact]
    public void TheSameSystemGameTwiceGivesTheSameHashes()
    {
        List<ulong> Run()
        {
            var (sim, site) = AtField();
            var ship = Ship(sim);
            Do(sim, new HulkScanCommand(0, ship.Id, site, 0));
            var hashes = new List<ulong>();
            for (var s = 0; s < 80; s++)
            {
                Seconds(sim, 1);
                hashes.Add(sim.StateHash());
            }
            Assert.Equal(0, sim.DebugEdits);
            return hashes;
        }
        var a = Run();
        Assert.Equal(a, Run());
        Assert.True(a.Distinct().Count() > 40);
    }

    // ---------------------------------------------------------------- the scan

    [Fact]
    public void AScanReadsTenReadingsInThreePassesAndKeepsItsProgress()
    {
        var (sim, site) = AtField();
        var sys = sim.System!;
        var ship = Ship(sim);
        var report = sys.SiteReportFor(0, site)!;
        Assert.Contains(report.Rows, r => r.Label == "HULKS");
        Assert.Null(sys.HulkScanProblem(0, site, 0));
        var seconds = sys.HulkScanSeconds(0, site, 0);
        Assert.InRange(seconds, 10, 60);
        var version = sys.Version;
        Do(sim, new HulkScanCommand(0, ship.Id, site, 0));
        Assert.True(sys.Version > version);
        Assert.True(Hulk(sim, site, 0).Scanning);
        Assert.Equal(ScanPass.Surface, Hulk(sim, site, 0).ActivePass);

        // Readings come in order, one per tenth; the passes in turn.
        var known = 0;
        var passes = new List<ScanPass>();
        for (var t = 0; t < seconds * Simulation.TickRate / 2; t++)
        {
            sim.Step();
            var h = Hulk(sim, site, 0);
            var now = h.Readings.Count(r => r.Known);
            Assert.True(now >= known && now - known <= 1);
            Assert.All(h.Readings.Take(now), r => Assert.True(r.Known));
            Assert.All(h.Readings.Skip(now), r => Assert.False(r.Known));
            if (now > known) Assert.True(sys.Version > version); // a new reading: the view changed
            known = now;
            if (h.ActivePass is { } pass && (passes.Count == 0 || passes[^1] != pass)) passes.Add(pass);
        }
        Assert.InRange(known, 4, 5);
        Assert.Equal(new[] { ScanPass.Surface, ScanPass.Deep }, passes);
        var half = Hulk(sim, site, 0);
        Assert.True(half.BandKnown);
        Assert.NotEqual("", half.Origin);
        Assert.Empty(half.Jobs); // none until the scan is complete
        Assert.Equal("finish the scan first", sys.HulkJobProblem(0, site, 0, Rules.Jobs[0].Id));
        Assert.Equal(new[] { ScanPass.Surface, ScanPass.Surface, ScanPass.Surface, ScanPass.Deep, ScanPass.Deep, ScanPass.Deep, ScanPass.Deep, ScanPass.Focus, ScanPass.Focus, ScanPass.Focus },
            half.Readings.Select(r => r.Pass));

        // Another hulk: the scan moves there and the first keeps what it had.
        Do(sim, new HulkScanCommand(0, ship.Id, site, 1));
        Assert.False(Hulk(sim, site, 0).Scanning);
        Assert.True(Hulk(sim, site, 1).Scanning);
        Seconds(sim, 3);
        Assert.Equal(half.ScanPercent, Hulk(sim, site, 0).ScanPercent);
        var second = Hulk(sim, site, 1).ScanPercent;
        Assert.True(second > 0);

        // The same order again stops it; leaving the site stops it too. Progress stays.
        Do(sim, new HulkScanCommand(0, ship.Id, site, 1));
        Assert.False(Hulk(sim, site, 1).Scanning);
        Do(sim, new HulkScanCommand(0, ship.Id, site, 0));
        Assert.True(Hulk(sim, site, 0).Scanning);
        var body = sys.Bodies.First(b => sys.CourseProblem(0, ship.Id, b.Id) == null).Id;
        Do(sim, new SetCourseCommand(0, ship.Id, body));
        Seconds(sim, 2);
        Assert.False(Hulk(sim, site, 0).Scanning);
        Assert.InRange(Hulk(sim, site, 0).ScanPercent, half.ScanPercent, half.ScanPercent + 5f);
        Assert.StartsWith("the ship must be at", sys.HulkScanProblem(0, site, 0));
        Assert.Contains("the ship must be at", Refused(sim, new HulkScanCommand(0, ship.Id, site, 0)));
        Until(sim, () => ship.AtBody == body, 300, "reaches the body");
        GoTo(sim, site);
        var back = Hulk(sim, site, 0);
        Assert.InRange(back.ScanPercent, half.ScanPercent, half.ScanPercent + 5f);
        Assert.Equal(second, Hulk(sim, site, 1).ScanPercent);

        // It continues from there to the end; then the jobs are listed and the hulk can't be scanned again.
        Do(sim, new HulkScanCommand(0, ship.Id, site, 0));
        Until(sim, () => Hulk(sim, site, 0).ScanPercent >= 100f, seconds, "the scan completes in the time left");
        var done = Hulk(sim, site, 0);
        Assert.False(done.Scanning);
        Assert.Null(done.ActivePass);
        Assert.All(done.Readings, r => Assert.True(r.Known));
        Assert.EndsWith("is scanned", sys.HulkScanProblem(0, site, 0));
        Assert.Contains(sys.StatusOf(0)!.Log, l => l.Text == "Scan of G-1 complete");
        Assert.Equal(1, sys.GraveyardProgress(0, site)!.Value.Scanned);
        Assert.Equal(0, sim.DebugEdits);
        Assert.Equal(7, View(sim, site).Capabilities.Count);
        Assert.Equal(sys.Capability(0, "hold"), View(sim, site).Capabilities["hold"]);
    }

    [Fact]
    public void WithTheSensorsDownTheFocusBeamWaitsAndTheScanIsSlower()
    {
        var (sim, site) = AtField();
        var sys = sim.System!;
        var ship = Ship(sim);
        var seconds = sys.HulkScanSeconds(0, site, 0);
        Debug(sim, DebugSpaceField.SystemDown, "sensors", 3000);
        Assert.InRange(sys.HulkScanSeconds(0, site, 0), seconds * 12 / 10, seconds * 14 / 10 + 1); // × 1.3
        Do(sim, new HulkScanCommand(0, ship.Id, site, 0));
        Seconds(sim, seconds * 2);
        var h = Hulk(sim, site, 0);
        Assert.Equal(70f, h.ScanPercent);
        Assert.All(h.Readings, r => Assert.Equal(r.Pass != ScanPass.Focus, r.Known));
        Assert.Empty(h.Jobs);
        Do(sim, new HulkScanCommand(0, ship.Id, site, 0)); // stop it: starting again says why it waits
        Assert.Equal("the sensors are down: the focus beam needs them", sys.HulkScanProblem(0, site, 0));
        Assert.Null(sys.HulkScanProblem(0, site, 1)); // the sweeps of another hulk still work
        Debug(sim, DebugSpaceField.SystemDown, "sensors", 0);
        Do(sim, new HulkScanCommand(0, ship.Id, site, 0));
        Until(sim, () => Hulk(sim, site, 0).ScanPercent >= 100f, seconds / 2 + 2, "the focus beam finishes");
        Assert.All(Hulk(sim, site, 0).Readings, r => Assert.True(r.Known));
    }

    // ---------------------------------------------------------------- jobs

    [Theory]
    [InlineData("tereshkova")]
    [InlineData("armstrong")]
    [InlineData("bastion")]
    [InlineData("meridian")]
    [InlineData("horizon")]
    [InlineData("cochrane")]
    public void EveryJobCanBeDoneOnTheShipOnceItHasWhatTheJobNeeds(string ship)
    {
        var a = PlayJobs(ship);
        var b = PlayJobs(ship);
        Assert.Equal(a, b);
    }

    private List<ulong> PlayJobs(string shipId)
    {
        var sim = Game(shipId, 1701);
        var sys = sim.System!;
        var ship = Ship(sim);
        var hashes = new List<ulong>();
        var done = 0;
        foreach (var def in Rules.Jobs)
        {
            Debug(sim, DebugSpaceField.Hull, null, 100);
            if (def.Effect == "tow" && sys.TowOf(0) != null) Do(sim, new ShipHoldCommand(0, ship.Id, "jettison", "tow", 1));
            var (site, hulk) = FindJob(sim, def.Id);
            GoTo(sim, site);
            var view = JobOf(sim, site, hulk, def.Id);
            Assert.Equal(def.Title, view.Title);
            Assert.NotEqual("", view.Reward);
            Assert.Equal(def.Timer > 0, view.TimerSeconds > 0);

            // What the ship can't do stays listed with the reason, and the order is refused.
            if (view.Problem is { } why && why != "dock first") // part 2: a dock job the ship could do says "dock first"
            {
                Assert.False(view.Open);
                Assert.Matches(@"^needs [A-Z][a-z ]+ \d+ \(you have \d+\)$", why);
                Assert.EndsWith(why, Refused(sim, new HulkJobCommand(0, ship.Id, site, hulk, def.Id)));
                Assert.False(JobOf(sim, site, hulk, def.Id).Active);
            }
            if (!Equip(sim, site, hulk, def.Id))
            {
                _out.WriteLine($"{shipId} {def.Id}: no room in the hold ({sys.HulkJobProblem(0, site, hulk, def.Id)})");
                continue;
            }
            Assert.Null(sys.HulkJobProblem(0, site, hulk, def.Id));
            Assert.True(JobOf(sim, site, hulk, def.Id).Open);
            var status = sys.StatusOf(0)!;
            var people = status.CrewTotal + status.Hold.Where(l => l.Item.StartsWith(StarSystemState.SurvivorsPrefix)).Sum(l => l.Count);
            var salvage = def.Salvage.Length > 0 ? Held(sim, StarSystemState.SalvagePrefix + def.Salvage) : 0;
            var ore = def.Ore.Length > 0 ? Held(sim, StarSystemState.OrePrefix + def.Ore) : 0;
            var seconds = view.Seconds;
            Do(sim, new HulkJobCommand(0, ship.Id, site, hulk, def.Id));
            Assert.True(JobOf(sim, site, hulk, def.Id).Active);
            Seconds(sim, seconds / 2);
            Assert.InRange(JobOf(sim, site, hulk, def.Id).Progress, 0.3f, 0.7f);
            if (def.Effect == "tow") Until(sim, () => sys.GraveyardOf(0, site)!.Hulks[hulk].Towed, seconds, $"{def.Id} done");
            else Until(sim, () => JobOf(sim, site, hulk, def.Id).Done, seconds, $"{def.Id} done");
            done++;

            status = sys.StatusOf(0)!;
            if (def.Survivors) Assert.True(status.CrewTotal + status.Hold.Where(l => l.Item.StartsWith(StarSystemState.SurvivorsPrefix)).Sum(l => l.Count) > people, "survivors aboard");
            if (def.Salvage.Length > 0) Assert.True(Held(sim, StarSystemState.SalvagePrefix + def.Salvage) > salvage, def.Salvage);
            if (def.Ore.Length > 0) Assert.Equal(0, (Held(sim, StarSystemState.OrePrefix + def.Ore) - ore) % Campaign.SpaceSites!.OrePerContainer);
            if (def.Ore.Length > 0) Assert.True(Held(sim, StarSystemState.OrePrefix + def.Ore) > ore);
            Assert.Contains(status.Log, l => l.Text.Contains($"\"{def.Title}\" done"));
            if (def.Effect == "tow")
            {
                var towed = sys.Site(sys.TowOf(0)!)!;
                Assert.Equal(SiteKind.KnownDerelict, towed.Kind);
                Assert.True(towed.NoReactor);
                Assert.Empty(sys.GraveyardOf(0, site)!.Hulks[hulk].Jobs);
                Assert.EndsWith("was towed away", sys.HulkScanProblem(0, site, hulk));
            }
            else
            {
                Assert.EndsWith("done already", Refused(sim, new HulkJobCommand(0, ship.Id, site, hulk, def.Id)));
                Assert.Equal(-1, JobOf(sim, site, hulk, def.Id).TimerSeconds);
            }
            if (def.Piece) Assert.True(View(sim, site).LogPieces >= 1);
            hashes.Add(sim.StateHash());
        }
        _out.WriteLine($"{shipId}: {done} of {Rules.Jobs.Count} jobs done, hull {sys.StatusOf(0)!.Hull}");
        Assert.True(done >= Rules.Jobs.Count - 2, $"{done} jobs done");
        return hashes;
    }

    [Fact]
    public void ASecondOrderCallsTheJobOffAndLeavingLosesItsProgress()
    {
        var sim = Game("meridian", 1701);
        var sys = sim.System!;
        var ship = Ship(sim);
        var (site, hulk) = FindJob(sim, "study_source");
        GoTo(sim, site);
        Assert.True(Equip(sim, site, hulk, "study_source"));
        Do(sim, new HulkJobCommand(0, ship.Id, site, hulk, "study_source"));
        Seconds(sim, 10);
        Assert.True(JobOf(sim, site, hulk, "study_source").Progress > 0f);
        Do(sim, new HulkJobCommand(0, ship.Id, site, hulk, "study_source"));
        var job = JobOf(sim, site, hulk, "study_source");
        Assert.False(job.Active);
        Assert.Equal(0f, job.Progress);
        Assert.True(job.Open);
        Do(sim, new HulkJobCommand(0, ship.Id, site, hulk, "study_source"));
        Seconds(sim, 10);
        Do(sim, new SetCourseCommand(0, ship.Id, sys.Bodies.First(b => sys.CourseProblem(0, ship.Id, b.Id) == null).Id));
        Seconds(sim, 1);
        Assert.False(JobOf(sim, site, hulk, "study_source").Active);
        Assert.False(JobOf(sim, site, hulk, "study_source").Done);
        Assert.StartsWith("the ship must be at", JobOf(sim, site, hulk, "study_source").Problem);
    }

    // ---------------------------------------------------------------- risks

    [Fact]
    public void LiveGunsFireOnceAtAShipThatStartsWorkUntilTheyAreDisabled()
    {
        var sim = Game("bastion", 1701);
        var sys = sim.System!;
        var ship = Ship(sim);
        var (site, hulk) = FindJob(sim, "disable_guns", minJobs: 2);
        GoTo(sim, site);
        var other = Hulk(sim, site, hulk).Jobs.First(j => j.Id != "disable_guns" && !j.Done).Id;
        Assert.True(Equip(sim, site, hulk, other));
        Assert.Equal(Fix64.FromInt(100), sys.StatusOf(0)!.Hull);
        Do(sim, new HulkJobCommand(0, ship.Id, site, hulk, other));
        var hit = Fix64.FromInt(100) - sys.StatusOf(0)!.Hull;
        Assert.InRange(hit.FloorToInt(), Rules.GunsHullMin, Rules.GunsHullMax);
        Assert.True(JobOf(sim, site, hulk, other).Active);
        Do(sim, new HulkJobCommand(0, ship.Id, site, hulk, other)); // call it off
        var hull = sys.StatusOf(0)!.Hull;
        Do(sim, new HulkJobCommand(0, ship.Id, site, hulk, other)); // again: they fired already
        Assert.Equal(hull, sys.StatusOf(0)!.Hull);
        Do(sim, new HulkJobCommand(0, ship.Id, site, hulk, other));

        // Disabling them is done from range: no fire. A second field's guns fire at a fresh ship, but not once disabled.
        var (site2, hulk2) = FindJob(sim, "disable_guns", minJobs: 2);
        GoTo(sim, site2);
        Debug(sim, DebugSpaceField.Hull, null, 100);
        Assert.True(Equip(sim, site2, hulk2, "disable_guns"));
        Do(sim, new HulkJobCommand(0, ship.Id, site2, hulk2, "disable_guns"));
        Until(sim, () => JobOf(sim, site2, hulk2, "disable_guns").Done, 200, "guns disabled");
        var next = Hulk(sim, site2, hulk2).Jobs.First(j => j.Id != "disable_guns" && !j.Done).Id;
        Assert.True(Equip(sim, site2, hulk2, next));
        Do(sim, new HulkJobCommand(0, ship.Id, site2, hulk2, next));
        Assert.True(JobOf(sim, site2, hulk2, next).Active);
        Assert.Equal(Fix64.FromInt(100), sys.StatusOf(0)!.Hull);
    }

    [Fact]
    public void ARadiationLeakMakesJobsTakeThreeTimesAsLongUntilItIsSealed()
    {
        var sim = Game("armstrong", 1701);
        var sys = sim.System!;
        var ship = Ship(sim);
        var (site, hulk) = FindJob(sim, "seal_leak", minJobs: 2);
        GoTo(sim, site);
        foreach (var j in Hulk(sim, site, hulk).Jobs)
            Assert.Equal(Rules.Job(j.Id)!.Seconds * (j.Id == "seal_leak" ? 1 : Rules.LeakSlow), j.Seconds);
        Assert.True(Equip(sim, site, hulk, "seal_leak"));
        Debug(sim, DebugSpaceField.Hull, null, 100);
        Do(sim, new HulkJobCommand(0, ship.Id, site, hulk, "seal_leak"));
        Until(sim, () => JobOf(sim, site, hulk, "seal_leak").Done, Rules.Job("seal_leak")!.Seconds + 1, "sealed");
        foreach (var j in Hulk(sim, site, hulk).Jobs)
            Assert.Equal(Rules.Job(j.Id)!.Seconds, j.Seconds);
    }

    [Fact]
    public void AFailingReactorThatRunsOutLosesTheHulkAndHurtsAShipWorkingOnIt()
    {
        var sim = Game("armstrong", 1701);
        var sys = sim.System!;
        var ship = Ship(sim);
        var (site, hulk) = FindJob(sim, "safe_reactor");
        var def = Rules.Job("safe_reactor")!;
        Assert.InRange(JobOf(sim, site, hulk, "safe_reactor").TimerSeconds, def.Timer - 2, def.Timer); // from the scan that read it
        GoTo(sim, site);
        Assert.True(Equip(sim, site, hulk, "safe_reactor"));
        Until(sim, () => JobOf(sim, site, hulk, "safe_reactor").TimerSeconds <= 20, def.Timer, "the timer runs down");
        Debug(sim, DebugSpaceField.Hull, null, 100);
        Do(sim, new HulkJobCommand(0, ship.Id, site, hulk, "safe_reactor"));
        var hull = sys.StatusOf(0)!.Hull; // after any guns
        Assert.True(JobOf(sim, site, hulk, "safe_reactor").Active);
        var pieces = sys.GraveyardProgress(0, site)!.Value.PiecesInReach;
        var carried = Hulk(sim, site, hulk).LogPiece;
        Seconds(sim, 22);
        var lost = Hulk(sim, site, hulk);
        Assert.True(lost.Lost);
        Assert.Empty(lost.Jobs);
        Assert.Equal(hull - Fix64.FromInt(def.TimeoutHull * Rules.DockReactorHull), sys.StatusOf(0)!.Hull); // part 2: it is a dock job, and docked costs twice
        Assert.EndsWith("is lost", sys.HulkScanProblem(0, site, hulk));
        Assert.EndsWith("is lost", Refused(sim, new HulkJobCommand(0, ship.Id, site, hulk, "safe_reactor")));
        Assert.Equal(pieces - (carried ? 1 : 0), sys.GraveyardProgress(0, site)!.Value.PiecesInReach);
        Assert.Contains(sys.StatusOf(0)!.Log, l => l.Text.Contains("the hulk is lost"));

        // Made safe in time, the hulk stays.
        var (site2, hulk2) = FindJob(sim, "safe_reactor");
        GoTo(sim, site2);
        Debug(sim, DebugSpaceField.Hull, null, 100);
        Assert.True(Equip(sim, site2, hulk2, "safe_reactor")); // part 2: a dock job
        Do(sim, new HulkJobCommand(0, ship.Id, site2, hulk2, "safe_reactor"));
        Until(sim, () => JobOf(sim, site2, hulk2, "safe_reactor").Done, 200, "made safe");
        Seconds(sim, def.Timer);
        Assert.False(Hulk(sim, site2, hulk2).Lost);
    }

    [Fact]
    public void SurvivorsWhoseAirRunsOutAreLost()
    {
        var sim = Game("tereshkova", 1701);
        var sys = sim.System!;
        var (site, hulk) = Find(sim, h => h.Jobs.Any(j => j.Id == "rescue_survivors") && h.Jobs.All(j => j.Id != "safe_reactor"), "survivors, no failing reactor");
        GoTo(sim, site);
        Seconds(sim, Rules.Job("rescue_survivors")!.Timer);
        var job = JobOf(sim, site, hulk, "rescue_survivors");
        Assert.Equal(0, job.TimerSeconds);
        Assert.False(job.Open);
        Assert.Equal("too late: the time ran out", job.Problem);
        Assert.EndsWith("too late: the time ran out", Refused(sim, new HulkJobCommand(0, Ship(sim).Id, site, hulk, "rescue_survivors")));
        Assert.False(Hulk(sim, site, hulk).Lost);
    }

    [Fact]
    public void ATowedHulkIsHandedInUnderTheTowingRules()
    {
        var sim = Game("armstrong", 1701);
        var sys = sim.System!;
        var ship = Ship(sim);
        var (site, hulk) = FindJob(sim, "tow_hulk");
        GoTo(sim, site);
        Assert.True(Equip(sim, site, hulk, "tow_hulk"));
        Debug(sim, DebugSpaceField.SystemDown, "tractor", 600);
        Assert.Equal("needs Tractor 2 (you have 0)", sys.HulkJobProblem(0, site, hulk, "tow_hulk"));
        Debug(sim, DebugSpaceField.SystemDown, "tractor", 0);
        Debug(sim, DebugSpaceField.Hull, null, 100);
        Do(sim, new HulkJobCommand(0, ship.Id, site, hulk, "tow_hulk"));
        Until(sim, () => sys.TowOf(0) != null, 200, "in tow");
        var wreck = sys.TowOf(0)!;
        Assert.Equal(0, sys.TowerOf(wreck));
        var station = First(sim, SiteKind.Station)!;
        var latinum = sim.Players[0].Stock[Campaign.Resource("latinum").Index];
        GoTo(sim, station.Id);
        Assert.Equal(sys.ShipPosition(ship, sim.Tick), sys.Site(wreck)!.Position);
        Do(sim, new ShipHoldCommand(0, ship.Id, "drop", "tow", 1));
        Assert.Null(sys.TowOf(0));
        Assert.True(sim.Players[0].Stock[Campaign.Resource("latinum").Index] > latinum);
        Assert.True(sys.SiteWork(0, wreck)!.Towed);
    }

    [Fact]
    public void TheTestPanelSetsAHulksBand()
    {
        var sim = Game("tereshkova", 1701);
        var (site, hulk) = Find(sim, h => h.Band == HulkBand.Scarred, "a scarred hulk");
        Assert.Equal("sound", Hulk(sim, site, hulk).Readings[0].State);
        Debug(sim, DebugSpaceField.HulkBand, site, hulk * 10 + (int)HulkBand.Wreckage);
        var h = Hulk(sim, site, hulk);
        Assert.Equal(HulkBand.Wreckage, h.Band);
        Assert.Equal("wreckage", h.Readings[0].State);
        Assert.DoesNotContain(h.Jobs, j => j.Id == "tow_hulk");
        Assert.NotNull(sim.System!.DebugSpaceProblem(sim, new DebugSpaceCommand(0, 0, DebugSpaceField.HulkBand, site, hulk * 10 + 7)));
        Assert.NotNull(sim.System!.DebugSpaceProblem(sim, new DebugSpaceCommand(0, 0, DebugSpaceField.HulkScan, site, 99)));
        Assert.NotNull(sim.System!.DebugSpaceProblem(sim, new DebugSpaceCommand(0, 0, DebugSpaceField.HulkScan, "s1", 0)));
    }

    // ---------------------------------------------------------------- refusals

    [Fact]
    public void RefusedOrdersChangeNothing()
    {
        (Simulation Sim, string Site, int Hulk) Make()
        {
            var sim = Game("tereshkova", 1701);
            var (site, hulk) = FindJob(sim, "break_lock"); // science 3: the Explorer can't
            GoTo(sim, site);
            return (sim, site, hulk);
        }
        var (probe, site, hulk) = Make();
        var id = Ship(probe).Id;
        var unscanned = "";
        Debug(probe, DebugSpaceField.SpawnSite, "graveyard", -1);
        unscanned = probe.System!.Sites[^1].Id; // detected only
        var bad = new Command[]
        {
            new HulkScanCommand(0, id, "nope", 0), new HulkScanCommand(0, id, site, -1), new HulkScanCommand(0, id, site, 99), new HulkScanCommand(0, id, site, hulk),
            new HulkScanCommand(1, id, site, 0), new HulkScanCommand(0, id + 50, site, 0), new HulkScanCommand(-1, id, site, 0), new HulkScanCommand(0, id, null!, 0),
            new HulkScanCommand(0, id, unscanned, 0), new HulkScanCommand(0, id, First(probe, SiteKind.Station)!.Id, 0),
            new HulkJobCommand(0, id, "nope", 0, "read_core"), new HulkJobCommand(0, id, site, 99, "read_core"), new HulkJobCommand(0, id, site, hulk, "nope"),
            new HulkJobCommand(0, id, site, hulk, null!), new HulkJobCommand(0, id, site, hulk, "break_lock"), new HulkJobCommand(1, id, site, hulk, "break_lock"),
            new HulkJobCommand(0, id + 50, site, hulk, "break_lock"), new HulkJobCommand(0, id, unscanned, 0, "read_core"),
            new DebugSpaceCommand(0, 0, DebugSpaceField.HulkScan, site, 99), new DebugSpaceCommand(0, 0, DebugSpaceField.HulkBand, site, 6),
            new DebugSpaceCommand(0, 0, DebugSpaceField.HulkScan, "s1", 0),
        };
        Assert.Matches(@"^needs Science 3 \(you have \d\)$", probe.System!.HulkJobProblem(0, site, hulk, "break_lock"));
        foreach (var c in bad)
        {
            var (sim, s, h) = Make();
            Debug(sim, DebugSpaceField.SpawnSite, "graveyard", -1);
            var (twin, _, _) = Make();
            Debug(twin, DebugSpaceField.SpawnSite, "graveyard", -1);
            Assert.Equal((site, hulk), (s, h));
            Refused(sim, c);
            twin.Step();
            Assert.Equal(twin.StateHash(), sim.StateHash());
        }
        var planet = MatchSetup.CreatePlanetLanding(TestData.Real, 1701);
        Assert.EndsWith("no star system", Refused(planet, new HulkScanCommand(0, 1, "s1", 0)));
        Assert.EndsWith("no star system", Refused(planet, new HulkJobCommand(0, 1, "s1", 0, "read_core")));
    }

    // ---------------------------------------------------------------- the story

    [Fact]
    public void ThreeLogPiecesTellTheStoryAndTheSideJobIsDone()
    {
        var a = PlayStory();
        Assert.Equal(a, PlayStory());
    }

    private List<ulong> PlayStory()
    {
        var sim = Game("meridian", FieldSeed.Value);
        var sys = sim.System!;
        var ship = Ship(sim);
        Assert.Null(sim.Missions.Enable(Campaign.ShipChoice("meridian")!.Chain));
        var field = First(sim, SiteKind.Graveyard)!;
        MissionState State() => sim.Missions.PoolStates(0).First(s => s.Id == "graveyard_story").State;
        Detect(sim, field.Id);
        Until(sim, () => State() == MissionState.Offered, 5, "the side job is offered");
        Do(sim, new MissionChoiceCommand(0, "graveyard_story", "accept"));
        Assert.Equal(MissionState.Active, State());
        Identify(sim, field.Id);
        var site = field.Id;
        var view = View(sim, site);
        Assert.Equal(field.Name, view.Title);
        Assert.Equal(0, view.LogPieces);
        Assert.Equal(Rules.Pieces, view.LogPiecesNeeded);
        Assert.False(view.StoryKnown);
        Assert.Equal("", view.StoryText);

        // Scan every hulk with the real scan. A failing reactor is made safe as soon as its hulk is scanned (it would
        // take the hulk and its log with it).
        void Work(int h, string job)
        {
            if (sys.StatusOf(0)!.Hull < Fix64.FromInt(60)) Debug(sim, DebugSpaceField.Hull, null, 100);
            Assert.True(Equip(sim, site, h, job), $"{job}: {sys.HulkJobProblem(0, site, h, job)}");
            Do(sim, new HulkJobCommand(0, ship.Id, site, h, job));
            Until(sim, () => Hulk(sim, site, h).Lost || JobOf(sim, site, h, job).Done, 400, job);
        }
        for (var h = 0; h < view.Hulks.Count; h++)
        {
            Assert.Null(sys.HulkScanProblem(0, site, h));
            Do(sim, new HulkScanCommand(0, ship.Id, site, h));
            var hulk = h;
            Until(sim, () => Hulk(sim, site, hulk).ScanPercent >= 100f, 90, $"hulk {h} scanned");
            if (Hulk(sim, site, h).Jobs.Any(j => j.Id == "safe_reactor")) Work(h, "safe_reactor");
        }
        Assert.Equal(view.Hulks.Count, sys.GraveyardProgress(0, site)!.Value.Scanned);

        // Read the logs: every job that gives a piece, until the story is known.
        var sitesBefore = sys.Sites.Select(s => s.Id).ToList();
        foreach (var h in View(sim, site).Hulks.Where(h => h.LogPiece && !h.Lost))
        {
            if (View(sim, site).StoryKnown) break;
            Work(h.Index, h.Jobs.First(j => Rules.Job(j.Id)!.Piece).Id);
        }
        view = View(sim, site);
        Assert.True(view.StoryKnown, $"{view.LogPieces} pieces");
        Assert.Equal(Rules.Pieces, view.LogPieces);
        Assert.Equal(Rules.LineOf(field.Variant), view.StoryText);
        Assert.Contains(sys.StatusOf(0)!.Log, l => l.Text.Contains("we know what happened here"));
        var followUp = sys.Sites.Single(s => !sitesBefore.Contains(s.Id) && s.Kind == SpaceSiteRules.KindOf(Rules.FollowUpKind)); // events may have arrived too
        Assert.Equal(SiteKnowledge.Detected, sys.SiteKnowledgeOf(0, followUp.Id));
        Assert.InRange(FixVec2.Distance(followUp.Position, field.Position).FloorToInt(), Rules.FollowUpMin.FloorToInt() - 1, Rules.FollowUpMax.FloorToInt() + 1);
        Assert.Contains(sys.SiteReportFor(0, site)!.Rows, r => r.Label == "LOG PIECES" && r.Value == "we know what happened here");
        Until(sim, () => State() == MissionState.Completed, 10, "the side job completes");
        var hashes = new List<ulong>();
        for (var s = 0; s < 10; s++)
        {
            Seconds(sim, 1);
            hashes.Add(sim.StateHash());
        }
        return hashes;
    }
}
