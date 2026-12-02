using System;
using FinalFrontier.Sim.Space;
using Godot;

namespace FinalFrontier;

// The Graveyard part 2 in the site view (docs/graveyard-contract.md "VIEW 2"; render-only): docking, gun mounts and
// what the ship is seen doing during a job. Everything is read from the GraveyardView the driver hands in.
// Docking: one number, _dockM (0 = holding off, 1 = locked on), follows the sim (DockProgress while docking, 1 −
// DockProgress while undocking, 1 while Docked; it moves at most 0.8 a second, so "dock at once" and a ship torn loose
// still play). 0–0.25 the hulk's tumble eases to a stop, 0.15–0.8 the flagship flies from its holding place to the
// hulk's side (parallel, bow the same way; a broken hulk: beside its larger half), 0.8–1 the tube extends from the
// ship. Once alongside the ship is placed in the hulk's own frame, so the two never move against each other.
// Gun mounts: small turrets in the hulk's frame at GunSpots; live ones follow the flagship and carry a red lamp.
// Job effects: one ImmediateMesh (additive, unshaded, no depth write, no depth test so a spot inside the hull box
// still shows), redrawn every frame from the running job's Kind, step and spot; nothing allocates per frame.
public partial class OrbitView
{
    /// <summary>Hull flank to the docked flagship's centre line, in drawn units.</summary>
    private const float DockGap = 11f;

    private static readonly Color FxTractor = Color.FromHtml("#6fb8ff"), FxShot = Color.FromHtml("#ffd9a0"), FxHot = Color.FromHtml("#ff8a2a"),
        FxPulse = Color.FromHtml("#9ff6ff"), FxSeal = Color.FromHtml("#8dffc0"), FxData = Color.FromHtml("#dfe8ff"), FxLife = Color.FromHtml("#7dff8a"),
        FxLeak = Color.FromHtml("#c9a0ff"), LampAmber = Color.FromHtml("#ffb020"), LampGreen = Color.FromHtml("#40ff70"), LampRed = new(1f, 0.16f, 0.1f, 0.75f);

    private int _dockHulk = -1;
    private float _dockM, _dockFly, _dockSide = 1f;
    private Transform3D _yardShipNow = Transform3D.Identity;
    private Node3D? _dockRig, _dockTube, _dockCollar;
    private Sprite3D? _dockLampA, _dockLampB;
    private ImmediateMesh? _workMesh;
    private MeshInstance3D? _workItem;
    private StandardMaterial3D? _workItemMat, _mountMat, _scorchMat;
    private string _workItemKind = "";
    private int _fxPass;
    private bool _fxOpen;
    private Vector3 _fxRight = Vector3.Right, _fxUp = Vector3.Up;

    private void ClearGraveyardWork()
    {
        // The nodes are children of the site scene, freed with it.
        _dockHulk = -1;
        _dockM = _dockFly = 0f;
        _dockRig = _dockTube = _dockCollar = null;
        _dockLampA = _dockLampB = null;
        _workMesh = null;
        _workItem = null;
        _workItemMat = _mountMat = _scorchMat = null;
        _workItemKind = "";
    }

    /// <summary>From BuildGraveyard: the effects mesh and the item that rides the tractor beam.</summary>
    private void BuildGraveyardWork()
    {
        _workMesh = new ImmediateMesh();
        _siteScene!.AddChild(new MeshInstance3D
        {
            Name = "WorkFx",
            Mesh = _workMesh,
            CastShadow = GeometryInstance3D.ShadowCastingSetting.Off,
            ExtraCullMargin = 4000f,
            MaterialOverride = new StandardMaterial3D
            {
                VertexColorUseAsAlbedo = true,
                Transparency = BaseMaterial3D.TransparencyEnum.Alpha,
                BlendMode = BaseMaterial3D.BlendModeEnum.Add,
                ShadingMode = BaseMaterial3D.ShadingModeEnum.Unshaded,
                CullMode = BaseMaterial3D.CullModeEnum.Disabled,
                DepthDrawMode = BaseMaterial3D.DepthDrawModeEnum.Disabled,
                NoDepthTest = true,
            },
        });
        _workItemMat = new StandardMaterial3D { ShadingMode = BaseMaterial3D.ShadingModeEnum.Unshaded, AlbedoColor = Colors.White };
        _workItem = new MeshInstance3D
        {
            Name = "WorkItem",
            Mesh = new BoxMesh { Size = Vector3.One },
            MaterialOverride = _workItemMat,
            CastShadow = GeometryInstance3D.ShadowCastingSetting.Off,
            Visible = false,
        };
        _siteScene.AddChild(_workItem);
    }

    // ---------------------------------------------------------------- docking

    /// <summary>Before the hulks are turned: follow the sim's dock state.</summary>
    private void UpdateDock(GraveyardView view, float delta)
    {
        var want = view.DockedHulk;
        var target = 0f;
        if (want >= 0 && want < _hulks.Count && want < view.Hulks.Count && view.Hulks[want] is { Lost: false, Towed: false } h)
        {
            if (want != _dockHulk)
            {
                _dockHulk = want;
                _dockM = 0f;
                var n = _hulks[want];
                // the flank nearer to where the ship holds
                _dockSide = (n.Turn.Basis.Inverse() * (_yardShipAt - n.Holder.Position)).X < 0f ? -1f : 1f;
            }
            target = h.Docked ? 1f : h.DockProgress < 0f ? 0f : h.Undocking ? Mathf.Min(_dockM, 1f - h.DockProgress) : h.DockProgress;
        }
        else if (_dockHulk >= 0 && (_dockHulk >= view.Hulks.Count || view.Hulks[_dockHulk] is { Lost: true } or { Towed: true }))
            _dockM = 0f; // the hulk is gone: the ship is back at its holding place
        _dockM = Mathf.MoveToward(_dockM, target, delta * 0.8f);
        if (_dockM <= 0f && want < 0) _dockHulk = -1;
        _dockFly = _dockHulk >= 0 ? Mathf.SmoothStep(0.15f, 0.8f, _dockM) : 0f;
    }

    /// <summary>How freely hulk <paramref name="i"/> tumbles: 0 once the tractor holds her.</summary>
    private float HulkFree(int i) => i == _dockHulk ? 1f - Mathf.SmoothStep(0f, 0.25f, _dockM) : 1f;

    /// <summary>Where the docked flagship's centre is, in the hulk's own frame.</summary>
    private Vector3 DockLocal(HulkNode n) => n.DockAt + new Vector3(_dockSide * (n.DockHalfX + DockGap), 0f, 0f);

    /// <summary>After the hulks are turned: the flagship's place in the site scene (holding, flying in or alongside),
    /// then the tube.</summary>
    private void PlaceDockedShip(GraveyardView view, Transform3D hold)
    {
        _yardShipNow = hold;
        if (_dockHulk < 0 || _dockHulk >= _hulks.Count || _dockM <= 0f)
        {
            if (_dockRig != null) _dockRig.Visible = false;
            return;
        }
        var n = _hulks[_dockHulk];
        var turn = n.Turn.Basis;
        var at = n.Holder.Position;
        if (_dockFly >= 1f) _yardShipNow = new Transform3D(turn, at + turn * DockLocal(n)); // exactly in her frame
        else if (_dockFly > 0f)
            _yardShipNow = new Transform3D(new Basis(hold.Basis.GetRotationQuaternion().Slerp(turn.GetRotationQuaternion(), _dockFly)),
                hold.Origin.Lerp(at + turn * DockLocal(n), _dockFly));

        var ext = Mathf.Clamp((_dockM - 0.8f) / 0.2f, 0f, 1f);
        if (ext <= 0f || !n.Holder.Visible)
        {
            if (_dockRig != null) _dockRig.Visible = false;
            return;
        }
        EnsureDockRig();
        _dockRig!.Visible = true;
        _dockRig.Transform = new Transform3D(turn, at + turn * n.DockAt);
        var s = _dockSide;
        var x1 = n.DockHalfX + DockGap - 1f; // just short of the ship's centre line: her own hull hides the root
        var length = Mathf.Max(0.05f, (x1 - n.DockHalfX * 0.55f) * ext); // fully out it ends inside the hull's box, so it meets the hull
        // a unit cylinder (its height along Y) laid along X and stretched; mirrored for one side, so the materials cull nothing
        _dockTube!.Transform = new Transform3D(new Basis(new Vector3(0f, 1f, 0f), new Vector3(s * length, 0f, 0f), new Vector3(0f, 0f, 1f)), new Vector3(s * (x1 - length * 0.5f), 0f, 0f));
        _dockCollar!.Position = new Vector3(s * (x1 - length), 0f, 0f);
        _dockLampA!.Position = new Vector3(s * (x1 - length), 2.4f, 0f);
        _dockLampB!.Position = new Vector3(s * (x1 - length * 0.5f), 2f, 0f);
        var locked = _dockM >= 1f && _dockHulk < view.Hulks.Count && view.Hulks[_dockHulk].Docked;
        var lamp = locked ? LampGreen : LampAmber with { A = 0.35f + 0.65f * (Mathf.Sin(_siteTime * 9f) > 0f ? 1f : 0f) };
        _dockLampA.Modulate = lamp;
        _dockLampB.Modulate = lamp;
    }

    private void EnsureDockRig()
    {
        if (_dockRig != null && IsInstanceValid(_dockRig)) return;
        _dockRig = new Node3D { Name = "DockRig", Visible = false };
        var skin = new StandardMaterial3D { AlbedoColor = new Color(0.62f, 0.64f, 0.68f), Metallic = 0.5f, Roughness = 0.55f, CullMode = BaseMaterial3D.CullModeEnum.Disabled };
        _dockTube = new MeshInstance3D { Name = "Tube", Mesh = new CylinderMesh { TopRadius = 1.25f, BottomRadius = 1.25f, Height = 1f, RadialSegments = 12, Rings = 1 }, MaterialOverride = skin };
        _dockCollar = new MeshInstance3D
        {
            Name = "Collar",
            Mesh = new CylinderMesh { TopRadius = 1.8f, BottomRadius = 1.8f, Height = 0.7f, RadialSegments = 12, Rings = 1 },
            MaterialOverride = skin,
            Basis = new Basis(new Vector3(0f, 1f, 0f), new Vector3(1f, 0f, 0f), new Vector3(0f, 0f, 1f)),
        };
        _dockLampA = Lamp("LampA", 0.11f);
        _dockLampB = Lamp("LampB", 0.08f);
        _dockRig.AddChild(_dockTube);
        _dockRig.AddChild(_dockCollar);
        _dockRig.AddChild(_dockLampA);
        _dockRig.AddChild(_dockLampB);
        ShipModels.AddLayers(_dockRig, ShipLayer); // the flagship's fill light reaches it
        _siteScene!.AddChild(_dockRig);
    }

    /// <summary>A round lamp that always shows (the pin's dot; its colour is the sprite's own Modulate).</summary>
    private static Sprite3D Lamp(string name, float pixelSize) => new()
    {
        Name = name,
        Texture = PinDot(),
        Billboard = BaseMaterial3D.BillboardModeEnum.Enabled,
        PixelSize = pixelSize,
        Shaded = false,
        NoDepthTest = true,
        RenderPriority = 15,
        CastShadow = GeometryInstance3D.ShadowCastingSetting.Off,
    };

    // ---------------------------------------------------------------- gun mounts

    private static HulkJobView? GunsJob(HulkView hulk)
    {
        for (var j = 0; j < hulk.Jobs.Count; j++)
            if (hulk.Jobs[j].Kind == "guns") return hulk.Jobs[j];
        return null;
    }

    /// <summary>Where the running step is: its index, 0..1 through it, and the seconds left in it (stretched for very
    /// short steps, so a shot always has its moment).</summary>
    private static void StepClock(HulkJobView job, out int step, out float u, out float left)
    {
        var steps = Math.Max(1, job.Steps);
        step = Math.Clamp(job.StepsDone, 0, steps - 1);
        u = Mathf.Clamp(job.Progress * steps - step, 0f, 1f);
        var seconds = Mathf.Max(0.1f, job.Seconds / (float)steps);
        left = (1f - u) * seconds / Mathf.Min(1f, seconds / 2.5f);
    }

    /// <summary>The shot is at 1.5–1.1 s before a mount's step ends; from then on the mount is dark.</summary>
    private const float ShotFrom = 1.5f, ShotTo = 1.1f;

    /// <summary>Every frame per shown hulk: build the mounts when the weapons reading is in; live ones follow the ship.</summary>
    private void UpdateGunMounts(HulkNode node, HulkView hulk)
    {
        var guns = Math.Min(Math.Min(hulk.Guns, hulk.GunSpots.Count), node.GunHead.Length);
        if (guns != node.GunCount) BuildGunMounts(node, hulk, guns);
        if (guns == 0) return;
        var job = GunsJob(hulk);
        var firing = -1;
        if (job is { Active: true, StepsDone: >= 1 })
        {
            StepClock(job, out var step, out _, out var left);
            if (left < ShotTo) firing = step - 1;
        }
        var ship = node.Turn.Basis.Inverse() * (_yardShipNow.Origin - node.Holder.Position);
        for (var m = 0; m < guns; m++)
        {
            var head = node.GunHead[m]!;
            var dead = job != null && (job.Done || job.StepsDone >= m + 2 || firing == m);
            if (dead != node.GunDead[m])
            {
                node.GunDead[m] = dead;
                node.GunLamp[m]!.Visible = !dead;
                node.GunScorch[m]!.Visible = dead;
                if (dead) head.Basis = new Basis(Vector3.Up, m * 1.3f + 0.4f) * new Basis(Vector3.Right, -0.6f); // slewed and drooping
            }
            if (dead) continue;
            var root = (Node3D)head.GetParent();
            var to = root.Basis.Inverse() * (ship - root.Position);
            if (to.LengthSquared() > 1e-3f) head.Basis = Basis.LookingAt(to, Mathf.Abs(to.Normalized().Y) > 0.98f ? Vector3.Forward : Vector3.Up);
        }
    }

    private void BuildGunMounts(HulkNode node, HulkView hulk, int guns)
    {
        node.Guns?.QueueFree();
        node.Guns = null;
        node.GunCount = guns;
        if (guns == 0) return;
        _mountMat ??= new StandardMaterial3D { AlbedoColor = new Color(0.3f, 0.31f, 0.34f), Metallic = 0.6f, Roughness = 0.5f };
        _scorchMat ??= new StandardMaterial3D
        {
            AlbedoColor = new Color(0.02f, 0.02f, 0.02f, 0.85f),
            Transparency = BaseMaterial3D.TransparencyEnum.Alpha,
            ShadingMode = BaseMaterial3D.ShadingModeEnum.Unshaded,
        };
        var holder = new Node3D { Name = "Guns" };
        for (var m = 0; m < guns; m++)
        {
            var spot = hulk.GunSpots[m];
            var at = new Vector3(spot.X * node.Half.X, spot.Y * node.Half.Y, spot.Z * node.Half.Z);
            // the mount stands out from the hull's long axis
            var up = new Vector3(at.X, at.Y, 0f);
            up = up.LengthSquared() < 1e-4f ? Vector3.Up : up.Normalized();
            var root = new Node3D { Name = $"Mount{m}", Transform = new Transform3D(new Basis(up.Cross(Vector3.Back), up, Vector3.Back), at) };
            root.AddChild(new MeshInstance3D { Name = "Base", Mesh = new CylinderMesh { TopRadius = 0.9f, BottomRadius = 1.2f, Height = 0.8f, RadialSegments = 10, Rings = 1 }, MaterialOverride = _mountMat });
            var head = new Node3D { Name = "Head", Position = new Vector3(0f, 0.8f, 0f) };
            head.AddChild(new MeshInstance3D { Name = "Body", Mesh = new BoxMesh { Size = new Vector3(1.3f, 0.8f, 1.5f) }, MaterialOverride = _mountMat });
            head.AddChild(new MeshInstance3D { Name = "BarrelL", Mesh = new BoxMesh { Size = new Vector3(0.22f, 0.22f, 2.6f) }, Position = new Vector3(-0.35f, 0f, -1.7f), MaterialOverride = _mountMat });
            head.AddChild(new MeshInstance3D { Name = "BarrelR", Mesh = new BoxMesh { Size = new Vector3(0.22f, 0.22f, 2.6f) }, Position = new Vector3(0.35f, 0f, -1.7f), MaterialOverride = _mountMat });
            root.AddChild(head);
            var lamp = Lamp("Lamp", 0.05f);
            lamp.Position = new Vector3(0f, 1.6f, 0f);
            lamp.Modulate = LampRed;
            root.AddChild(lamp);
            var scorch = new MeshInstance3D
            {
                Name = "Scorch",
                Mesh = new SphereMesh { Radius = 2.2f, Height = 1f, RadialSegments = 12, Rings = 6 },
                MaterialOverride = _scorchMat,
                CastShadow = GeometryInstance3D.ShadowCastingSetting.Off,
                Visible = false,
            };
            root.AddChild(scorch);
            holder.AddChild(root);
            node.GunHead[m] = head;
            node.GunLamp[m] = lamp;
            node.GunScorch[m] = scorch;
            node.GunDead[m] = false;
        }
        ShipModels.AddLayers(holder, ShipLayer);
        node.Turn.AddChild(holder, true); // a unique name while an old holder waits to be freed
        node.Guns = holder;
    }

    // ---------------------------------------------------------------- the job's action

    /// <summary>Every frame after the ship is placed: what the ship is doing for the running job, and the tractor that
    /// holds a hulk while docking. Cleared when nothing runs.</summary>
    private void DrawWork(GraveyardView view)
    {
        if (_workMesh == null || _siteScene == null) return;
        _workMesh.ClearSurfaces();
        HulkNode? node = null;
        HulkJobView? job = null;
        for (var i = 0; i < view.Hulks.Count && i < _hulks.Count && job == null; i++)
        {
            if (view.Hulks[i] is not { Lost: false, Towed: false } h) continue;
            for (var j = 0; j < h.Jobs.Count; j++)
                if (h.Jobs[j].Active)
                {
                    node = _hulks[i];
                    job = h.Jobs[j];
                    break;
                }
        }
        var holding = _dockHulk >= 0 && _dockHulk < _hulks.Count && _dockM > 0f && _dockM < 1f;
        var carried = job != null && job.Kind is "cells" or "cargo" or "plates" or "sleepers" or "survivors";
        if (_workItem != null) _workItem.Visible = carried;
        if (job == null && !holding) return;

        var inv = _siteScene.GlobalBasis.Inverse();
        _fxRight = (inv * _camera.GlobalBasis.X).Normalized();
        _fxUp = (inv * _camera.GlobalBasis.Y).Normalized();
        for (_fxPass = 0; _fxPass < 2; _fxPass++)
        {
            _fxOpen = false;
            if (holding)
            {
                var n = _hulks[_dockHulk];
                FxBeam(FxTractor, _yardShipNow.Origin, n.Holder.Position + n.Turn.Basis * n.DockAt, 0.8f, n.DockHalfX * 0.7f, 0.1f + 0.03f * Mathf.Sin(_siteTime * 7f));
            }
            if (job != null) DrawJob(node!, job);
            if (_fxOpen) _workMesh.SurfaceEnd();
        }
    }

    private void DrawJob(HulkNode node, HulkJobView job)
    {
        StepClock(job, out var k, out var u, out var left);
        var at = node.Holder.Position;
        var turn = node.Turn.Basis;
        var half = node.Half;
        var local = k < job.Spots.Count ? new Vector3(job.Spots[k].X * half.X, job.Spots[k].Y * half.Y, job.Spots[k].Z * half.Z) : Vector3.Zero;
        var spot = at + turn * local;
        var ship = _yardShipNow.Origin;
        var bow = ship + _yardShipNow.Basis * new Vector3(0f, 0f, -SiteShipLength * 0.45f); // the ships' bows are -Z
        var t = _siteTime;
        switch (job.Kind)
        {
            case "guns" when k == 0:
            {
                // the sensor pulse: three rings run from the bow and open over the whole hulk, three times in the step
                var dir = at - bow;
                if (dir.LengthSquared() < 1e-3f) break;
                var x = dir.Cross(Mathf.Abs(dir.Normalized().Y) > 0.98f ? Vector3.Right : Vector3.Up).Normalized();
                var y = x.Cross(dir).Normalized();
                var wide = Mathf.Max(half.Z, Mathf.Max(half.X, half.Y)) * 1.1f;
                FxBeam(FxPulse, bow, at, 0.5f, wide, 0.05f);
                for (var r = 0; r < 3; r++)
                {
                    var f = Mathf.PosMod(u * 3f + r / 3f, 1f);
                    FxRing(FxPulse with { A = (1f - f) * 0.9f }, bow.Lerp(at, f), x, y, Mathf.Lerp(1.5f, wide, f));
                }
                break;
            }
            case "guns":
                if (left > ShotFrom)
                {
                    // the bracket closes on the mount
                    var close = Mathf.Clamp(u / 0.6f, 0f, 1f);
                    FxBracket(FxHot with { A = 0.55f + 0.4f * Mathf.Sin(t * 10f) }, spot, Mathf.Lerp(7f, 2.4f, close));
                    FxLine(FxHot with { A = 0.2f }, bow, spot);
                }
                else if (left > ShotTo)
                {
                    FxBeam(FxShot, bow, spot, 0.35f, 0.35f, 0.9f);
                    FxDisc(FxShot, spot, 2f + 7f * (ShotFrom - left) / (ShotFrom - ShotTo), 0.9f);
                }
                else
                {
                    // sparks fly off, the flash dies
                    var v = 1f - left / ShotTo;
                    FxDisc(FxHot, spot, 3.5f, 0.6f * (1f - v));
                    for (var i = 0; i < 9; i++)
                    {
                        var d = turn * new Vector3(Mathf.Sin(i * 2.4f + 1f), Mathf.Cos(i * 1.7f), Mathf.Sin(i * 3.1f + 2f)).Normalized();
                        var reach = v * (5f + i % 3 * 2f);
                        FxLine(FxHot with { A = 1f - v }, spot + d * reach, spot + d * (reach + 1.6f * (1f - v)));
                    }
                }
                break;
            case "cells" or "cargo" or "plates" or "sleepers" or "survivors":
            {
                FxBeam(FxTractor, ship, spot, 0.7f, 1.7f, 0.14f + 0.04f * Mathf.Sin(t * 6f));
                if (_workItem == null) break;
                if (job.Kind != _workItemKind)
                {
                    _workItemKind = job.Kind;
                    _workItemMat!.AlbedoColor = job.Kind switch { "cells" => FxHot, "plates" => new Color(0.6f, 0.62f, 0.66f), "cargo" => new Color(0.75f, 0.6f, 0.4f), _ => new Color(0.8f, 0.92f, 1f) };
                }
                var size = job.Kind switch { "cells" => new Vector3(0.8f, 1.7f, 0.8f), "plates" => new Vector3(2.6f, 0.2f, 1.7f), "cargo" => new Vector3(1.7f, 1.7f, 1.7f), _ => new Vector3(0.9f, 0.9f, 2.2f) };
                var ride = Mathf.SmoothStep(0.1f, 0.95f, u);
                size *= Mathf.Lerp(1f, 0.4f, Mathf.Clamp((ride - 0.85f) / 0.15f, 0f, 1f)); // it shrinks into the bay
                var spin = new Basis(new Vector3(0.3f, 1f, 0.2f).Normalized(), t * 0.7f);
                _workItem.Transform = new Transform3D(new Basis(spin.X * size.X, spin.Y * size.Y, spin.Z * size.Z), spot.Lerp(ship, ride));
                break;
            }
            case "reactor":
            {
                // cooling from orange to dark as the coolant lines are vented; work lights round the spot
                var heat = 1f - (k + u) / Math.Max(1, job.Steps);
                FxDisc(new Color(0.3f, 0.05f, 0f).Lerp(FxHot, heat), spot, (3f + 1.2f * Mathf.Sin(t * 4f)) * (0.5f + 0.5f * heat), 0.2f + 0.5f * heat);
                for (var i = 0; i < 3; i++)
                    if (Mathf.Sin(t * 6f + i * 2.1f) > -0.3f)
                        FxDisc(Colors.White, spot + _fxRight * (Mathf.Cos(i * 2.1f) * 2.6f) + _fxUp * (Mathf.Sin(i * 2.1f) * 2.6f), 0.5f, 0.9f);
                var away = local.LengthSquared() < 1e-3f ? turn * Vector3.Up : (turn * local).Normalized();
                for (var i = -1; i <= 1; i++) // this step's coolant line venting
                    FxLine(FxPulse with { A = (1f - u) * 0.8f }, spot, spot + (away + _fxRight * (i * 0.25f)) * (2f + 9f * u));
                break;
            }
            case "leak":
                FxBeam(FxSeal, ship, spot, 0.3f, 0.5f, 0.35f + 0.15f * Mathf.Sin(t * 23f));
                FxDisc(FxLeak, spot, 0.6f + 5f * (1f - u), 0.55f);
                break;
            case "data":
                FxLine(FxData with { A = 0.25f }, ship, spot);
                for (var i = 0; i < 8; i++)
                {
                    var f = Mathf.PosMod(i / 8f + t * 0.35f, 1f);
                    FxLine(FxData, spot.Lerp(ship, f), spot.Lerp(ship, Mathf.Min(1f, f + 0.03f)));
                }
                FxRing(FxData with { A = 0.8f }, spot, _fxRight, _fxUp, 1.3f);
                break;
            case "life" or "source":
            {
                var colour = job.Kind == "life" ? FxLife : BeamFocus;
                const float area = 2.6f;
                var sweep = _fxUp * (Mathf.Sin(t * 2.2f) * area);
                var a = spot - _fxRight * area + sweep;
                var b = spot + _fxRight * area + sweep;
                FxTri(colour with { A = 0.14f }, ship, a, b);
                FxLine(colour with { A = 0.9f }, ship, a);
                FxLine(colour with { A = 0.9f }, a, b);
                FxLine(colour with { A = 0.9f }, b, ship);
                FxBracket(colour with { A = 0.7f }, spot, area);
                break;
            }
            case "tow":
            {
                var aft = ship + _yardShipNow.Basis * new Vector3(0f, 0f, SiteShipLength * 0.4f);
                FxBeam(FxTractor, aft, spot, 0.3f, 0.3f + 1.3f * u, 0.1f + 0.3f * u);
                FxRing(FxTractor with { A = 0.9f }, spot, _fxRight, _fxUp, Mathf.Lerp(7f, 1.5f, u));
                break;
            }
            default:
                FxLine(FxData with { A = 0.5f }, ship, spot);
                break;
        }
    }

    // ---------------------------------------------------------------- drawing (pass 0 = triangles, 1 = lines)

    private void FxVertex(Color colour, Vector3 at)
    {
        if (!_fxOpen)
        {
            _workMesh!.SurfaceBegin(_fxPass == 0 ? Mesh.PrimitiveType.Triangles : Mesh.PrimitiveType.Lines); // only once there is a vertex: an empty surface is an error
            _fxOpen = true;
        }
        _workMesh!.SurfaceSetColor(colour);
        _workMesh.SurfaceAddVertex(at);
    }

    private void FxLine(Color colour, Vector3 a, Vector3 b)
    {
        if (_fxPass != 1) return;
        FxVertex(colour, a);
        FxVertex(colour, b);
    }

    private void FxTri(Color colour, Vector3 a, Vector3 b, Vector3 c)
    {
        if (_fxPass != 0) return;
        FxVertex(colour, a);
        FxVertex(colour, b);
        FxVertex(colour, c);
    }

    /// <summary>A soft beam facing the camera: half widths at each end, a fill of the given alpha and brighter edges.</summary>
    private void FxBeam(Color colour, Vector3 a, Vector3 b, float halfA, float halfB, float alpha)
    {
        var side = (b - a).Cross(_fxRight.Cross(_fxUp));
        if (side.LengthSquared() < 1e-6f) side = _fxUp;
        side = side.Normalized();
        var fill = colour with { A = alpha };
        var edge = colour with { A = Mathf.Min(1f, alpha * 3f + 0.15f) };
        Vector3 a0 = a - side * halfA, a1 = a + side * halfA, b0 = b - side * halfB, b1 = b + side * halfB;
        FxTri(fill, a0, a1, b1);
        FxTri(fill, a0, b1, b0);
        FxLine(edge, a0, b0);
        FxLine(edge, a1, b1);
    }

    private void FxRing(Color colour, Vector3 centre, Vector3 x, Vector3 y, float radius)
    {
        if (_fxPass != 1) return;
        const int n = 24;
        var last = centre + x * radius;
        for (var i = 1; i <= n; i++)
        {
            var a = i * Mathf.Tau / n;
            var next = centre + (x * Mathf.Cos(a) + y * Mathf.Sin(a)) * radius;
            FxVertex(colour, last);
            FxVertex(colour, next);
            last = next;
        }
    }

    /// <summary>A glow facing the camera: bright in the middle, nothing at the rim.</summary>
    private void FxDisc(Color colour, Vector3 centre, float radius, float alpha)
    {
        if (_fxPass != 0) return;
        const int n = 14;
        var mid = colour with { A = alpha };
        var rim = colour with { A = 0f };
        var last = centre + _fxRight * radius;
        for (var i = 1; i <= n; i++)
        {
            var a = i * Mathf.Tau / n;
            var next = centre + (_fxRight * Mathf.Cos(a) + _fxUp * Mathf.Sin(a)) * radius;
            FxVertex(mid, centre);
            FxVertex(rim, last);
            FxVertex(rim, next);
            last = next;
        }
    }

    /// <summary>Four corners of a square facing the camera.</summary>
    private void FxBracket(Color colour, Vector3 centre, float half)
    {
        if (_fxPass != 1) return;
        var arm = half * 0.4f;
        for (var i = 0; i < 4; i++)
        {
            var sx = i % 2 == 0 ? -1f : 1f;
            var sy = i < 2 ? -1f : 1f;
            var corner = centre + _fxRight * (sx * half) + _fxUp * (sy * half);
            FxLine(colour, corner, corner - _fxRight * (sx * arm));
            FxLine(colour, corner, corner - _fxUp * (sy * arm));
        }
    }
}
