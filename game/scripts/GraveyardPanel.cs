using System;
using System.Collections.Generic;
using System.Text;
using FinalFrontier.Sim.Data;
using FinalFrontier.Sim.Space;
using Godot;

namespace FinalFrontier;

/// <summary>
/// The Graveyard readout (docs/graveyard-contract.md "VIEW", design page docs/mockups/derelict-field), in the helm's look
/// like the away-team panel: docked on the right of the open viewscreen while the flagship holds at an identified
/// derelict field, not modal. Top: the field's title, the hulks least to most damage as pills (band and hull percent, a
/// grey "?" until the structure reading is in; SCANNED / LOST / TOWED), the picked hulk's name and origin, the SCAN /
/// CONTINUE THE SCAN / STOP THE SCAN button (greyed with the sim's HulkScanProblem as its tooltip) and the scan bar.
/// Below, scrolling: the ten readings (coloured name, text, level bar; "no reading" until known), the jobs of a fully
/// scanned hulk (title, text, OPEN with what it needs or CANNOT with the sim's reason, START / CALL OFF, a progress bar,
/// the timer, the reward), the ship's capability levels, the log pieces line or the story card. Rebuilt only when what
/// it shows changes (checked when the driver hands in a new view, at most once a sim tick); the scan percent, job
/// progress and timers are read every frame.
/// </summary>
public partial class GraveyardPanel : Control
{
    public event Action<int>? HulkPicked;

    /// <summary>The scan button: scan the picked hulk, or stop its scan.</summary>
    public event Action? ScanPressed;

    /// <summary>Part 2: the DOCK / UNDOCK button of the picked hulk.</summary>
    public event Action? DockPressed;

    /// <summary>A job's START / CALL OFF (job id).</summary>
    public event Action<string>? JobPressed;

    public event Action? Closed;

    public static readonly Color Pink = Color.FromHtml("#e88ad8"), Amber = Color.FromHtml("#f5c04a");
    private static readonly Color Black = new(0, 0, 0), Grey = new(0.55f, 0.57f, 0.62f);

    private static readonly string[] ReadingNames = { "Structure", "Radiation", "Signals", "Energy", "Weapons", "Air", "Cargo", "Life signs", "Data", "Unknown" };

    private static readonly Color[] ReadingColours =
    {
        HelmScreen.Peach, HelmScreen.Lavender, HelmScreen.Sky, Amber, HelmScreen.Red, HelmScreen.Cyan, HelmScreen.Rust, HelmScreen.Green, HelmScreen.Ink, Pink,
    };

    public static string ReadingName(ScanReading r) => ReadingNames[Math.Clamp((int)r, 0, ReadingNames.Length - 1)];
    public static Color ReadingColour(ScanReading r) => ReadingColours[Math.Clamp((int)r, 0, ReadingColours.Length - 1)];

    public static Color PassColour(ScanPass p) => p switch { ScanPass.Surface => OrbitView.BeamSurface, ScanPass.Deep => OrbitView.BeamDeep, _ => OrbitView.BeamFocus };
    public static string PassName(ScanPass p) => p switch { ScanPass.Surface => "SURFACE SWEEP", ScanPass.Deep => "DEEP SWEEP", _ => "FOCUS BEAM" };

    public static Color BandColour(HulkBand b) => b switch
    {
        HulkBand.Scarred => HelmScreen.Green,
        HulkBand.Holed => Amber,
        HulkBand.Gutted => HelmScreen.Peach,
        HulkBand.Broken => HelmScreen.Rust,
        _ => HelmScreen.Red,
    };

    private PanelContainer? _panel;
    private ScrollContainer? _scroll;
    private GraveyardView? _view;
    private GraveyardRules? _rules;
    private int _picked;
    private string? _scanProblem, _dockProblem;
    private string _key = "";
    private Label? _dockText;
    private CivMeter? _dockMeter;
    private int _dockShown = int.MinValue;
    private Vector2 _builtFor;
    private Rect2 _area;
    private float _s = 1f;
    private Label? _scanText;
    private CivMeter? _scanMeter;
    private int _scanShown = -1;
    private readonly List<(int Index, CivMeter? Meter, Label? Timer)> _jobRows = new();
    private readonly List<int> _jobShown = new();

    public override void _Ready()
    {
        MouseFilter = MouseFilterEnum.Ignore;
        SetAnchorsAndOffsetsPreset(LayoutPreset.FullRect);
        Visible = false;
    }

    public bool IsOverUi(Vector2 mouse) => Visible && _panel != null && _panel.GetGlobalRect().HasPoint(mouse);

    /// <summary>The panel's width on screen (0 while hidden): the site view moves left by half of it.</summary>
    public float WidthShown => Visible && _panel != null ? Width : 0f;

    // a panel just rebuilt has no size yet: its minimum width is the width it will get
    private float Width => Mathf.Max(_panel!.Size.X, _panel.CustomMinimumSize.X);

    /// <summary>Every frame: the field (null hides the panel), the picked hulk's index, why its scan can't start (the
    /// sim's HulkScanProblem), why it can't be docked with or undocked from (HulkDockProblem), the job rules (for what a
    /// job needs) and the open viewscreen in viewport pixels.</summary>
    public void Show(GraveyardView? view, int picked, string? scanProblem, string? dockProblem, GraveyardRules? rules, Rect2 area)
    {
        if (view == null || view.Hulks.Count == 0)
        {
            if (Visible) Visible = false;
            _view = null;
            return;
        }
        Visible = true;
        var screen = GetViewportRect().Size;
        if (area.Size.X < 200 || area.Size.Y < 160) area = new Rect2(Vector2.Zero, screen);
        picked = Math.Clamp(picked, 0, view.Hulks.Count - 1);
        var changed = !ReferenceEquals(view, _view) || picked != _picked || scanProblem != _scanProblem || dockProblem != _dockProblem;
        _view = view;
        _picked = picked;
        _scanProblem = scanProblem;
        _dockProblem = dockProblem;
        _rules = rules;
        if (changed || screen != _builtFor || area != _area || _panel == null)
        {
            var key = KeyOf(view, picked, scanProblem, dockProblem);
            if (key != _key || screen != _builtFor || area != _area || _panel == null)
            {
                _key = key;
                _builtFor = screen;
                _area = area;
                Rebuild(screen);
            }
        }
        if (_panel != null)
            _panel.Position = new Vector2(Mathf.Max(4f, area.End.X - Width - P(8)), area.Position.Y + P(8));
        Tick(view.Hulks[picked]);
    }

    /// <summary>Everything the panel shows that does not move every tick.</summary>
    private static string KeyOf(GraveyardView v, int picked, string? scanProblem, string? dockProblem)
    {
        var sb = new StringBuilder(256);
        sb.Append(v.SiteId).Append('|').Append(v.Title).Append('|').Append(picked).Append('|').Append(scanProblem).Append('|').Append(dockProblem).Append('|')
            .Append(v.LogPieces).Append('/').Append(v.LogPiecesNeeded).Append(v.StoryKnown ? v.StoryText : "").Append('|');
        foreach (var c in GraveyardRules.Capabilities) sb.Append(v.Capabilities.TryGetValue(c, out var level) ? level : 0).Append(',');
        foreach (var h in v.Hulks)
            sb.Append('|').Append(h.Name).Append(h.BandKnown ? (int)h.Band * 1000 + h.HullPercent : -1).Append(h.Lost ? 'L' : h.Towed ? 'T' : h.Scanning ? 'S' : h.ScanPercent >= 100f ? 'D' : '-')
                .Append(h.Docked ? 'K' : h.DockProgress < 0f ? '-' : h.Undocking ? 'U' : 'I');
        var p = v.Hulks[picked];
        sb.Append('#').Append(p.Origin).Append(p.ActivePass is { } pass ? (int)pass : -1).Append(p.ScanPercent > 0f ? '+' : '0');
        foreach (var r in p.Readings) sb.Append(r.Known ? r.Text : "?").Append(r.Level).Append(';');
        foreach (var j in p.Jobs)
            sb.Append('#').Append(j.Id).Append(j.Open ? 'O' : 'x').Append(j.Active ? 'A' : '-').Append(j.Done ? 'D' : '-').Append(j.Problem).Append(j.Seconds).Append(j.Reward)
                .Append(j.TimerSeconds < 0 ? 'n' : j.TimerSeconds == 0 ? 'z' : 't').Append(j.NeedsDock ? 'k' : '-').Append(j.Steps).Append('/').Append(j.Active ? 0 : j.StepsDone);
        return sb.ToString();
    }

    private int P(float v) => Mathf.Max(1, Mathf.RoundToInt(v * _s));
    private int F(float v) => Mathf.Max(8, Mathf.RoundToInt(v * _s));

    private static string Clock(int seconds) => $"{Math.Max(0, seconds) / 60}:{Math.Max(0, seconds) % 60:00}";

    /// <summary>Every frame: the scan percent, each job's progress and timer (text only when the number changed).</summary>
    private void Tick(HulkView h)
    {
        var scan = Mathf.RoundToInt(h.ScanPercent * 10f);
        if (scan != _scanShown)
        {
            _scanShown = scan;
            if (_scanMeter != null) _scanMeter.Fraction = h.ScanPercent / 100f;
            if (_scanText != null)
                _scanText.Text = h.Lost ? "LOST" : h.Towed ? "TOWED AWAY" : h.ScanPercent >= 100f ? "SCAN 100 % · COMPLETE" : $"SCAN {Mathf.FloorToInt(h.ScanPercent)} %";
        }
        var dock = h.Docked ? -2 : h.DockProgress < 0f ? -1 : Mathf.RoundToInt(h.DockProgress * 200f);
        if (dock != _dockShown)
        {
            _dockShown = dock;
            if (_dockMeter != null) _dockMeter.Fraction = h.DockProgress;
            if (_dockText != null)
                _dockText.Text = h.Docked ? "DOCKED · LOCKED ON" : h.DockProgress < 0f ? "" : $"{(h.Undocking ? "UNDOCKING" : "DOCKING")} {Mathf.FloorToInt(h.DockProgress * 100f)} %";
        }
        for (var i = 0; i < _jobRows.Count; i++)
        {
            var (index, meter, timer) = _jobRows[i];
            if (index >= h.Jobs.Count) continue;
            var job = h.Jobs[index];
            var stamp = Mathf.RoundToInt(job.Progress * 500f) * 100000 + job.TimerSeconds + 1;
            if (stamp == _jobShown[i]) continue;
            _jobShown[i] = stamp;
            if (meter != null) meter.Fraction = job.Progress;
            if (timer != null)
                timer.Text = job.Active ? $"WORKING · {(job.Steps > 1 ? $"STEP {Math.Min(job.StepsDone + 1, job.Steps)} OF {job.Steps} · " : "")}{Mathf.CeilToInt((1f - job.Progress) * job.Seconds)} S LEFT{(job.TimerSeconds > 0 ? $" · TIMER {Clock(job.TimerSeconds)}" : "")}"
                    : job.TimerSeconds > 0 ? $"TIME LEFT {Clock(job.TimerSeconds)}" : "TOO LATE";
        }
    }

    private void Rebuild(Vector2 screen)
    {
        var keep = _scroll?.ScrollVertical ?? 0;
        _panel?.QueueFree();
        _panel = null;
        _scroll = null;
        _scanText = null;
        _scanMeter = null;
        _scanShown = -1;
        _dockText = null;
        _dockMeter = null;
        _dockShown = int.MinValue;
        _jobRows.Clear();
        _jobShown.Clear();
        if (_view is not { } v) return;
        var h = v.Hulks[_picked];
        _s = HudKit.ScaleFor(screen);
        var width = Mathf.Min(P(400), _area.Size.X * 0.6f);
        var height = _area.Size.Y - P(16);

        var style = new StyleBoxFlat { BgColor = new Color(0, 0, 0, 0.9f), BorderColor = HelmScreen.Rust };
        style.SetBorderWidthAll(1);
        style.BorderWidthLeft = P(5);
        style.ContentMarginLeft = P(10);
        style.ContentMarginRight = P(10);
        style.ContentMarginTop = P(8);
        style.ContentMarginBottom = P(8);
        _panel = new PanelContainer { MouseFilter = MouseFilterEnum.Stop, CustomMinimumSize = new Vector2(width, 0) };
        _panel.AddThemeStyleboxOverride("panel", style);
        AddChild(_panel);
        var root = new VBoxContainer { MouseFilter = MouseFilterEnum.Ignore };
        root.AddThemeConstantOverride("separation", P(5));
        _panel.AddChild(root);

        // ---- the field and its hulks
        var head = new HBoxContainer { MouseFilter = MouseFilterEnum.Ignore };
        head.AddThemeConstantOverride("separation", P(6));
        var bar = Bar(HelmScreen.Rust, $"{v.Title.ToUpperInvariant()} · {v.Hulks.Count} {(v.Hulks.Count == 1 ? "HULK" : "HULKS")}", F(16));
        bar.SizeFlagsHorizontal = SizeFlags.ExpandFill;
        head.AddChild(bar);
        var close = Pill("×", HelmScreen.Lavender, true, () => Closed?.Invoke(), "Close (Esc); G opens it again");
        Sfx.Tag(close, "back");
        head.AddChild(close);
        root.AddChild(head);

        var list = new GridContainer { Columns = 3, MouseFilter = MouseFilterEnum.Ignore };
        list.AddThemeConstantOverride("h_separation", P(4));
        list.AddThemeConstantOverride("v_separation", P(4));
        for (var i = 0; i < v.Hulks.Count; i++)
        {
            var x = v.Hulks[i];
            var index = i;
            var state = x.Lost ? "LOST" : x.Towed ? "TOWED" : x.BandKnown ? $"{x.Band.ToString().ToUpperInvariant()} {x.HullPercent}%" : "?";
            if (x is { Lost: false, Towed: false } && x.ScanPercent >= 100f) state += " ✓";
            if (x.Docked) state = x.BandKnown ? $"DOCKED {x.HullPercent}%" : "DOCKED"; // the band still shows as the pill's colour
            var colour = x.Lost || x.Towed || !x.BandKnown ? Grey : BandColour(x.Band);
            var pill = Pill($"{(i == _picked ? "▸ " : "")}{x.Name} · {state}", i == _picked ? HelmScreen.Ink : colour, false, () => HulkPicked?.Invoke(index),
                $"{x.Name}: {(x.BandKnown ? $"{x.Band}, hull {x.HullPercent}%" : "not scanned yet")}{(x.Scanning ? " · scanning" : "")}{(x.Docked ? " · we are docked with her" : "")} (key {i + 1})");
            pill.SizeFlagsHorizontal = SizeFlags.ExpandFill;
            pill.ClipText = true;
            list.AddChild(pill);
        }
        root.AddChild(list);

        // ---- the picked hulk and its scan
        root.AddChild(Text(h.Docked ? $"HULK {h.Name} · DOCKED" : $"HULK {h.Name}", F(17), h.Docked ? HelmScreen.Green : HelmScreen.Ink, true));
        var origin = Text(h.Lost ? "Lost with everything aboard." : h.Towed ? "Towed away: a derelict of its own on the plot now." : h.Origin.Length > 0 ? h.Origin : "Not scanned yet. A grey contact.",
            F(13), h.Origin.Length > 0 && !h.Lost ? HelmScreen.Lavender : Grey);
        origin.AutowrapMode = TextServer.AutowrapMode.WordSmart;
        root.AddChild(origin);

        var scanRow = new HBoxContainer { MouseFilter = MouseFilterEnum.Ignore };
        scanRow.AddThemeConstantOverride("separation", P(8));
        var done = h.ScanPercent >= 100f;
        var label = h.Scanning ? "STOP THE SCAN" : done ? "SCAN COMPLETE" : h.ScanPercent > 0f ? "CONTINUE THE SCAN" : "SCAN THIS HULK";
        var scan = Pill(label, h.Scanning ? HelmScreen.Peach : HelmScreen.Cyan, _scanProblem != null, () => ScanPressed?.Invoke(),
            _scanProblem ?? (h.Scanning ? "Stop the scan: the progress is kept (S)" : "Three passes: surface sweep, deep sweep, focus beam. Stay at the field (S)"));
        Sfx.Tag(scan, "none"); // the driver plays confirm or the refusal
        scanRow.AddChild(scan);
        _scanText = Text("", F(13), h.ActivePass is { } pass ? PassColour(pass) : HelmScreen.Ink, true);
        scanRow.AddChild(_scanText);
        if (h.ActivePass is { } running) scanRow.AddChild(Text(PassName(running), F(12), PassColour(running), true));
        root.AddChild(scanRow);
        _scanMeter = new CivMeter { Colour = h.ActivePass is { } p2 ? PassColour(p2) : HelmScreen.Cyan, Marks = new[] { 0.3f, 0.7f }, CustomMinimumSize = new Vector2(0, P(6)) };
        root.AddChild(_scanMeter);

        // ---- part 2: dock with her / undock, and how far along that is
        var dockRow = new HBoxContainer { MouseFilter = MouseFilterEnum.Ignore };
        dockRow.AddThemeConstantOverride("separation", P(8));
        var moving = h.DockProgress >= 0f;
        var dock = Pill(h.Docked ? "UNDOCK" : moving ? (h.Undocking ? "UNDOCKING" : "BREAK OFF") : "DOCK", h.Docked || moving ? HelmScreen.Peach : HelmScreen.Sky, _dockProblem != null, () => DockPressed?.Invoke(),
            _dockProblem ?? (h.Docked ? "Undock from her (K)" : moving ? "Break the docking off: the ship backs away (K)"
                : "Dock: the tractor holds her steady, the ship comes alongside and locks on. Dock jobs need it; her other jobs run faster (K)"));
        Sfx.Tag(dock, "none"); // the driver plays confirm or the refusal
        dockRow.AddChild(dock);
        _dockText = Text("", F(13), h.Docked ? HelmScreen.Green : Amber, true);
        dockRow.AddChild(_dockText);
        root.AddChild(dockRow);
        if (moving)
        {
            _dockMeter = new CivMeter { Colour = Amber, Marks = new[] { 0.25f, 0.8f }, CustomMinimumSize = new Vector2(0, P(6)) }; // tumble stopped, alongside, then the tube
            root.AddChild(_dockMeter);
        }

        // ---- the rest scrolls
        _scroll = new ScrollContainer
        {
            HorizontalScrollMode = ScrollContainer.ScrollMode.Disabled,
            CustomMinimumSize = new Vector2(0, Mathf.Max(P(120), height - P(190) - P(30) * ((v.Hulks.Count + 2) / 3))),
            MouseFilter = MouseFilterEnum.Pass,
        };
        var body = new VBoxContainer { MouseFilter = MouseFilterEnum.Pass, SizeFlagsHorizontal = SizeFlags.ExpandFill };
        body.AddThemeConstantOverride("separation", P(5));
        _scroll.AddChild(body);
        root.AddChild(_scroll);
        _scroll.SetDeferred(ScrollContainer.PropertyName.ScrollVertical, keep); // once the new body has its size

        var grid = new GridContainer { Columns = 3, MouseFilter = MouseFilterEnum.Ignore, SizeFlagsHorizontal = SizeFlags.ExpandFill };
        grid.AddThemeConstantOverride("h_separation", P(8));
        grid.AddThemeConstantOverride("v_separation", P(3));
        var next = true; // the first reading not known yet is the one being read
        foreach (var r in h.Readings)
        {
            var colour = ReadingColour(r.Kind);
            var name = Text(ReadingName(r.Kind).ToUpperInvariant(), F(13), r.Known ? colour : Grey, true);
            name.CustomMinimumSize = new Vector2(P(78), 0);
            grid.AddChild(name);
            var text = Text(r.Known ? r.Text : h.Scanning && next ? "reading…" : "no reading", F(13), r.Known ? HelmScreen.Ink : Grey);
            text.AutowrapMode = TextServer.AutowrapMode.WordSmart;
            text.SizeFlagsHorizontal = SizeFlags.ExpandFill;
            text.CustomMinimumSize = new Vector2(P(150), 0);
            grid.AddChild(text);
            grid.AddChild(new CivMeter { Colour = colour, Fraction = r.Known ? r.Level / 100f : 0f, CustomMinimumSize = new Vector2(P(54), P(6)), SizeFlagsVertical = SizeFlags.ShrinkCenter });
            if (!r.Known) next = false;
        }
        body.AddChild(grid);

        // ---- jobs
        body.AddChild(Bar(HelmScreen.Lavender, done ? "JOBS FOR THIS SHIP" : "JOBS THIS SCAN OPENS", F(13)));
        if (h.Lost || h.Towed) body.AddChild(Text(h.Lost ? "Nothing left to do here." : "She is in tow: drop her at a station or your colony.", F(13), Grey));
        else if (!done) body.AddChild(Text("Finish the scan to see the jobs.", F(13), Grey));
        else if (h.Jobs.Count == 0) body.AddChild(Text("The readings offer no job on this hulk.", F(13), Grey));
        for (var i = 0; i < h.Jobs.Count; i++) AddJob(body, h.Jobs[i], i);

        // ---- the ship, the log pieces, the story
        var caps = new StringBuilder();
        foreach (var c in GraveyardRules.Capabilities)
            caps.Append(caps.Length > 0 ? " · " : "").Append(c == "hold" ? "HOLD ROOM" : c.ToUpperInvariant()).Append(' ').Append(v.Capabilities.TryGetValue(c, out var level) ? level : 0);
        var ship = Text("THIS SHIP: " + caps, F(12), HelmScreen.Sky);
        ship.AutowrapMode = TextServer.AutowrapMode.WordSmart;
        body.AddChild(ship);
        if (v.StoryKnown)
        {
            body.AddChild(Bar(HelmScreen.Green, "WHAT HAPPENED HERE", F(13)));
            var story = Text(v.StoryText, F(13), HelmScreen.Ink);
            story.AutowrapMode = TextServer.AutowrapMode.WordSmart;
            body.AddChild(story);
        }
        else
        {
            var pieces = Text($"LOG PIECES {v.LogPieces} / {v.LogPiecesNeeded} · read the data cores and recorders to learn what happened here.", F(13), HelmScreen.Lavender);
            pieces.AutowrapMode = TextServer.AutowrapMode.WordSmart;
            body.AddChild(pieces);
        }
    }

    private void AddJob(VBoxContainer body, HulkJobView job, int index)
    {
        var colour = job.Done ? HelmScreen.Green : job.Open ? HelmScreen.Cyan : HelmScreen.Red;
        var style = new StyleBoxFlat { BgColor = new Color(0.07f, 0.08f, 0.11f), BorderColor = colour, BorderWidthLeft = P(3) };
        style.ContentMarginLeft = P(8);
        style.ContentMarginRight = P(6);
        style.ContentMarginTop = P(4);
        style.ContentMarginBottom = P(5);
        var card = new PanelContainer { MouseFilter = MouseFilterEnum.Pass };
        card.AddThemeStyleboxOverride("panel", style);
        var col = new VBoxContainer { MouseFilter = MouseFilterEnum.Ignore };
        col.AddThemeConstantOverride("separation", P(2));
        card.AddChild(col);
        body.AddChild(card);

        var top = new HBoxContainer { MouseFilter = MouseFilterEnum.Ignore };
        top.AddThemeConstantOverride("separation", P(6));
        var title = Text(job.Title.ToUpperInvariant(), F(14), HelmScreen.Ink, true);
        title.SizeFlagsHorizontal = SizeFlags.ExpandFill;
        title.ClipText = true;
        top.AddChild(title);
        if (job.NeedsDock && !job.Done) top.AddChild(Text("DOCK JOB", F(11), HelmScreen.Sky, true)); // a small tag: it is done docked
        if (!job.Done)
        {
            var id = job.Id;
            var button = Pill(job.Active ? "CALL OFF" : "START", job.Active ? HelmScreen.Peach : HelmScreen.Cyan, !job.Open, () => JobPressed?.Invoke(id),
                job.Problem ?? (job.Active ? job.Kind == "guns" ? "Call the job off: the mounts already burnt out stay dead" : "Call the job off: its progress is lost" : $"Start: {job.Seconds} s of work at the field"));
            Sfx.Tag(button, "none");
            top.AddChild(button);
        }
        col.AddChild(top);
        var text = Text(job.Text, F(12), Grey);
        text.AutowrapMode = TextServer.AutowrapMode.WordSmart;
        col.AddChild(text);
        var line = job.Done ? $"DONE ✓{(job.Reward.Length > 0 ? $" · {job.Reward}" : "")}"
            : job.Open ? $"OPEN{NeedsText(job.Id)} · {job.Seconds} S{(job.Steps > 1 ? $" · {job.Steps} STEPS{(job.StepsDone > 0 && !job.Active ? $" ({job.StepsDone} DONE)" : "")}" : "")}{(job.Reward.Length > 0 ? $" · {job.Reward}" : "")}"
            : $"CANNOT: {job.Problem ?? "not now"}";
        var need = Text(line, F(12), colour, true);
        need.AutowrapMode = TextServer.AutowrapMode.WordSmart;
        col.AddChild(need);
        if (job.Done) return;
        CivMeter? meter = null;
        Label? timer = null;
        if (job.Active || job.Progress > 0f) // a guns job that was called off keeps its burnt mounts
        {
            var marks = new float[Math.Max(0, job.Steps - 1)]; // a tick where each step ends
            for (var i = 0; i < marks.Length; i++) marks[i] = (i + 1f) / job.Steps;
            meter = new CivMeter { Colour = job.Active ? HelmScreen.Cyan : Grey, Marks = marks, CustomMinimumSize = new Vector2(0, P(6)) };
            col.AddChild(meter);
        }
        if (job.Active || job.TimerSeconds >= 0)
        {
            timer = Text("", F(12), job.TimerSeconds >= 0 ? Amber : HelmScreen.Cyan, true);
            col.AddChild(timer);
        }
        if (meter == null && timer == null) return;
        _jobRows.Add((index, meter, timer));
        _jobShown.Add(int.MinValue);
    }

    /// <summary>" · Engineering 2, Hold room" from the job's rule (the hold room it takes is the sim's to work out).</summary>
    private string NeedsText(string jobId)
    {
        if (_rules?.Job(jobId) is not { Needs.Count: > 0 } def) return "";
        var sb = new StringBuilder(" · NEEDS ");
        for (var i = 0; i < def.Needs.Count; i++)
        {
            var id = def.Needs[i].Id;
            sb.Append(i > 0 ? ", " : "").Append(id == "hold" ? "HOLD ROOM" : id.ToUpperInvariant()).Append(' ').Append(def.Needs[i].Weight);
        }
        return sb.ToString();
    }

    // ------------------------------------------------------------------ bits (the away-team panel's look)

    private Label Text(string text, int size, Color colour, bool bold = false)
    {
        var label = new Label { Text = text.Replace("\r", ""), MouseFilter = MouseFilterEnum.Ignore, VerticalAlignment = VerticalAlignment.Center };
        label.AddThemeFontSizeOverride("font_size", size);
        label.AddThemeColorOverride("font_color", colour);
        label.AddThemeFontOverride("font", HudKit.Condensed(bold));
        return label;
    }

    private PanelContainer Bar(Color colour, string text, int size)
    {
        var style = new StyleBoxFlat { BgColor = colour, ContentMarginLeft = P(8), ContentMarginRight = P(8), ContentMarginTop = P(2), ContentMarginBottom = P(2) };
        var bar = new PanelContainer { MouseFilter = MouseFilterEnum.Ignore };
        bar.AddThemeStyleboxOverride("panel", style);
        var label = Text(text, size, Black, true);
        label.ClipText = true;
        bar.AddChild(label);
        return bar;
    }

    private HelmPill Pill(string text, Color colour, bool greyed, Action onPressed, string tip = "")
    {
        var pill = new HelmPill { TooltipText = tip };
        pill.AddThemeFontOverride("font", HudKit.Condensed(true));
        pill.AddThemeFontSizeOverride("font_size", F(13));
        pill.Set(text, colour, greyed, P(9), P(9), P(8), P(3));
        pill.Pressed += onPressed;
        return pill;
    }
}
