using FinalFrontier.Sim.Core;
using FinalFrontier.Sim.Data;
using FinalFrontier.Sim.Math;
using FinalFrontier.Sim.Missions;
using FinalFrontier.Sim.Space;
using static FinalFrontier.Sim.Tests.GraveyardTests;
using static FinalFrontier.Sim.Tests.SpaceJobs;

namespace FinalFrontier.Sim.Tests;

/// <summary>Graveyard part 2 (docs/graveyard-contract.md "Part 2"): docking with a hulk, jobs as steps on the hull, dock
/// and range jobs, and the three missions about one derelict ship. Commands only; the test panel puts fields next to the
/// ship and gives a ship what a job needs (GraveyardTests.Find / Equip).</summary>
public class GraveyardDockTests
{
    /// <summary>The three pool jobs of part 2.</summary>
    public static readonly string[] Missions = { "cold_sleep", "silence_the_guns", "dead_reckoning" };

    private static void Dock(Simulation sim, string site, int hulk)
    {
        Do(sim, new HulkDockCommand(0, Ship(sim).Id, site, hulk));
        Until(sim, () => Hulk(sim, site, hulk).Docked, sim.System!.HulkDockSeconds(0) + 1, "docked");
    }

    // ---------------------------------------------------------------- docking

    [Fact]
    public void DockingTakesTimeAndASecondOrderUndocks()
    {
        var sim = Game("armstrong", 1701);
        var sys = sim.System!;
        var ship = Ship(sim);
        var (site, hulk) = Find(sim, h => h.Band == HulkBand.Scarred && h.Guns == 0, "a sound hulk without guns");
        Assert.StartsWith("the ship must be at", sys.HulkDockProblem(0, site, hulk));
        GoTo(sim, site);
        Debug(sim, DebugSpaceField.SystemDown, "tractor", 600);
        Assert.StartsWith("the tractor is down", sys.HulkDockProblem(0, site, hulk));
        Assert.Contains("the tractor is down", Refused(sim, new HulkDockCommand(0, ship.Id, site, hulk)));
        Debug(sim, DebugSpaceField.SystemDown, "tractor", 0);
        Assert.Null(sys.HulkDockProblem(0, site, hulk));
        Assert.Equal(-1, View(sim, site).DockedHulk);
        Assert.Equal(-1f, Hulk(sim, site, hulk).DockProgress);
        var seconds = sys.HulkDockSeconds(0);
        Assert.InRange(seconds, Rules.DockSeconds / 2, Rules.DockSeconds * 2);

        var version = sys.Version;
        Do(sim, new HulkDockCommand(0, ship.Id, site, hulk));
        Assert.True(sys.Version > version);
        var h = Hulk(sim, site, hulk);
        Assert.False(h.Docked);
        Assert.False(h.Undocking);
        Assert.InRange(h.DockProgress, 0f, 0.2f);
        Assert.Equal(hulk, View(sim, site).DockedHulk);
        Seconds(sim, seconds / 2);
        Assert.InRange(Hulk(sim, site, hulk).DockProgress, 0.3f, 0.7f);
        version = sys.Version;
        Until(sim, () => Hulk(sim, site, hulk).Docked, seconds / 2 + 2, "locked on");
        Assert.True(sys.Version > version);
        Assert.Equal(-1f, Hulk(sim, site, hulk).DockProgress);
        Assert.Contains(sys.StatusOf(0)!.Log, l => l.Text == $"Docked with {h.Name}");
        Assert.True(sys.HulkDocked(0, site));

        // One hulk at a time; a scan still works docked.
        var other = View(sim, site).Hulks.First(x => x.Index != hulk && !x.Lost && x.Band != HulkBand.Wreckage).Index;
        Assert.Equal($"docked with {h.Name}: undock first", sys.HulkDockProblem(0, site, other));
        Assert.EndsWith("undock first", Refused(sim, new HulkDockCommand(0, ship.Id, site, other)));

        // The same order again undocks; a third while undocking is refused.
        Assert.Null(sys.HulkDockProblem(0, site, hulk));
        Do(sim, new HulkDockCommand(0, ship.Id, site, hulk));
        h = Hulk(sim, site, hulk);
        Assert.True(h.Undocking);
        Assert.False(h.Docked);
        Assert.InRange(h.DockProgress, 0f, 0.3f);
        Assert.Equal(hulk, View(sim, site).DockedHulk);
        Assert.EndsWith("undocking already", Refused(sim, new HulkDockCommand(0, ship.Id, site, hulk)));
        Until(sim, () => View(sim, site).DockedHulk == -1, Rules.UndockSeconds * 2 + 1, "clear of her");
        Assert.False(Hulk(sim, site, hulk).Undocking);
        Assert.Equal(-1f, Hulk(sim, site, hulk).DockProgress);
        Assert.Equal(ship.AtSite, site);

        // Never wreckage.
        var (field, wreck) = Find(sim, x => x.Band == HulkBand.Wreckage, "wreckage");
        Assert.EndsWith("nothing to dock with", sys.HulkDockProblem(0, field, wreck));
        Assert.NotNull(sys.DebugSpaceProblem(sim, new DebugSpaceCommand(0, 0, DebugSpaceField.HulkDock, field, wreck)));
    }

    [Fact]
    public void ACourseOrderWhileDockedUndocksFirstAndThenLeaves()
    {
        var sim = Game("armstrong", 1701);
        var sys = sim.System!;
        var ship = Ship(sim);
        var (site, hulk) = Find(sim, h => h.Band == HulkBand.Holed && h.Guns == 0, "a holed hulk without guns");
        GoTo(sim, site);
        Dock(sim, site, hulk);
        var body = sys.Bodies.First(b => sys.CourseProblem(0, ship.Id, b.Id) == null).Id;
        Do(sim, new SetCourseCommand(0, ship.Id, body));
        Assert.Equal(site, ship.AtSite); // still there: undocking first
        Assert.False(ship.InFlight);
        Assert.True(Hulk(sim, site, hulk).Undocking);
        Seconds(sim, 1);
        Assert.False(ship.InFlight);
        Until(sim, () => ship.InFlight, Rules.UndockSeconds * 2 + 1, "the flight starts when the undock is done");
        Assert.Equal(-1, View(sim, site).DockedHulk);
        Assert.Equal(body, ship.ToBody);
        Until(sim, () => ship.AtBody == body, 300, "reaches the body");

        // The same for a course to a site; a job running there is called off at once.
        GoTo(sim, site);
        var job = Hulk(sim, site, hulk).Jobs.FirstOrDefault(j => !j.Done && j.TimerSeconds != 0)?.Id;
        Dock(sim, site, hulk);
        if (job != null && Equip(sim, site, hulk, job))
        {
            Do(sim, new HulkJobCommand(0, ship.Id, site, hulk, job));
            Assert.True(JobOf(sim, site, hulk, job).Active);
            Assert.Equal("busy: call the job off first", sys.HulkDockProblem(0, site, hulk)); // no undocking under a running job
        }
        var station = First(sim, SiteKind.Station)!.Id;
        Do(sim, new SiteCourseCommand(0, ship.Id, station));
        Assert.Equal(site, ship.AtSite);
        Assert.True(Hulk(sim, site, hulk).Undocking);
        if (job != null) Assert.False(JobOf(sim, site, hulk, job).Active);
        Until(sim, () => ship.InFlight, Rules.UndockSeconds * 2 + 1, "leaves for the station");
        Assert.Equal(station, ship.ToSite);
    }

    [Fact]
    public void LiveGunsFireOnceAtAShipThatDocks()
    {
        var sim = Game("bastion", 1701);
        var sys = sim.System!;
        var ship = Ship(sim);
        var (site, hulk) = Find(sim, h => h.Guns > 0 && h.Band != HulkBand.Wreckage && h.Jobs.Count >= 2, "live guns on a hulk that can be docked");
        GoTo(sim, site);
        var h = Hulk(sim, site, hulk);
        Assert.InRange(h.Guns, Rules.GunMountsMin, Rules.GunMountsMax);
        Assert.Equal(h.Guns, h.GunSpots.Count);
        Assert.Equal(Fix64.FromInt(100), sys.StatusOf(0)!.Hull);
        Do(sim, new HulkDockCommand(0, ship.Id, site, hulk));
        var hit = Fix64.FromInt(100) - sys.StatusOf(0)!.Hull;
        Assert.InRange(hit.FloorToInt(), Rules.GunsHullMin, Rules.GunsHullMax);
        Until(sim, () => Hulk(sim, site, hulk).Docked, sys.HulkDockSeconds(0) + 1, "docked all the same");
        var hull = sys.StatusOf(0)!.Hull;
        Do(sim, new HulkDockCommand(0, ship.Id, site, hulk));
        Until(sim, () => View(sim, site).DockedHulk == -1, Rules.UndockSeconds * 2 + 1, "undocked");
        Dock(sim, site, hulk); // again: they fired already
        var job = Hulk(sim, site, hulk).Jobs.First(j => j.Id != "disable_guns" && !j.Done).Id;
        if (Equip(sim, site, hulk, job)) Do(sim, new HulkJobCommand(0, ship.Id, site, hulk, job)); // nor at the job after it
        Assert.Equal(hull, sys.StatusOf(0)!.Hull);
    }

    [Fact]
    public void DockedWithAHulkWhoseReactorFailsCostsTwiceTheHull()
    {
        var sim = Game("armstrong", 1701);
        var sys = sim.System!;
        var (site, hulk) = FindJob(sim, "safe_reactor");
        var def = Rules.Job("safe_reactor")!;
        GoTo(sim, site);
        Debug(sim, DebugSpaceField.HulkDock, site, hulk); // docked at once: no guns
        Assert.True(Hulk(sim, site, hulk).Docked);
        Debug(sim, DebugSpaceField.Hull, null, 100);
        Until(sim, () => Hulk(sim, site, hulk).Lost, def.Timer + 1, "the reactor fails");
        Assert.True(Rules.DockReactorHull >= 2);
        Assert.Equal(Fix64.FromInt(100 - def.TimeoutHull * Rules.DockReactorHull), sys.StatusOf(0)!.Hull);
        Seconds(sim, 1);
        Assert.Equal(-1, View(sim, site).DockedHulk); // nothing left to hold on to
        Assert.False(sys.HulkDocked(0, site));
        Assert.EndsWith("is lost", sys.HulkDockProblem(0, site, hulk));
    }

    // ---------------------------------------------------------------- dock jobs and range jobs

    [Fact]
    public void DockJobsNeedTheDockAndRangeJobsRunFasterDocked()
    {
        var sim = Game("meridian", 1701);
        var sys = sim.System!;
        var ship = Ship(sim);
        // Every job says what it looks like and whether it needs the dock, as the data has it.
        var (site, hulk) = Find(sim, h => h.Band != HulkBand.Wreckage && h.Guns == 0 && h.Jobs.Any(j => j.Id == "read_core") && h.Jobs.Any(j => j.Kind is "cargo" or "plates" or "source" or "leak"),
            "a hulk with a core to read and a range job");
        GoTo(sim, site);
        foreach (var j in Hulk(sim, site, hulk).Jobs)
        {
            Assert.Equal(Rules.Job(j.Id)!.Kind, j.Kind);
            Assert.Equal(Rules.Job(j.Id)!.Dock, j.NeedsDock);
            Assert.Contains(j.Kind, GraveyardRules.JobKinds);
        }
        Assert.True(Equip(sim, site, hulk, "read_core")); // the test panel docks
        Assert.True(Hulk(sim, site, hulk).Docked);
        Do(sim, new HulkDockCommand(0, ship.Id, site, hulk));
        Until(sim, () => View(sim, site).DockedHulk == -1, Rules.UndockSeconds * 2 + 1, "undocked");

        // Undocked: the dock job stays listed with the reason and its order is refused; the range job is open.
        var core = JobOf(sim, site, hulk, "read_core");
        Assert.True(core.NeedsDock);
        Assert.False(core.Open);
        Assert.Equal("dock first", core.Problem);
        Assert.EndsWith("dock first", Refused(sim, new HulkJobCommand(0, ship.Id, site, hulk, "read_core")));
        var range = Hulk(sim, site, hulk).Jobs.First(j => j.Kind is "cargo" or "plates" or "source" or "leak").Id;
        Assert.False(JobOf(sim, site, hulk, range).NeedsDock);
        Assert.True(Equip(sim, site, hulk, range));
        Assert.Equal(-1, View(sim, site).DockedHulk); // a range job needs no dock
        var far = JobOf(sim, site, hulk, range).Seconds;
        var coreSeconds = core.Seconds;

        // Docked: the range job takes 1 / range_speed of the time, the dock job as long as before.
        Dock(sim, site, hulk);
        var near = JobOf(sim, site, hulk, range).Seconds;
        Assert.True(Rules.RangeSpeed >= 2);
        Assert.Equal((far + Rules.RangeSpeed - 1) / Rules.RangeSpeed, near);
        Assert.Equal(coreSeconds, JobOf(sim, site, hulk, "read_core").Seconds);
        Assert.Null(sys.HulkJobProblem(0, site, hulk, "read_core"));
        Do(sim, new HulkJobCommand(0, ship.Id, site, hulk, range));
        Seconds(sim, near - 2);
        Assert.False(JobOf(sim, site, hulk, range).Done);
        Until(sim, () => JobOf(sim, site, hulk, range).Done, 3, "the range job done in the shorter time");
        Do(sim, new HulkJobCommand(0, ship.Id, site, hulk, "read_core"));
        Until(sim, () => JobOf(sim, site, hulk, "read_core").Done, JobOf(sim, site, hulk, "read_core").Seconds + 1, "the core read");

        // A wreckage hulk can't be docked: its dock jobs are done from range.
        var (field, wreck) = Find(sim, h => h.Band == HulkBand.Wreckage && h.Jobs.Any(j => Rules.Job(j.Id)!.Dock && !j.Done && j.TimerSeconds != 0), "wreckage with a dock job");
        GoTo(sim, field);
        var loose = Hulk(sim, field, wreck).Jobs.First(j => Rules.Job(j.Id)!.Dock && !j.Done && j.TimerSeconds != 0);
        Assert.False(loose.NeedsDock);
        Assert.True(Equip(sim, field, wreck, loose.Id));
        Assert.Equal(-1, View(sim, field).DockedHulk);
        Do(sim, new HulkJobCommand(0, ship.Id, field, wreck, loose.Id));
        Assert.True(JobOf(sim, field, wreck, loose.Id).Active);
    }

    [Fact]
    public void JobsOfOneReadingAreAlternatives()
    {
        var sim = Game("tereshkova", 1701);
        var sys = sim.System!;
        var ship = Ship(sim);
        var (site, hulk) = Find(sim, h => h.Band != HulkBand.Wreckage && h.Guns == 0 && h.Jobs.Any(j => j.Id == "take_core") && h.Jobs.All(j => j.Id != "safe_reactor"), "a locked core");
        GoTo(sim, site);
        Assert.Contains(Hulk(sim, site, hulk).Jobs, j => j.Id == "break_lock");
        var reach = sys.GraveyardProgress(0, site)!.Value.PiecesInReach;
        Assert.True(Equip(sim, site, hulk, "take_core"));
        var cores = Held(sim, "salvage:data_core");
        Do(sim, new HulkJobCommand(0, ship.Id, site, hulk, "take_core"));
        Until(sim, () => JobOf(sim, site, hulk, "take_core").Done, JobOf(sim, site, hulk, "take_core").Seconds + 1, "the core is aboard");
        Assert.Equal(cores + 1, Held(sim, "salvage:data_core"));
        var gone = JobOf(sim, site, hulk, "break_lock");
        Assert.False(gone.Open);
        Assert.False(gone.Done);
        Assert.StartsWith("not possible any more", gone.Problem);
        Assert.Equal(reach - 1, sys.GraveyardProgress(0, site)!.Value.PiecesInReach); // her log stays shut
        Assert.True(sys.HulkJobLost(site, "break_lock") || View(sim, site).Hulks.Any(h => h.Index != hulk && h.Jobs.Any(j => j.Id == "break_lock")));
    }

    private static int Held(Simulation sim, string item) => sim.System!.StatusOf(0)!.Hold.Where(l => l.Item == item).Sum(l => l.Count);

    // ---------------------------------------------------------------- steps

    [Fact]
    public void AJobIsARowOfStepsFinishedOneAfterTheOther()
    {
        var sim = Game("armstrong", 1701);
        var sys = sim.System!;
        var ship = Ship(sim);
        var (site, hulk) = Find(sim, h => h.Guns == 0 && h.Jobs.Any(j => j.Id == "carry_cargo" && j.Steps >= 3), "three containers or more");
        GoTo(sim, site);
        Assert.True(Equip(sim, site, hulk, "carry_cargo"));
        var job = JobOf(sim, site, hulk, "carry_cargo");
        Assert.Equal("cargo", job.Kind);
        Assert.StartsWith($"{job.Steps} × ", job.Reward); // one container a step
        Assert.Equal(job.Steps, job.Spots.Count);
        Assert.Equal(job.Steps, job.Spots.Distinct().Count());
        Assert.Equal(0, job.StepsDone);
        var pin = Hulk(sim, site, hulk).Readings[(int)ScanReading.Cargo];
        Assert.Equal(new HullSpot(pin.PinX, pin.PinY, pin.PinZ), job.Spots[0]); // the first at the reading's pin
        Assert.All(Hulk(sim, site, hulk).Jobs, j => Assert.True(j.Steps is >= 1 and <= GraveyardRules.MaxSteps && j.Spots.Count == j.Steps && j.StepsDone == (j.Done ? j.Steps : 0)));

        Do(sim, new HulkJobCommand(0, ship.Id, site, hulk, "carry_cargo"));
        var seen = new List<int> { 0 };
        var version = sys.Version;
        for (var t = 0; t < (job.Seconds + 1) * Simulation.TickRate && !JobOf(sim, site, hulk, "carry_cargo").Done; t++)
        {
            sim.Step();
            var now = JobOf(sim, site, hulk, "carry_cargo");
            Assert.InRange(now.StepsDone - seen[^1], 0, 1);
            if (now.StepsDone == seen[^1]) continue;
            Assert.True(sys.Version > version, "a step finished: the view changed");
            version = sys.Version;
            seen.Add(now.StepsDone);
            if (!now.Done) Assert.InRange(now.Progress, (float)now.StepsDone / now.Steps - 0.01f, (float)(now.StepsDone + 1) / now.Steps);
        }
        Assert.Equal(Enumerable.Range(0, job.Steps + 1), seen);
        Assert.True(JobOf(sim, site, hulk, "carry_cargo").Done);
    }

    [Fact]
    public void ACalledOffGunsJobKeepsTheMountsItBurntOut()
    {
        var sim = Game("bastion", 1701);
        var sys = sim.System!;
        var ship = Ship(sim);
        var (site, hulk) = Find(sim, h => h.Guns >= 3, "three gun mounts or more");
        GoTo(sim, site);
        Assert.True(Equip(sim, site, hulk, "disable_guns"));
        var h = Hulk(sim, site, hulk);
        var job = JobOf(sim, site, hulk, "disable_guns");
        Assert.Equal("guns", job.Kind);
        Assert.False(job.NeedsDock);
        Assert.Equal(h.Guns + 1, job.Steps); // the sensor pulse, then a mount a step
        Assert.Equal(new HullSpot(0f, 0f, 0f), job.Spots[0]);
        Assert.Equal(h.GunSpots, job.Spots.Skip(1));

        Do(sim, new HulkJobCommand(0, ship.Id, site, hulk, "disable_guns"));
        Until(sim, () => JobOf(sim, site, hulk, "disable_guns").StepsDone >= 2, job.Seconds, "the pulse and one mount");
        Do(sim, new HulkJobCommand(0, ship.Id, site, hulk, "disable_guns")); // call it off
        var kept = JobOf(sim, site, hulk, "disable_guns");
        Assert.False(kept.Active);
        Assert.False(kept.Done);
        Assert.Equal(2, kept.StepsDone);
        Assert.Equal(2f / job.Steps, kept.Progress, 3);
        Seconds(sim, 5);
        Assert.Equal(2, JobOf(sim, site, hulk, "disable_guns").StepsDone);

        // It goes on from there: only the mounts left take time.
        Do(sim, new HulkJobCommand(0, ship.Id, site, hulk, "disable_guns"));
        var again = JobOf(sim, site, hulk, "disable_guns");
        Assert.True(again.Active);
        Assert.Equal(2, again.StepsDone);
        Assert.InRange(again.Progress, 2f / job.Steps - 0.001f, 2f / job.Steps + 0.05f);
        var left = job.Seconds * (job.Steps - 2) / job.Steps;
        Seconds(sim, left - 2);
        Assert.False(JobOf(sim, site, hulk, "disable_guns").Done);
        Until(sim, () => JobOf(sim, site, hulk, "disable_guns").Done, 4, "the rest of the mounts");
        Assert.Equal(job.Steps, JobOf(sim, site, hulk, "disable_guns").StepsDone);
        Assert.Equal(Fix64.FromInt(100), sys.StatusOf(0)!.Hull); // from range: they never fired

        // Another job keeps nothing when it is called off.
        var other = Hulk(sim, site, hulk).Jobs.FirstOrDefault(j => !j.Done && !j.NeedsDock && j.TimerSeconds != 0 && j.Seconds >= 20)?.Id;
        if (other == null || !Equip(sim, site, hulk, other)) return;
        Do(sim, new HulkJobCommand(0, ship.Id, site, hulk, other));
        Seconds(sim, JobOf(sim, site, hulk, other).Seconds - 3);
        Do(sim, new HulkJobCommand(0, ship.Id, site, hulk, other));
        Assert.Equal(0, JobOf(sim, site, hulk, other).StepsDone);
        Assert.Equal(0f, JobOf(sim, site, hulk, other).Progress);
    }

    // ---------------------------------------------------------------- refusals, data, the same game twice

    [Fact]
    public void RefusedDockOrdersChangeNothing()
    {
        (Simulation Sim, string Site, int Hulk, string Field, int Wreck) Make()
        {
            var sim = Game("tereshkova", 1701);
            var (site, hulk) = Find(sim, h => h.Band == HulkBand.Scarred, "a sound hulk");
            var (field, wreck) = Find(sim, h => h.Band == HulkBand.Wreckage, "wreckage");
            GoTo(sim, site);
            return (sim, site, hulk, field, wreck);
        }
        var (probe, site, hulk, field, wreck) = Make();
        var id = Ship(probe).Id;
        var bad = new Command[]
        {
            new HulkDockCommand(0, id, "nope", 0), new HulkDockCommand(0, id, site, -1), new HulkDockCommand(0, id, site, 99), new HulkDockCommand(1, id, site, hulk),
            new HulkDockCommand(0, id + 50, site, hulk), new HulkDockCommand(-1, id, site, hulk), new HulkDockCommand(0, id, null!, hulk),
            new HulkDockCommand(0, id, field, wreck), new HulkDockCommand(0, id, First(probe, SiteKind.Station)!.Id, 0),
            new DebugSpaceCommand(0, 0, DebugSpaceField.HulkDock, site, 99), new DebugSpaceCommand(0, 0, DebugSpaceField.HulkDock, field, wreck),
        };
        foreach (var c in bad)
        {
            var (sim, s, h, _, _) = Make();
            var (twin, _, _, _, _) = Make();
            Assert.Equal((site, hulk), (s, h));
            Refused(sim, c);
            twin.Step();
            Assert.Equal(twin.StateHash(), sim.StateHash());
        }
        var planet = MatchSetup.CreatePlanetLanding(TestData.Real, 1701);
        Assert.EndsWith("no star system", Refused(planet, new HulkDockCommand(0, 1, "s1", 0)));
    }

    [Fact]
    public void BadPartTwoDataIsReported()
    {
        Assert.Contains(TestData.Patched(("maps/graveyard.json", "\"range_speed\": 2", "\"range_speed\": 0")).Validate(), p => p.Contains("range_speed"));
        Assert.Contains(TestData.Patched(("maps/graveyard.json", "\"undock_seconds\": 8", "\"undock_seconds\": 0")).Validate(), p => p.Contains("undock_seconds"));
        Assert.Contains(TestData.Patched(("maps/graveyard.json", "\"gun_mounts\": [2, 6]", "\"gun_mounts\": [2, 9]")).Validate(), p => p.Contains("gun_mounts"));
        Assert.Contains(TestData.Patched(("maps/graveyard.json", "\"kind\": \"leak\"", "\"kind\": \"weld\"")).Validate(), p => p.Contains("weld"));
        Assert.Contains(TestData.Patched(("maps/graveyard.json", "\"kind\": \"source\", \"steps\": [2, 4]", "\"kind\": \"source\", \"steps\": [2, 14]")).Validate(), p => p.Contains("steps"));
        Assert.Contains(TestData.Patched(("maps/graveyard.json", "\"id\": \"tow_hulk\", \"kind\": \"tow\"", "\"id\": \"tow_hulk\", \"kind\": \"tow\", \"dock\": true")).Validate(), p => p.Contains("from range"));
        Assert.Contains(TestData.Patched(("missions/space_jobs.json", "\"maker\": \"blade\"", "\"maker\": \"sword\"")).Validate(), p => p.Contains("sword"));
        Assert.Contains(TestData.Patched(("missions/space_jobs.json", "\"band\": \"gutted\"", "\"band\": \"dented\"")).Validate(), p => p.Contains("dented"));
        Assert.Contains(TestData.Patched(("missions/space_jobs.json", "\"weapons:live\"", "\"weapons:loud\"")).Validate(), p => p.Contains("weapons:loud"));
        Assert.Contains(TestData.Patched(("missions/space_jobs.json", "\"job\": \"disable_guns\"", "\"job\": \"polish_guns\"")).Validate(), p => p.Contains("polish_guns"));
        Assert.Contains(TestData.Patched(("missions/space_jobs.json", "\"id\": \"defense\", \"level\": 2", "\"id\": \"shields\", \"level\": 2")).Validate(), p => p.Contains("capability"));
        Assert.Contains(TestData.Patched(("missions/space_jobs.json", "\"id\": \"defense\", \"level\": 2", "\"id\": \"defense\", \"level\": 7")).Validate(), p => p.Contains("level"));
    }

    [Fact]
    public void TheSameDockingGameTwiceGivesTheSameHashes()
    {
        List<ulong> Run()
        {
            var sim = Game("armstrong", 1701);
            var ship = Ship(sim);
            var (site, hulk) = Find(sim, h => h.Band != HulkBand.Wreckage && h.Jobs.Any(j => !j.NeedsDock && j.TimerSeconds != 0), "a hulk to dock with");
            GoTo(sim, site);
            var hashes = new List<ulong>();
            void Go(Command c, int seconds)
            {
                Do(sim, c);
                for (var s = 0; s < seconds; s++)
                {
                    Seconds(sim, 1);
                    hashes.Add(sim.StateHash());
                }
            }
            var before = sim.StateHash();
            Go(new HulkDockCommand(0, ship.Id, site, hulk), 30);
            Assert.NotEqual(before, hashes[0]); // the dock is in the hash
            var job = Hulk(sim, site, hulk).Jobs.First(j => !j.NeedsDock && j.TimerSeconds != 0).Id;
            if (Equip(sim, site, hulk, job)) Go(new HulkJobCommand(0, ship.Id, site, hulk, job), 10);
            Go(new SetCourseCommand(0, ship.Id, sim.System!.Bodies.First(b => sim.System!.CourseProblem(0, ship.Id, b.Id) == null).Id), 20);
            return hashes;
        }
        var a = Run();
        Assert.Equal(a, Run());
        Assert.True(a.Distinct().Count() > 30);
    }

    // ---------------------------------------------------------------- the three missions

    private static MissionState State(Simulation sim, string id) => sim.Missions.PoolStates(0).First(s => s.Id == id).State;

    /// <summary>Gives the ship a capability level (test panel): crew for the division, a working tractor, medical stores.</summary>
    private static void Able(Simulation sim, string capability, int level)
    {
        var sys = sim.System!;
        for (var guard = 0; guard < 8 && sys.Capability(0, capability) < level; guard++)
        {
            var status = sys.StatusOf(0)!;
            void Crew(string division) => Debug(sim, DebugSpaceField.Crew, division, System.Math.Min(1000, status.CrewStart));
            switch (capability)
            {
                case "sensors": Crew("exploration"); break;
                case "tractor":
                    if (status.Down.Any(d => d.System == ShipSystem.Tractor)) Debug(sim, DebugSpaceField.SystemDown, "tractor", 0);
                    else Crew("engineering");
                    break;
                case "medical":
                    if (sys.Capability(0, "science") < Rules.MedicalScience) Crew("science");
                    else Debug(sim, DebugSpaceField.HoldItem, "medical", level - 1);
                    break;
                default: Crew(capability); break;
            }
        }
        Assert.True(sys.Capability(0, capability) >= level, $"{capability} {level}");
    }

    /// <summary>Takes a capability away (test panel): the division's crew, or the medical stores.</summary>
    private static void Unable(Simulation sim, string capability)
    {
        var sys = sim.System!;
        var status = sys.StatusOf(0)!;
        if (capability == "medical")
        {
            if (status.Hold.Any(l => l.Item == "medical" && l.Count > 0)) Debug(sim, DebugSpaceField.HoldItem, "medical", 0);
            return;
        }
        var on = status.Crew.First(c => c.Division == capability).OnDuty;
        if (on > 0) Debug(sim, DebugSpaceField.Crew, capability, -on);
    }

    [Fact]
    public void TheMissionsAreOfferedOnlyToAShipThatCanDoTheKeyJob()
    {
        var sim = Game("tereshkova", 1701);
        var sys = sim.System!;
        Assert.Null(sim.Missions.Enable(Campaign.ShipChoice("tereshkova")!.Chain));
        Unable(sim, "defense");
        Unable(sim, "engineering");
        Unable(sim, "medical");
        Assert.Equal(0, sys.Capability(0, "defense"));
        Assert.True(sys.Capability(0, "medical") < 2);
        Assert.True(sys.Capability(0, "engineering") < 2);
        Seconds(sim, 730); // past every job's waiting time
        Assert.All(Missions, id => Assert.Equal(MissionState.Locked, State(sim, id)));
        var sites = sys.Sites.Count(s => s.Kind == SiteKind.Graveyard);

        Able(sim, "defense", 2);
        Until(sim, () => State(sim, "silence_the_guns") == MissionState.Offered, 3, "Silence the Guns is offered");
        Assert.Equal(MissionState.Locked, State(sim, "cold_sleep"));
        Assert.Equal(MissionState.Locked, State(sim, "dead_reckoning"));
        Assert.Equal(sites, sys.Sites.Count(s => s.Kind == SiteKind.Graveyard)); // nothing is placed before it is accepted
        Able(sim, "medical", 2);
        Until(sim, () => State(sim, "cold_sleep") == MissionState.Offered, 3, "Cold Sleep is offered");
        Able(sim, "engineering", 2);
        Able(sim, "tractor", 2);
        Until(sim, () => State(sim, "dead_reckoning") == MissionState.Offered, 3, "Dead Reckoning is offered");
    }

    [Theory]
    [InlineData("cold_sleep", "meridian", "")]
    [InlineData("silence_the_guns", "bastion", "break_lock")]
    [InlineData("silence_the_guns", "tereshkova", "take_core")]
    [InlineData("dead_reckoning", "armstrong", "")]
    public void EachMissionCanBePlayedOnTheRealRulesAndTwiceGivesTheSameHashes(string mission, string ship, string core)
    {
        var a = PlayMission(mission, ship, core);
        Assert.Equal(a, PlayMission(mission, ship, core));
    }

    private static List<ulong> PlayMission(string mission, string shipId, string core)
    {
        var sim = Game(shipId, 1701);
        var sys = sim.System!;
        var ship = Ship(sim);
        var hashes = new List<ulong>();
        Assert.Null(sim.Missions.Enable(Campaign.ShipChoice(shipId)!.Chain));
        Seconds(sim, 1); // the book is made on the first step
        foreach (var (capability, level) in mission switch
                 {
                     "cold_sleep" => new[] { ("medical", 2) },
                     "silence_the_guns" => new[] { ("defense", 2) },
                     _ => new[] { ("engineering", 2), ("tractor", 2) },
                 })
            Able(sim, capability, level);
        Until(sim, () => State(sim, mission) == MissionState.Offered, 730, $"{mission} is offered");
        var before = sys.Sites.Select(s => s.Id).ToList();
        Do(sim, new MissionChoiceCommand(0, mission, "accept"));
        Assert.Equal(MissionState.Active, State(sim, mission));
        Seconds(sim, 1);
        var site = sys.Sites.Single(s => !before.Contains(s.Id) && s.Kind == SiteKind.Graveyard).Id;
        Assert.Equal(SiteKnowledge.Detected, sys.SiteKnowledgeOf(0, site));
        hashes.Add(sim.StateHash());

        // The lone hulk: what the mission fixed, and nothing else to trip over.
        Identify(sim, site);
        var view = View(sim, site);
        Assert.StartsWith("Derelict G-", view.Title);
        var hulk = Assert.Single(view.Hulks);
        Assert.Equal((mission switch { "cold_sleep" => "hauler", "silence_the_guns" => "blade", _ => "trader" },
            mission switch { "cold_sleep" => HulkBand.Scarred, "silence_the_guns" => HulkBand.Gutted, _ => HulkBand.Holed }), (hulk.Maker, hulk.Band));
        Assert.InRange(hulk.HullPercent, Rules.Band(hulk.Band)!.HullMin, Rules.Band(hulk.Band)!.HullMax);
        Do(sim, new HulkScanCommand(0, ship.Id, site, 0));
        Until(sim, () => Hulk(sim, site, 0).ScanPercent >= 100f, 90, "the hulk is scanned");
        hulk = Hulk(sim, site, 0);
        var jobs = hulk.Jobs.Select(j => j.Id).OrderBy(x => x).ToList();
        Assert.Equal(mission switch
        {
            "cold_sleep" => new[] { "tow_hulk", "wake_sleepers" },
            "silence_the_guns" => new[] { "break_lock", "disable_guns", "take_core" },
            _ => new[] { "safe_reactor", "tow_hulk" },
        }, jobs);
        hashes.Add(sim.StateHash());

        void Work(string job)
        {
            Assert.True(Equip(sim, site, 0, job), $"{job}: {sys.HulkJobProblem(0, site, 0, job)}");
            Do(sim, new HulkJobCommand(0, ship.Id, site, 0, job));
            Assert.True(JobOf(sim, site, 0, job).Active, job);
            Until(sim, () => sys.HulkJobDone(site, job), 200, job);
            hashes.Add(sim.StateHash());
        }
        var station = First(sim, SiteKind.Station)!.Id;
        var hull = sys.StatusOf(0)!.Hull;
        switch (mission)
        {
            case "cold_sleep":
                Assert.True(JobOf(sim, site, 0, "wake_sleepers").NeedsDock);
                Dock(sim, site, 0);
                Work("wake_sleepers");
                Assert.Equal(MissionState.Active, State(sim, mission)); // not done until they are in port
                GoTo(sim, station); // the course order undocks first
                break;
            case "silence_the_guns":
                Assert.Equal(hulk.Guns + 1, JobOf(sim, site, 0, "disable_guns").Steps);
                Work("disable_guns");
                Dock(sim, site, 0);
                Assert.Equal(hull, sys.StatusOf(0)!.Hull); // the guns are quiet: docking is safe
                Work(core);
                Assert.StartsWith("not possible any more", JobOf(sim, site, 0, core == "take_core" ? "break_lock" : "take_core").Problem);
                break;
            default:
                Assert.InRange(JobOf(sim, site, 0, "safe_reactor").TimerSeconds, 1, Rules.Job("safe_reactor")!.Timer);
                Dock(sim, site, 0);
                Work("safe_reactor");
                Work("tow_hulk"); // docked: quicker; then she is on the line and the dock is over
                Assert.NotNull(sys.TowOf(0));
                Seconds(sim, 1);
                Assert.Equal(-1, View(sim, site).DockedHulk);
                GoTo(sim, station);
                Assert.Equal(MissionState.Active, State(sim, mission));
                Do(sim, new ShipHoldCommand(0, ship.Id, "drop", "tow", 1));
                break;
        }
        Until(sim, () => State(sim, mission) == MissionState.Completed, 10, $"{mission} completes");
        for (var s = 0; s < 5; s++)
        {
            Seconds(sim, 1);
            hashes.Add(sim.StateHash());
        }
        return hashes;
    }

    [Fact]
    public void AMissionFailsWhenItsHulkIsLost()
    {
        var sim = Game("armstrong", 1701);
        var sys = sim.System!;
        var ship = Ship(sim);
        Assert.Null(sim.Missions.Enable(Campaign.ShipChoice("armstrong")!.Chain));
        Seconds(sim, 1);
        Able(sim, "engineering", 2);
        Able(sim, "tractor", 2);
        Until(sim, () => State(sim, "dead_reckoning") == MissionState.Offered, 730, "offered");
        var before = sys.Sites.Select(s => s.Id).ToList();
        Do(sim, new MissionChoiceCommand(0, "dead_reckoning", "accept"));
        Seconds(sim, 1);
        var site = sys.Sites.Single(s => !before.Contains(s.Id) && s.Kind == SiteKind.Graveyard).Id;
        Identify(sim, site);
        Do(sim, new HulkScanCommand(0, ship.Id, site, 0));
        Until(sim, () => Hulk(sim, site, 0).Lost, 90 + Rules.Job("safe_reactor")!.Timer, "the reactor fails");
        Until(sim, () => State(sim, "dead_reckoning") == MissionState.Failed, 5, "the job fails");
    }
}
