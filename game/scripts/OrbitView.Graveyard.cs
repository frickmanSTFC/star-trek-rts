using System.Collections.Generic;
using FinalFrontier.Sim.Space;
using Godot;

namespace FinalFrontier;

// The orbit view at a graveyard (docs/graveyard-contract.md "VIEW", design page docs/mockups/derelict-field; render-only):
// while the flagship holds at an identified derelict field the site scene (OrbitView.Sites.cs) holds no single model but
// the field's hulks in a loose cluster. Each hulk: Holder (its place, from a hash of the site id and its index) → Turn
// (the slow tumble; pins sit here so they turn with the hull) → the model (HulkModels, metres × HulkScale), with its
// Aft / Fore / Mid parts and Debris drifting a little about their own origins. The picked hulk sits in the middle (the
// scene slides so the drag turns the field about it, eased), the flagship beside it, bow on. While a hulk is scanned
// the beams run from the flagship's bow to it through one ImmediateMesh (additive, unshaded, no depth write; redrawn
// every frame, no allocation): surface = a cyan fan to a line that slides bow to stern and back, with a frame round
// that slice; deep = an amber upright fan sliding across; focus = a thin pink beam jumping between the pins found so
// far. A pin = a dot and the reading's name, at the reading's spot, for the picked hulk's known readings.
// Sizes: the hulks keep their real relation to each other; like every site model here they are drawn larger against
// the flagship than they are (the site view draws a site 62 across beside a ship 20 long).
// The driver hands the view in with SetGraveyard every frame; hooks in OrbitView.Sites.cs.
public partial class OrbitView
{
    /// <summary>Drawn units per metre of a hulk (113–286 m long: 28–72 units).</summary>
    private const float HulkScale = 0.25f;

    public static readonly Color BeamSurface = Color.FromHtml("#5ff2e6"), BeamDeep = Color.FromHtml("#f5c04a"), BeamFocus = Color.FromHtml("#e88ad8");

    private sealed class HulkNode
    {
        public Node3D Holder = null!, Turn = null!;
        public Node3D? Model;
        public string Maker = "";
        public HulkBand Band;
        public Vector3 Half; // drawn units: x across, y up, z along
        public Vector3 Axis;
        public float Rate;
        public Basis Rest;
        public readonly List<(Node3D Node, Transform3D Home, Vector3 Axis, float Phase, bool Debris)> Loose = new();
        public readonly Node3D?[] Pins = new Node3D?[10];
        // part 2 (OrbitView.GraveyardWork.cs): the tumble's angle, where a ship docks (the larger half of a broken hulk), the gun mounts
        public float Spin, DockHalfX;
        public Vector3 DockAt;
        public Node3D? Guns;
        public int GunCount;
        public readonly Node3D?[] GunHead = new Node3D?[8];
        public readonly Sprite3D?[] GunLamp = new Sprite3D?[8];
        public readonly MeshInstance3D?[] GunScorch = new MeshInstance3D?[8];
        public readonly bool[] GunDead = new bool[8];
    }

    private readonly List<HulkNode> _hulks = new();
    private GraveyardView? _yard;
    private int _yardPick;
    private float _yardInset;
    private Vector3 _yardFocus, _yardShipAt;
    private float _yardZoom = 1f;
    private bool _yardPlaced;
    private ImmediateMesh? _beamMesh;
    private static ImageTexture? _pinDot;

    /// <summary>Every frame from the driver: the field the flagship holds at as the player knows it (null = none), the
    /// picked hulk, and how many viewport pixels the readout panel covers on the right (the scene moves left by half).</summary>
    public void SetGraveyard(GraveyardView? view, int picked, float panelInset)
    {
        _yard = view;
        _yardPick = picked;
        _yardInset = view == null ? 0f : panelInset;
    }

    private bool GraveyardShown(SpaceSite site) => site.Kind == SiteKind.Graveyard && _yard != null && _yard.SiteId == site.Id;

    private void ClearGraveyard()
    {
        // The nodes are children of the site scene, freed with it.
        _hulks.Clear();
        _beamMesh = null;
        _yardPlaced = false;
        _yardZoom = 1f;
        ClearGraveyardWork(); // OrbitView.GraveyardWork.cs
    }

    private static uint YardHash(string siteId, int index, int k)
    {
        var h = 2166136261u; // FNV-1a: the same on every run (string.GetHashCode is not)
        foreach (var c in siteId) h = (h ^ c) * 16777619u;
        h = (h ^ (uint)(index * 31 + k * 7919 + 1)) * 16777619u;
        h ^= h >> 15;
        h *= 2246822519u;
        return h ^ (h >> 13);
    }

    private static float YardUnit(string siteId, int index, int k) => (YardHash(siteId, index, k) & 0xFFFF) / 65535f;

    /// <summary>From BuildSiteScene, for an identified field: a holder per hulk and the beam mesh.</summary>
    private void BuildGraveyard(SpaceSite site)
    {
        var view = _yard!;
        for (var i = 0; i < view.Hulks.Count; i++)
        {
            float U(int k) => YardUnit(site.Id, i, k);
            // a golden-angle spiral with some play: no two hulks closer than about 100 units
            var angle = i * 2.39996f + U(0) * 0.6f;
            var radius = i == 0 ? 0f : 120f * Mathf.Sqrt(i) + U(1) * 24f;
            var axis = new Vector3(U(3) - 0.5f, U(4) - 0.5f, U(5) - 0.5f);
            var node = new HulkNode
            {
                Holder = new Node3D { Name = $"Hulk{i}", Position = new Vector3(Mathf.Cos(angle) * radius, (U(2) - 0.5f) * 60f, Mathf.Sin(angle) * radius) },
                Turn = new Node3D { Name = "Turn" },
                Axis = axis.LengthSquared() < 0.01f ? Vector3.Up : axis.Normalized(),
                Rate = view.Hulks[i].Band == HulkBand.Wreckage ? 0.012f : 0.02f + U(6) * 0.03f,
                Rest = new Basis(Vector3.Up, U(7) * Mathf.Tau) * new Basis(Vector3.Right, (U(8) - 0.5f) * 0.8f),
            };
            node.Holder.AddChild(node.Turn);
            _siteScene!.AddChild(node.Holder);
            _hulks.Add(node);
            BuildHulkModel(node, view.Hulks[i]);
        }
        _beamMesh = new ImmediateMesh();
        _siteScene!.AddChild(new MeshInstance3D
        {
            Name = "ScanBeams",
            Mesh = _beamMesh,
            CastShadow = GeometryInstance3D.ShadowCastingSetting.Off,
            ExtraCullMargin = 4000f, // the mesh changes every frame: never cull it by an old box
            MaterialOverride = new StandardMaterial3D
            {
                VertexColorUseAsAlbedo = true,
                Transparency = BaseMaterial3D.TransparencyEnum.Alpha,
                BlendMode = BaseMaterial3D.BlendModeEnum.Add,
                ShadingMode = BaseMaterial3D.ShadingModeEnum.Unshaded,
                CullMode = BaseMaterial3D.CullModeEnum.Disabled,
                DepthDrawMode = BaseMaterial3D.DepthDrawModeEnum.Disabled,
            },
        });
        BuildGraveyardWork(); // OrbitView.GraveyardWork.cs: the job effects
    }

    /// <summary>The hulk's model for its maker and band (again when the test panel changes the band).</summary>
    private void BuildHulkModel(HulkNode node, HulkView hulk)
    {
        node.Model?.QueueFree();
        node.Loose.Clear();
        node.Maker = hulk.Maker;
        node.Band = hulk.Band;
        var model = HulkModels.Build(hulk.Maker, hulk.Band, hulk.Size, out var half);
        model.Name = "Model";
        model.Scale = Vector3.One * HulkScale;
        ShipModels.AddLayers(model, ShipLayer); // the flagship's faint fill light reaches the hulks too
        node.Half = half * HulkScale;
        node.Model = model;
        node.Turn.AddChild(model, true); // a readable unique name while the old model waits to be freed
        node.DockAt = Vector3.Zero;
        node.DockHalfX = node.Half.X;
        node.Guns?.QueueFree(); // the mounts sit by the hull's size: built again (OrbitView.GraveyardWork.cs)
        node.Guns = null;
        node.GunCount = 0;
        var larger = 0f;
        var k = 0;
        foreach (var name in new[] { "Aft", "Fore", "Mid", "Debris" })
        {
            if (HulkModels.Part(model, name) is not { } part) continue;
            if (hulk.Band == HulkBand.Broken && name is "Aft" or "Fore")
            {
                // a ship docks beside the larger half of a broken hulk
                var box = ShipModels.Bounds(part);
                var volume = box.Size.X * box.Size.Y * box.Size.Z;
                if (volume > larger)
                {
                    larger = volume;
                    node.DockAt = new Vector3(0f, 0f, Mathf.Clamp((part.Transform * box.GetCenter()).Z * HulkScale, -node.Half.Z, node.Half.Z));
                    node.DockHalfX = Mathf.Clamp(box.Size.X * 0.5f * HulkScale, 2f, node.Half.X);
                }
            }
            var axis = new Vector3(Mathf.Sin(k * 2.1f + 0.4f), Mathf.Cos(k * 1.3f), Mathf.Sin(k * 0.7f + 1.1f)).Normalized();
            node.Loose.Add((part, part.Transform, axis, k * 1.9f, name == "Debris"));
            k++;
        }
    }

    /// <summary>Every frame from UpdateSiteView while the field is shown: tumble, drift, pins, the eased focus; then the
    /// scene slides so the picked hulk is in the middle.</summary>
    private void UpdateGraveyard(float delta)
    {
        if (_yard is not { } view || _hulks.Count == 0 || _siteScene == null) return;
        var pick = Mathf.Clamp(_yardPick, 0, _hulks.Count - 1);
        UpdateDock(view, delta); // OrbitView.GraveyardWork.cs
        for (var i = 0; i < _hulks.Count; i++)
        {
            var node = _hulks[i];
            var hulk = i < view.Hulks.Count ? view.Hulks[i] : null;
            node.Holder.Visible = hulk is { Lost: false, Towed: false };
            if (hulk == null) continue;
            if (hulk.Band != node.Band || hulk.Maker != node.Maker) BuildHulkModel(node, hulk);
            var free = HulkFree(i); // 0 while the flagship's tractor holds her for docking
            node.Spin += delta * node.Rate * free;
            node.Turn.Basis = new Basis(node.Axis, node.Spin) * node.Rest;
            UpdateGunMounts(node, hulk);
            for (var p = 0; p < node.Loose.Count; p++)
            {
                var (part, rest, axis, phase, debris) = node.Loose[p];
                if (!IsInstanceValid(part)) continue;
                if (debris) part.Basis = new Basis(axis, _siteTime * 0.025f) * rest.Basis;
                else
                {
                    var w = Mathf.Sin(_siteTime * 0.17f + phase) * free;
                    part.Transform = new Transform3D(new Basis(axis, w * 0.06f) * rest.Basis, rest.Origin + axis * (w * node.Half.Z / HulkScale * 0.02f));
                }
            }
            for (var r = 0; r < node.Pins.Length; r++)
            {
                var reading = i == pick && r < hulk.Readings.Count ? hulk.Readings[r] : null;
                var show = reading is { Known: true, HasPin: true };
                if (show && node.Pins[r] == null) node.Pins[r] = NewPin(node, reading!.Kind);
                if (node.Pins[r] is not { } pin) continue;
                pin.Visible = show;
                if (show) pin.Position = new Vector3(reading!.PinX * node.Half.X, reading.PinY * node.Half.Y, reading.PinZ * node.Half.Z);
            }
        }

        var picked = _hulks[pick];
        var k = _yardPlaced ? 1f - Mathf.Exp(-2.2f * delta) : 1f;
        var docking = pick == _dockHulk ? _dockFly : 0f; // docked with the picked hulk: the camera frames both
        _yardFocus = _yardFocus.Lerp(picked.Holder.Position + picked.Turn.Basis * DockLocal(picked) * (0.5f * docking), k);
        var across = 2f * Mathf.Max(picked.Half.Z, Mathf.Max(picked.Half.X, picked.Half.Y));
        _yardZoom = Mathf.Lerp(_yardZoom, Mathf.Clamp(across * 1.15f / SiteDrawSize, 0.6f, 1.7f) * (1f + 0.2f * docking), k);
        var beside = picked.Holder.Position + new Vector3(-0.9f, -0.25f, 0.34f).Normalized() * (across * 0.55f + SiteShipLength);
        _yardShipAt = _yardShipAt.Lerp(beside, _yardPlaced ? k * 0.6f : 1f);
        _yardPlaced = true;
        _siteScene.Position = -(_siteScene.Basis * _yardFocus);
        var to = _yardFocus - _yardShipAt; // holding: beside the picked hulk, bow on
        var basis = to.LengthSquared() < 1e-3f ? Basis.Identity : Basis.LookingAt(to, Mathf.Abs(to.Normalized().Y) > 0.98f ? Vector3.Forward : Vector3.Up);
        PlaceDockedShip(view, new Transform3D(basis, _yardShipAt)); // OrbitView.GraveyardWork.cs: flying in or alongside instead
        DrawScanBeams(view);
        DrawWork(view);
    }

    /// <summary>Where the flagship is in the site scene: holding beside the picked hulk, or docking / docked.</summary>
    private Transform3D GraveyardShipSpot() => _yardShipNow;

    private Node3D NewPin(HulkNode node, ScanReading kind)
    {
        var colour = GraveyardPanel.ReadingColour(kind);
        var pin = new Node3D { Name = $"Pin{(int)kind}" };
        pin.AddChild(new Sprite3D
        {
            Name = "Dot",
            Texture = PinDot(),
            Modulate = colour,
            Billboard = BaseMaterial3D.BillboardModeEnum.Enabled,
            FixedSize = true, // the same size on screen at any zoom
            PixelSize = 0.0005f,
            Shaded = false,
            NoDepthTest = true,
            RenderPriority = 20,
            CastShadow = GeometryInstance3D.ShadowCastingSetting.Off,
        });
        pin.AddChild(new Label3D
        {
            Name = "Name",
            Text = GraveyardPanel.ReadingName(kind).ToUpperInvariant(),
            Font = HudKit.Condensed(true),
            FontSize = 28,
            PixelSize = 0.0006f,
            FixedSize = true,
            Modulate = colour,
            OutlineSize = 8,
            OutlineModulate = new Color(0f, 0f, 0f, 0.85f),
            Billboard = BaseMaterial3D.BillboardModeEnum.Enabled,
            Shaded = false,
            NoDepthTest = true,
            RenderPriority = 20,
            HorizontalAlignment = HorizontalAlignment.Left,
            Offset = new Vector2(26f, 0f), // right of the dot
            CastShadow = GeometryInstance3D.ShadowCastingSetting.Off,
        });
        node.Turn.AddChild(pin);
        return pin;
    }

    /// <summary>A white dot in a ring (32², once).</summary>
    private static ImageTexture PinDot()
    {
        if (_pinDot != null) return _pinDot;
        const int size = 32;
        var img = Image.CreateEmpty(size, size, false, Image.Format.Rgba8);
        for (var y = 0; y < size; y++)
            for (var x = 0; x < size; x++)
            {
                var d = new Vector2(x + 0.5f - size / 2f, y + 0.5f - size / 2f).Length();
                var a = Mathf.Max(Mathf.Clamp(6.5f - d, 0f, 1f), Mathf.Clamp(1.8f - Mathf.Abs(d - 13f), 0f, 1f) * 0.8f);
                img.SetPixel(x, y, new Color(1f, 1f, 1f, a));
            }
        return _pinDot = ImageTexture.CreateFromImage(img);
    }

    // ---------------------------------------------------------------- beams

    /// <summary>The beams to the hulk being scanned, by its active pass (scene-local points; cleared when none runs).</summary>
    private void DrawScanBeams(GraveyardView view)
    {
        if (_beamMesh == null) return;
        _beamMesh.ClearSurfaces();
        HulkNode? node = null;
        HulkView? hulk = null;
        for (var i = 0; i < view.Hulks.Count && i < _hulks.Count; i++)
            if (view.Hulks[i] is { Scanning: true, ActivePass: not null, Lost: false, Towed: false })
            {
                node = _hulks[i];
                hulk = view.Hulks[i];
                break;
            }
        if (node == null || hulk == null) return;

        var at = node.Holder.Position;
        var turn = node.Turn.Basis;
        var half = node.Half;
        var from = _yardShipNow.Origin; // from the bow while holding off; from the ship's middle once alongside
        var toHulk = at - from;
        var bow = from + (toHulk.LengthSquared() < 1e-3f ? Vector3.Zero : toHulk.Normalized() * (SiteShipLength * 0.5f * (1f - _dockFly)));
        var t = _siteTime;
        Vector3 a, b;
        Color colour;
        var frame = false;
        var slice = 0f;
        switch (hulk.ActivePass)
        {
            case ScanPass.Surface:
                colour = BeamSurface;
                slice = Mathf.Sin(t * 1.7f) * half.Z;
                a = new Vector3(-half.X, 0f, slice);
                b = new Vector3(half.X, 0f, slice);
                frame = true;
                break;
            case ScanPass.Deep:
                colour = BeamDeep;
                var across = Mathf.Sin(t * 2.3f + 1f) * half.X;
                a = new Vector3(across, -half.Y, -half.Z * 0.2f);
                b = new Vector3(across, half.Y, half.Z * 0.2f);
                break;
            default:
            {
                colour = BeamFocus;
                // jump between the pins found so far (the hull's middle until there is one)
                var found = 0;
                for (var r = 0; r < hulk.Readings.Count; r++)
                    if (hulk.Readings[r] is { Known: true, HasPin: true }) found++;
                var spot = Vector3.Zero;
                if (found > 0)
                {
                    var want = Mathf.FloorToInt(t * 1.4f) % found;
                    for (var r = 0; r < hulk.Readings.Count; r++)
                    {
                        if (hulk.Readings[r] is not { Known: true, HasPin: true } reading) continue;
                        if (want-- > 0) continue;
                        spot = new Vector3(reading.PinX * half.X, reading.PinY * half.Y, reading.PinZ * half.Z);
                        break;
                    }
                }
                var jitter = Mathf.Sin(t * 31f) * 0.6f;
                a = spot + new Vector3(-0.8f + jitter, 0f, 0f);
                b = spot + new Vector3(0.8f + jitter, 0f, 0f);
                break;
            }
        }
        a = at + turn * a;
        b = at + turn * b;

        var fill = colour with { A = 0.16f };
        var edge = colour with { A = 0.9f };
        _beamMesh.SurfaceBegin(Mesh.PrimitiveType.Triangles);
        BeamVertex(fill, bow);
        BeamVertex(fill, a);
        BeamVertex(fill, b);
        _beamMesh.SurfaceEnd();
        _beamMesh.SurfaceBegin(Mesh.PrimitiveType.Lines);
        BeamLine(edge, bow, a);
        BeamLine(edge, a, b);
        BeamLine(edge, b, bow);
        if (frame)
        {
            var c0 = at + turn * new Vector3(-half.X, -half.Y, slice);
            var c1 = at + turn * new Vector3(half.X, -half.Y, slice);
            var c2 = at + turn * new Vector3(half.X, half.Y, slice);
            var c3 = at + turn * new Vector3(-half.X, half.Y, slice);
            BeamLine(edge, c0, c1);
            BeamLine(edge, c1, c2);
            BeamLine(edge, c2, c3);
            BeamLine(edge, c3, c0);
        }
        _beamMesh.SurfaceEnd();
    }

    private void BeamVertex(Color colour, Vector3 at)
    {
        _beamMesh!.SurfaceSetColor(colour);
        _beamMesh.SurfaceAddVertex(at);
    }

    private void BeamLine(Color colour, Vector3 a, Vector3 b)
    {
        BeamVertex(colour, a);
        BeamVertex(colour, b);
    }
}
