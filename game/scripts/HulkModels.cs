using System.Collections.Generic;
using FinalFrontier.Sim.Space;
using Godot;

namespace FinalFrontier;

/// <summary>
/// The Graveyard's hulk models (docs/graveyard-contract.md "VIEW", blender/fleet.md; render-only):
/// <c>res://models/space/hulks/&lt;maker&gt;_&lt;band&gt;.glb</c>, 50 files. Metres, bow -Z, root "Hulk" with the part nodes
/// "Hull" or "Aft" / "Fore" / "Mid", "Debris", and the empty "Size" whose glTF extras give the hull's half width, half
/// height and half length. Soot is the vertex colour: vertex_color_use_as_albedo is switched on here on the loaded
/// materials (they are only the hulks'), so it shows whatever the importer did. A missing file gives a stand-in made of
/// boxes with the same node names, and one warning per file.
/// </summary>
public static class HulkModels
{
    private static readonly Dictionary<string, PackedScene?> Scenes = new();
    private static StandardMaterial3D? _standInSkin, _standInBurnt;

    public static string PathOf(string maker, HulkBand band) => $"res://models/space/hulks/{maker}_{band.ToString().ToLowerInvariant()}.glb";

    /// <summary>A new instance (not in the tree) and the hull's half extents in metres (x across, y up, z along).</summary>
    public static Node3D Build(string maker, HulkBand band, int size, out Vector3 half)
    {
        var path = PathOf(maker, band);
        if (!Scenes.TryGetValue(path, out var scene))
        {
            scene = ResourceLoader.Exists(path) ? GD.Load<PackedScene>(path) : null;
            if (scene == null) GD.PushWarning($"HulkModels: {path} is missing or not imported; a stand-in made of boxes is shown");
            Scenes[path] = scene;
        }
        if (scene?.Instantiate() is not Node3D model) return StandIn(band, size, out half);
        SootOn(model);
        half = SizeOf(model) ?? ShipModels.Bounds(model).Size * 0.5f;
        return model;
    }

    /// <summary>The parts the view drifts: "Aft", "Fore", "Mid" (broken and wreckage) and "Debris" (every band).</summary>
    public static Node3D? Part(Node3D model, string name) => model.Name.ToString() == name ? model : model.FindChild(name, true, false) as Node3D;

    private static Vector3? SizeOf(Node3D model)
    {
        if (model.FindChild("Size", true, false) is not { } node || !node.HasMeta("extras")) return null;
        var extras = node.GetMeta("extras");
        if (extras.VariantType != Variant.Type.Dictionary) return null;
        var d = extras.AsGodotDictionary();
        float Get(string key) => d.TryGetValue(key, out var v) && v.VariantType is Variant.Type.Float or Variant.Type.Int ? (float)v.AsDouble() : 0f;
        var half = new Vector3(Get("half_width"), Get("half_height"), Get("half_length"));
        return half.X > 0f && half.Y > 0f && half.Z > 0f ? half : null;
    }

    private static void SootOn(Node node)
    {
        if (node is MeshInstance3D { Mesh: { } mesh })
            for (var i = 0; i < mesh.GetSurfaceCount(); i++)
                if (mesh.SurfaceGetMaterial(i) is BaseMaterial3D { VertexColorUseAsAlbedo: false } m) m.VertexColorUseAsAlbedo = true;
        foreach (var child in node.GetChildren()) SootOn(child);
    }

    /// <summary>Boxes with the real node names: one hull, or two / three parts moved apart, and a few plates as debris.</summary>
    private static Node3D StandIn(HulkBand band, int size, out Vector3 half)
    {
        var length = 120f + 60f * Mathf.Clamp(size, 1, 5);
        half = new Vector3(length * 0.16f, length * 0.11f, length * 0.5f);
        _standInSkin ??= new StandardMaterial3D { AlbedoColor = new Color(0.45f, 0.47f, 0.52f), Metallic = 0.4f, Roughness = 0.7f };
        _standInBurnt ??= new StandardMaterial3D { AlbedoColor = new Color(0.07f, 0.07f, 0.08f), Roughness = 1f };
        var root = new Node3D { Name = "Hulk" };
        var parts = band >= HulkBand.Wreckage ? 3 : band >= HulkBand.Broken ? 2 : 1;
        string[] names = parts == 1 ? new[] { "Hull" } : parts == 2 ? new[] { "Fore", "Aft" } : new[] { "Fore", "Mid", "Aft" };
        var each = half.Z * 2f / parts;
        for (var i = 0; i < parts; i++)
        {
            var part = new MeshInstance3D
            {
                Name = names[i],
                Mesh = new BoxMesh { Size = new Vector3(half.X * 2f, half.Y * 2f, each * (parts == 1 ? 1f : 0.82f)) },
                MaterialOverride = (int)band + i >= 4 ? _standInBurnt : _standInSkin,
                Position = new Vector3(parts == 1 ? 0f : (i - 1) * half.X * 0.3f, 0f, -half.Z + each * (i + 0.5f)),
            };
            if (parts > 1) part.RotationDegrees = new Vector3(4f * i, 9f * (i - 1), 6f * i);
            root.AddChild(part);
        }
        var debris = new Node3D { Name = "Debris" };
        root.AddChild(debris);
        for (var i = 0; i < 2 + (int)band * 2; i++)
        {
            var a = i * 2.4f;
            debris.AddChild(new MeshInstance3D
            {
                Name = $"Plate{i}",
                Mesh = new BoxMesh { Size = new Vector3(6f + i % 3 * 3f, 1f, 8f + i % 4 * 2f) },
                MaterialOverride = i % 2 == 0 ? _standInBurnt : _standInSkin,
                Position = new Vector3(Mathf.Cos(a) * half.X * 1.5f, Mathf.Sin(a) * half.Y * 1.6f, (i / (1f + (int)band * 2f) - 0.5f) * half.Z * 1.8f),
                RotationDegrees = new Vector3(i * 37f, i * 61f, i * 23f),
            });
        }
        return root;
    }
}
