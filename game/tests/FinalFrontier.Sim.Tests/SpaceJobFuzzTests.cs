using FinalFrontier.Sim.Core;
using FinalFrontier.Sim.Math;
using FinalFrontier.Sim.Space;
using static FinalFrontier.Sim.Tests.SpaceJobs;

namespace FinalFrontier.Sim.Tests;

/// <summary>Random space-job commands (commands 40-46, debug 122) from a seeded RNG: mostly sensible ids taken from the
/// game, mixed with nonsense. Shared by CommandFuzzTests (a planet-only game: all refused) and the system-game fuzz below.</summary>
internal static class SpaceFuzz
{
    private static readonly string[] Actions = { "alongside", "restore_power", "restore_power_kit", "recover_logs", "sweep", "dock", "stop", "mine", "tow", "release", "mine", "tow", "", "fly",
        "push", "sample", "pickup", "escort", "record_outer", "record_middle", "record_inner", "record_", "record_nope", "push", "pickup", "escort", // phase 3: events
        "inspect", "decode", "answer", "decode", "answer" }; // phase 4: the hidden ship and the alien probe
    private static readonly string[] Repairs = { "patch", "fix:sensors", "fix:engines", "fix:tractor", "fix:lifesupport", "fix:life_support", "dock", "fix:", "nope" };
    private static readonly string[] HoldActions = { "sell", "drop", "jettison", "hire", "steal", "sell:1", "sell:4", "sell:x", "drop", "sell" };
    private static readonly string[] Items =
    {
        "patch_kit", "medical", "salvage:cargo_pod", "salvage:black_box", "salvage:data_core", "salvage:nope", "survivors", "survivors:science",
        "science", "engineering", "probe", "ssat", "post", "mass", "",
        "ore:duranium_ore", "ore:tritanium_ore", "ore:deuterium", "ore:nope", "tow", "tow", "cutting_gear", "escort",
    };

    private static readonly string[] HulkJobs = { "wake_sleepers", "rescue_survivors", "study_life", "safe_reactor", "pull_cells", "disable_guns", "seal_leak", "carry_cargo",
        "carry_ore", "cut_plates", "read_core", "break_lock", "take_recorder", "study_source", "tow_hulk", "tow_hulk", "nope", "", "take_core" }; // the Graveyard

    public static Command Next(DeterministicRng rng, Simulation sim)
    {
        int N(int n) => rng.NextInt(n);
        bool Chance(int pct) => N(100) < pct;
        T Pick<T>(IReadOnlyList<T> list) => list[N(list.Count)];
        var p = Chance(85) ? N(System.Math.Max(1, sim.Players.Count)) : rng.NextInt(-3, 5);
        var sys = sim.System;
        var ship = sys?.FlagshipOf(System.Math.Max(0, p));
        var shipId = ship != null && Chance(85) ? ship.Id : rng.NextInt(-2, 20);
        string? Site()
        {
            if (Chance(5)) return null;
            if (sys != null && sys.Sites.Count > 0 && Chance(85)) return Pick(sys.Sites).Id;
            return Pick(new[] { "s1", "s99", "", "x" });
        }
        IReadOnlyList<int> Crew()
        {
            if (Chance(5)) return null!;
            var n = Chance(85) ? 4 : N(7);
            return Enumerable.Range(0, n).Select(_ => Chance(90) ? N(4) : rng.NextInt(-5, 100)).ToList();
        }
        switch (N(13))
        {
            case 12: return new HulkDockCommand(p, shipId, Site()!, Chance(90) ? N(7) : rng.NextInt(-3, 99)); // the Graveyard, part 2
            case 10: return new HulkScanCommand(p, shipId, Site()!, Chance(90) ? N(7) : rng.NextInt(-3, 99)); // the Graveyard
            case 11: return new HulkJobCommand(p, shipId, Site()!, Chance(90) ? N(7) : rng.NextInt(-3, 99), Chance(4) ? null! : Pick(HulkJobs));
            case 0: return new SiteCourseCommand(p, shipId, Site()!);
            case 1: return new SiteScanCommand(p, shipId, Site()!);
            case 2: return new SiteWorkCommand(p, shipId, Site()!, Chance(5) ? null! : Pick(Actions));
            case 3: return new AwayTeamCommand(p, shipId, Site()!, Crew());
            case 4: return new AwayTeamChoiceCommand(p, Site()!, Chance(90) ? N(3) : rng.NextInt(-5, 9));
            case 5: return new ShipRepairCommand(p, shipId, Chance(5) ? null! : Pick(Repairs));
            case 6: return new ShipHoldCommand(p, shipId, Chance(3) ? null! : Pick(HoldActions), Chance(3) ? null! : Pick(Items), Chance(85) ? 1 + N(3) : rng.NextInt(-5, 2000));
            case 7:
            {
                var field = Chance(95) ? (DebugSpaceField)N(Enum.GetValues<DebugSpaceField>().Length) : (DebugSpaceField)rng.NextInt(-3, 20);
                var id = field switch
                {
                    DebugSpaceField.SpawnSite => Pick(new[] { "derelict", "known_derelict", "debris", "station", "asteroid", "nope", "comet", "lifepods", "hidden_ship", "alien_probe", "alien_probe", "graveyard", "graveyard", "graveyard" }),
                    DebugSpaceField.SpawnEvent => Pick(new[] { "rogue_asteroid", "comet", "lifepods", "stranded_ship", "anomaly", "derelict", "station", "nope" }),
                    DebugSpaceField.SystemDown => Pick(new[] { "sensors", "engines", "tractor", "lifesupport", "life_support", "nope" }),
                    DebugSpaceField.Crew or DebugSpaceField.Injure => Pick(new[] { "exploration", "engineering", "science", "defense", "nope" }),
                    DebugSpaceField.HoldItem => Pick(Items),
                    _ => Site(),
                };
                return new DebugSpaceCommand(p, p, field, id, Chance(80) ? rng.NextInt(-3, 101) : rng.NextInt(-1000, 5000));
            }
            case 8: return ship != null && sys != null ? new SetCourseCommand(p, shipId, Pick(sys.Bodies).Id) : new SiteCourseCommand(p, shipId, "s1");
            default: return new LongRangeScanCommand(p, shipId);
        }
    }
}

public class SpaceJobFuzzTests
{
    [Theory]
    [InlineData("tereshkova", 11UL)]
    [InlineData("armstrong", 12UL)]
    [InlineData(null, 13UL)]
    public void RandomSpaceCommandsNeverCrashAndStayDeterministic(string? ship, ulong seed)
    {
        var a = Run(ship, seed);
        var b = Run(ship, seed);
        Assert.Equal(a, b);
    }

    private static List<ulong> Run(string? ship, ulong seed)
    {
        var sim = Game(ship, SeedWithEveryKind(Campaign));
        if (ship != null) Assert.Null(sim.Missions.Enable(Campaign.ShipChoice(ship)!.Chain));
        // Plenty of latinum, so hires get paid for sometimes.
        sim.Players[0].Stock.Add(Campaign.Resource("latinum").Index, Fix64.FromInt(500));
        var rng = new DeterministicRng(seed);
        var hashes = new List<ulong>();
        for (var tick = 0; tick < 9000; tick++)
        {
            if (rng.NextInt(4) == 0) sim.Schedule(sim.Tick, SpaceFuzz.Next(rng, sim));
            sim.Step();
            if (tick % 300 == 0)
            {
                hashes.Add(sim.StateHash());
                Check(sim);
            }
        }
        Check(sim);
        return hashes;
    }

    private static void Check(Simulation sim)
    {
        var sys = sim.System!;
        for (var p = 0; p < sim.Players.Count; p++)
        {
            if (sys.StatusOf(p) is not { } st) continue;
            Assert.True(st.Hull >= Fix64.Zero && st.Hull <= Fix64.FromInt(100), $"hull {st.Hull}");
            Assert.All(st.Crew, c => Assert.True(c.OnDuty >= 0 && c.Injured >= 0 && c.Lost >= 0));
            Assert.All(st.Hold, l => Assert.True(l.Count > 0 && l.Containers >= 0));
            var ship = sys.FlagshipOf(p)!;
            Assert.True((ship.AtBody != null ? 1 : 0) + (ship.AtSite != null ? 1 : 0) + (ship.InFlight ? 1 : 0) == 1, "at a body, at a site or in flight");
            if (ship.AtSite != null) Assert.NotNull(sys.Site(ship.AtSite));
            if (ship.ToSite != null) Assert.NotNull(sys.Site(ship.ToSite));
            if (sys.TowOf(p) is { } tow) // phase 2: a towed site sits where its ship is (as of the last tick)
            {
                Assert.NotNull(sys.Site(tow));
                Assert.Equal(p, sys.TowerOf(tow));
            }
            foreach (var s in sys.Sites) Assert.NotNull(sys.SiteKnowledgeOf(p, s.Id).ToString());
            if (sys.EscortOf(p) is { } escort) // phase 3: an escorted ship exists, is escorted by this player alone and is still adrift
            {
                Assert.NotNull(sys.Site(escort));
                Assert.Equal(p, sys.EscorterOf(escort));
                Assert.Equal("", sys.Site(escort)!.Outcome);
            }
        }
        foreach (var s in sys.Sites) // phase 3: pods are picked up or lost, never both; a live event isn't spent for anyone by its outcome
        {
            Assert.Equal(0, s.PodsTaken & s.PodsLost);
            Assert.True(s.PodCount is >= 0 and <= 31);
            if (s.Outcome.Length > 0) Assert.True(s.ExpireTick >= 0, $"{s.Id} ended without leaving");
        }
        Assert.True(sys.LiveEvents() <= sys.Sites.Count);
        foreach (var s in sys.Sites) // phase 4: a hidden ship is never known before its fixes are in; a probe follows a real player
        {
            if (s.Kind == SiteKind.HiddenShip)
                for (var p = 0; p < sim.Players.Count; p++)
                {
                    var (fixes, need) = sys.HiddenFixes(p, s.Id);
                    Assert.True(fixes <= need, "no more fixes than it takes");
                    if (sys.SiteKnowledgeOf(p, s.Id) == SiteKnowledge.Unknown) Assert.NotNull(sys.HiddenSearchArea(p, s.Id));
                }
            if (s.Kind == SiteKind.AlienProbe) Assert.True(s.Follow >= -1 && s.Follow < sim.Players.Count);
            else Assert.Equal(-1, s.Follow);
        }
        foreach (var s in sys.Sites.Where(s => s.Kind == SiteKind.Graveyard)) // the Graveyard: fields keep their hulks; what a player sees stays in range
            for (var p = 0; p < sim.Players.Count; p++)
            {
                if (sys.GraveyardOf(p, s.Id) is not { } field)
                {
                    Assert.True(sys.SiteKnowledgeOf(p, s.Id) < SiteKnowledge.Identified);
                    continue;
                }
                Assert.InRange(field.Hulks.Count, 1, 12);
                Assert.InRange(field.LogPieces, 0, field.Hulks.Count);
                Assert.Equal(field.StoryKnown, field.StoryText.Length > 0);
                Assert.All(field.Hulks, h => Assert.True(h.ScanPercent is >= 0f and <= 100f && h.Readings.Count == 10 && (h.Jobs.Count == 0 || (h.ScanPercent >= 100f && !h.Lost && !h.Towed))));
                Assert.True(field.Hulks.Count(h => h.Scanning) <= 1, "one hulk at a time");
                Assert.True(field.Hulks.Sum(h => h.Jobs.Count(j => j.Active)) <= 1, "one job at a time");
                // Part 2: one hulk docked or docking; steps and spots in range; a dock job only runs docked.
                Assert.True(field.Hulks.Count(h => h.Docked || h.DockProgress >= 0f) <= 1, "one dock at a time");
                Assert.Equal(field.Hulks.FirstOrDefault(h => h.Docked || h.DockProgress >= 0f)?.Index ?? -1, field.DockedHulk);
                foreach (var h in field.Hulks)
                {
                    Assert.True(h.DockProgress is -1f or (>= 0f and <= 1f) && !(h.Docked && h.DockProgress >= 0f) && (!h.Undocking || h.DockProgress >= 0f));
                    Assert.True(!(h.Docked || h.DockProgress >= 0f) || (h.Band != HulkBand.Wreckage && !h.Lost && !h.Towed), "docked only with a hulk that is there");
                    Assert.Equal(h.Guns, h.GunSpots.Count);
                    Assert.All(h.Jobs, j => Assert.True(j.Steps is >= 1 and <= 8 && j.StepsDone >= 0 && j.StepsDone <= j.Steps && j.Spots.Count == j.Steps && j.Kind.Length > 0
                        && (!j.Active || !j.NeedsDock || h.Docked) && (!j.Done || j.StepsDone == j.Steps)));
                    Assert.All(h.Jobs.SelectMany(j => j.Spots).Concat(h.GunSpots), s => Assert.True(System.Math.Abs(s.X) <= 0.9f && System.Math.Abs(s.Y) <= 0.9f && System.Math.Abs(s.Z) <= 0.9f));
                }
            }
        Assert.Equal(sys.Sites.Count, sys.Sites.Select(s => s.Id).Distinct().Count());
        Assert.All(sim.Players, pl => Assert.All(Enumerable.Range(0, pl.Stock.Count), r => Assert.True(pl.Stock[r] >= Fix64.Zero)));
    }
}
