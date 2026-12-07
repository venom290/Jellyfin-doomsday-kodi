using System.Reflection;
using System.Security.Cryptography;
using System.Text;
using System.Text.Json;

namespace Jellyfin.Plugin.Doomsday.Packs;

/// <summary>Loads the path packs embedded in the plugin (from the repo's packs/ folder).</summary>
public sealed class PackRegistry
{
    private const string ResourcePrefix = "packs/";

    private static readonly JsonSerializerOptions JsonOptions = new()
    {
        PropertyNameCaseInsensitive = true,
        ReadCommentHandling = JsonCommentHandling.Skip,
    };

    private readonly Dictionary<string, PathPack> _packs;

    public PackRegistry()
        : this(typeof(PackRegistry).Assembly)
    {
    }

    internal PackRegistry(Assembly assembly)
    {
        _packs = LoadEmbedded(assembly).ToDictionary(p => p.Id, StringComparer.OrdinalIgnoreCase);
    }

    /// <summary>Gets all packs, sorted by name.</summary>
    public IReadOnlyList<PathPack> All => _packs.Values.OrderBy(p => p.Name, StringComparer.Ordinal).ToList();

    /// <summary>Finds a pack by id.</summary>
    /// <param name="id">Pack id, e.g. "mcu".</param>
    /// <returns>The pack, or null.</returns>
    public PathPack? Get(string id) => _packs.GetValueOrDefault(id);

    /// <summary>Finds the actor behind a slug, if any pack lists them (keeps the endpoint bounded).</summary>
    /// <param name="slug">Actor slug, e.g. "chadwick-boseman".</param>
    /// <returns>The actor's name, or null.</returns>
    public string? FindActor(string slug) =>
        _packs.Values
            .SelectMany(p => p.Nodes.SelectMany(n => n.Introduces ?? []).Concat(p.Finale?.Introduces ?? []))
            .Select(c => c.Actor)
            .FirstOrDefault(a => Paths.Actors.Slug(a) == slug);

    /// <summary>Whether any pack lists this actor (keeps the library image endpoint bounded).</summary>
    /// <param name="name">Actor name, e.g. a library person's name; compared by slug.</param>
    /// <returns>True if a pack character is played by them.</returns>
    public bool HasActor(string name) => FindActor(Paths.Actors.Slug(name)) is not null;

    /// <summary>Whether any pack lists this title (keeps the artwork endpoint from being an open proxy).</summary>
    /// <param name="type">Movie or TV.</param>
    /// <param name="tmdb">TMDB id.</param>
    /// <returns>True if a pack node uses it.</returns>
    public bool HasTitle(NodeType type, int tmdb) =>
        _packs.Values.Any(p => p.Nodes.Any(n => n.Type == type && n.Tmdb == tmdb));

    /// <summary>Whether any pack curates this TMDB image (keeps the artwork endpoint bounded).</summary>
    /// <param name="file">TMDB image file name, e.g. "abc.jpg".</param>
    /// <returns>True if a pack uses it.</returns>
    public bool HasTmdbImage(string file) =>
        _packs.Values.Any(p => p.Finale?.Backdrop == file
            || p.Nodes.SelectMany(n => n.Introduces ?? []).Concat(p.Finale?.Introduces ?? []).Any(c => c.Image == file));

    /// <summary>
    /// A fingerprint of a pack's titles: SHA-256, as lowercase hex, of its node keys in pack order
    /// joined with "\n" (UTF-8). It changes when a node is added, removed, re-keyed or moved, so a
    /// client built for one version of a pack can tell that the server's differs.
    /// </summary>
    /// <param name="pack">The pack.</param>
    /// <returns>64 hex digits.</returns>
    public static string NodeKeysHash(PathPack pack)
    {
        ArgumentNullException.ThrowIfNull(pack);
        var keys = string.Join('\n', pack.Nodes.Select(n => n.Key));
        return Convert.ToHexStringLower(SHA256.HashData(Encoding.UTF8.GetBytes(keys)));
    }

    /// <summary>Parses and validates one pack.</summary>
    /// <param name="json">Pack JSON.</param>
    /// <returns>The pack.</returns>
    /// <exception cref="InvalidDataException">The pack is malformed or fails validation.</exception>
    public static PathPack Parse(Stream json)
    {
        PathPack? pack;
        try
        {
            pack = JsonSerializer.Deserialize<PathPack>(json, JsonOptions);
        }
        catch (JsonException ex)
        {
            throw new InvalidDataException($"Pack JSON is malformed: {ex.Message}", ex);
        }

        if (pack is null)
        {
            throw new InvalidDataException("Pack JSON is empty.");
        }

        var errors = PackValidator.Validate(pack);
        if (errors.Count > 0)
        {
            throw new InvalidDataException($"Pack '{pack.Id}' is invalid: {string.Join("; ", errors)}");
        }

        return pack;
    }

    private static IEnumerable<PathPack> LoadEmbedded(Assembly assembly)
    {
        foreach (var name in assembly.GetManifestResourceNames())
        {
            if (!name.StartsWith(ResourcePrefix, StringComparison.Ordinal)
                || !name.EndsWith(".json", StringComparison.Ordinal)
                || name.EndsWith("schema.json", StringComparison.Ordinal))
            {
                continue;
            }

            using var stream = assembly.GetManifestResourceStream(name)!;
            yield return Parse(stream);
        }
    }
}
