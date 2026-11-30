using FinalFrontier.Sim.Space;
using Godot;

namespace FinalFrontier;

// The Graveyard, view side (docs/graveyard-contract.md "VIEW"; render-only, commands only through SpaceOrders after the
// sim's own problem check). While the flagship holds at an identified derelict field: the field's view is read from the
// sim once per sim tick (GraveyardOf builds new lists; its scan percent, job progress and timers move every tick without
// a Version change) and handed to the orbit view (the hulks, beams and pins: OrbitView.Graveyard.cs) and to the readout
// (GraveyardPanel) every frame. The readout shows on the globe displays; Esc or × closes it, G (or HULKS on the rail)
// opens it again; 1–6 pick a hulk, S scans the picked hulk or stops its scan. Event lines + a ping for each new reading;
// a chime when a job finishes or the story is known and an alert when a hulk is lost (the sim's ship log writes those
// lines, PlanetDriver.Sites.cs shows them).
public partial class PlanetDriver
{
    private GraveyardPanel _yardPanel = null!;
    private GraveyardView? _yardView;
    private string? _yardSite;
    private long _yardTick = -1;
    private int _yardVersion = -1;
    private int _yardPick;
    private bool _yardClosed;
    private bool _yardBaseline;
    private readonly int[] _yardKnown = new int[8], _yardDone = new int[8];
    private readonly bool[] _yardLost = new bool[8];
    private bool _yardStory;
    private string? _yardScanProblem;
    private int _yardProblemPick = -1;

    private void SetupGraveyard(CanvasLayer layer)
    {
        _yardPanel = new GraveyardPanel { Name = "GraveyardPanel" };
        layer.AddChild(_yardPanel);
        _yardPanel.HulkPicked += i => _yardPick = i;
        _yardPanel.ScanPressed += OrderHulkScan;
        _yardPanel.JobPressed += OrderHulkJob;
        _yardPanel.Closed += () => _yardClosed = true;
    }

    /// <summary>The field the flagship holds at, when the readout can show (the globe displays in orbit).</summary>
    private bool YardShowing => _yardView != null && _inOrbit && _orbit.SiteShown == _yardSite;

    /// <summary>Every frame from UpdateSpace.</summary>
    private void UpdateGraveyard(StarSystemState? sys)
    {
        var siteId = sys == null ? null : _system.FlagshipSite;
        if (siteId == null || sys!.Site(siteId) is not { Kind: SiteKind.Graveyard })
        {
            _yardView = null;
            _yardSite = null;
        }
        else if (siteId != _yardSite || _sim.Tick != _yardTick || sys.Version != _yardVersion)
        {
            if (siteId != _yardSite)
            {
                _yardPick = 0;
                _yardClosed = false;
                _yardBaseline = false;
            }
            _yardSite = siteId;
            _yardTick = _sim.Tick;
            _yardVersion = sys.Version;
            _yardView = sys.GraveyardOf(LocalPlayer, siteId); // null until the site scan has identified the field
            if (_yardView != null) GraveyardEvents(_yardView);
            _yardProblemPick = -1;
        }
        if (_yardView != null)
        {
            _yardPick = System.Math.Clamp(_yardPick, 0, System.Math.Max(0, _yardView.Hulks.Count - 1));
            if (_yardPick != _yardProblemPick) // with each new view, and when the pick changes: the sim's text is built anew each call
            {
                _yardProblemPick = _yardPick;
                _yardScanProblem = sys!.HulkScanProblem(LocalPlayer, _yardSite!, _yardPick);
            }
        }

        var show = YardShowing && !_yardClosed && !_dossier.IsOpen && !_statusScreen.IsOpen;
        _yardPanel.Show(show ? _yardView : null, _yardPick, _yardScanProblem, _data.Graveyard, _helm.OpenRect);
        _orbit.SetGraveyard(_yardView, _yardPick, _yardPanel.WidthShown);
    }

    /// <summary>What changed since the last look at this field: new readings (a line each and a ping), a job done, a hulk
    /// lost, the story (sounds: the ship log has the lines). Nothing is said for what was already so on arrival.</summary>
    private void GraveyardEvents(GraveyardView view)
    {
        var say = _yardBaseline;
        _yardBaseline = true;
        var ping = false;
        for (var i = 0; i < view.Hulks.Count && i < _yardKnown.Length; i++)
        {
            var h = view.Hulks[i];
            var known = 0;
            while (known < h.Readings.Count && h.Readings[known].Known) known++;
            var done = 0;
            for (var j = 0; j < h.Jobs.Count; j++)
                if (h.Jobs[j].Done) done++;
            if (say)
            {
                if (known - _yardKnown[i] > 3) _hud.PushEvent($"{h.Name}: {known - _yardKnown[i]} new readings", HelmScreen.Cyan);
                else
                    for (var r = _yardKnown[i]; r < known; r++)
                        _hud.PushEvent($"{h.Name} · {GraveyardPanel.ReadingName(h.Readings[r].Kind)}: {h.Readings[r].Text}", GraveyardPanel.ReadingColour(h.Readings[r].Kind));
                ping |= known > _yardKnown[i];
                if (done > _yardDone[i]) Sfx.Ui("tutorial_done", -4f);
                if (h.Lost && !_yardLost[i]) Sfx.Ui("error", -2f, 0.8f);
            }
            _yardKnown[i] = known;
            _yardDone[i] = done;
            _yardLost[i] = h.Lost;
        }
        if (ping) Sfx.Ui("click", -2f, 1.9f); // a short high blip: the sensor ping
        if (say && view.StoryKnown && !_yardStory) Sfx.Ui("tutorial_done", -2f, 0.9f);
        _yardStory = view.StoryKnown;
    }

    private void OrderHulkScan()
    {
        if (_yardView is not { } view || _yardSite == null || Flagship is not { } f || _yardPick >= view.Hulks.Count) return;
        var hulk = view.Hulks[_yardPick];
        var why = SpaceOrders.HulkScan(_sim, LocalPlayer, f.Id, _yardSite, _yardPick, _sim.Tick + InputDelayTicks);
        if (why != null)
        {
            _hud.PushEvent($"Can't do that: {why}", Warn);
            return;
        }
        Sfx.Ui("confirm");
        _hud.PushEvent(hulk.Scanning ? $"Scan of {hulk.Name} stopped: the progress is kept" : $"Scanning {hulk.Name}: stay at the field", HelmScreen.Cyan);
    }

    private void OrderHulkJob(string jobId)
    {
        if (_yardView is not { } view || _yardSite == null || Flagship is not { } f || _yardPick >= view.Hulks.Count) return;
        var hulk = view.Hulks[_yardPick];
        HulkJobView? job = null;
        foreach (var j in hulk.Jobs)
            if (j.Id == jobId) job = j;
        var why = SpaceOrders.HulkJob(_sim, LocalPlayer, f.Id, _yardSite, _yardPick, jobId, _sim.Tick + InputDelayTicks);
        if (why != null)
        {
            _hud.PushEvent($"Can't do that: {why}", Warn);
            return;
        }
        Sfx.Ui("confirm");
        if (job is { Active: false }) _hud.PushEvent($"{hulk.Name}: \"{job.Title}\" started · {job.Seconds} s", HelmScreen.Cyan); // calling off is the ship log's line
    }

    /// <summary>The rail's HULKS button and G: open or close the readout.</summary>
    private void ToggleGraveyardPanel() => _yardClosed = !_yardClosed;

    /// <summary>From SpaceKey, at a field on the globe displays: G the readout, 1–6 pick a hulk, S scan / stop, Esc closes
    /// the readout. True = taken.</summary>
    private bool GraveyardKey(InputEventKey key)
    {
        if (!YardShowing) return false;
        if (key.Keycode == Key.G)
        {
            ToggleGraveyardPanel();
            Sfx.Ui(_yardClosed ? "close" : "open");
            return true;
        }
        if (_yardClosed) return false;
        switch (key.Keycode)
        {
            case Key.Escape:
                _yardClosed = true;
                Sfx.Ui("back");
                return true;
            case Key.S:
                OrderHulkScan();
                return true;
            case >= Key.Key1 and <= Key.Key6 when (int)(key.Keycode - Key.Key1) < _yardView!.Hulks.Count:
                _yardPick = (int)(key.Keycode - Key.Key1);
                Sfx.Ui("click");
                return true;
        }
        return false;
    }
}
