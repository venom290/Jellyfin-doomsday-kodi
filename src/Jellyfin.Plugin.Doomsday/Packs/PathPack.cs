using System.Text.Json.Serialization;

namespace Jellyfin.Plugin.Doomsday.Packs;

/// <summary>A franchise: its titles and the routes through them. See packs/schema.json.</summary>
public sealed record PathPack
{
    public required string Id { get; init; }

    public required string Name { get; init; }

    public required int Version { get; init; }

    /// <summary>Gets the short label for buttons and tabs, e.g. "MCU". Falls back to the name.</summary>
    public string? ShortName { get; init; }

    /// <summary>Gets how the franchise looks: accent colour and emblem.</summary>
    public PackTheme? Theme { get; init; }

    /// <summary>Gets which shelf the franchise sits on in lists, e.g. "superheroes" (see <see cref="PackCategories"/>).</summary>
    public string? Category { get; init; }

    /// <summary>Gets a rough popularity from 1 to 100; within a shelf, more popular franchises come first.</summary>
    public int Popularity { get; init; }

    public PackFinale? Finale { get; init; }

    public required IReadOnlyList<PathNode> Nodes { get; init; }

    public required IReadOnlyDictionary<string, PathRoute> Routes { get; init; }
}

/// <summary>One title on the map. A TV node can cover specific seasons.</summary>
public sealed record PathNode
{
    public required string Key { get; init; }

    public required int Tmdb { get; init; }

    /// <summary>Gets the IMDb id (e.g. "tt0371746"), for libraries identified without TMDB.</summary>
    public string? Imdb { get; init; }

    /// <summary>Gets TheTVDB series id (TV only), for libraries that use the TVDB provider.</summary>
    public int? Tvdb { get; init; }

    [JsonConverter(typeof(CamelCaseEnumConverter<NodeType>))]
    public required NodeType Type { get; init; }

    public IReadOnlyList<int>? Seasons { get; init; }

    public required string Title { get; init; }

    public required int Year { get; init; }

    public string? Group { get; init; }

    /// <summary>Gets the characters who first appear in this title, by release.</summary>
    public IReadOnlyList<PackCharacter>? Introduces { get; init; }
}

/// <summary>A character debut, curated in the pack.</summary>
/// <param name="Name">The name fans know, e.g. "Iron Man".</param>
/// <param name="Actor">Who plays them in the debut title; used for the portrait.</param>
/// <param name="Image">Optional TMDB image file (e.g. "abc.jpg") to use instead of the actor's
/// headshot, for characters better shown in costume.</param>
public sealed record PackCharacter(string Name, string Actor, string? Image = null);

/// <summary>A franchise's look in the app and on its header button.</summary>
/// <param name="Accent">Accent colour, "#rrggbb".</param>
/// <param name="Emblem">The name of an emblem in web/public/emblems (added with scripts/emblem.sh);
/// leave it out for Doomsday's own mask.</param>
public sealed record PackTheme(string Accent, string Emblem = PackTheme.DefaultEmblem)
{
    /// <summary>Doomsday's own mask, for packs that don't pick an emblem.</summary>
    public const string DefaultEmblem = "mask";

    /// <summary>The look used when a pack doesn't set one.</summary>
    public static readonly PackTheme Default = new("#e62429");

    /// <summary>Whether the plugin ships an emblem by this name.</summary>
    /// <param name="emblem">Emblem name, e.g. "skull-crack".</param>
    /// <returns>True if web/emblems/{emblem}.svg is embedded.</returns>
    public static bool EmblemExists(string? emblem) =>
        !string.IsNullOrEmpty(emblem) && typeof(PackTheme).Assembly.GetManifestResourceInfo($"web/emblems/{emblem}.svg") is not null;
}

/// <summary>An ordering of node keys.</summary>
public sealed record PathRoute
{
    public required string Name { get; init; }

    public string? Description { get; init; }

    /// <summary>Gets the line under the route's name on its covers, e.g. "IV, V, II, III, VI".
    /// Release and chronological routes have a default.</summary>
    public string? Tagline { get; init; }

    public required IReadOnlyList<string> Keys { get; init; }
}

/// <summary>The upcoming title a path builds toward.</summary>
public sealed record PackFinale
{
    public required string Title { get; init; }

    public int? Tmdb { get; init; }

    [JsonConverter(typeof(CamelCaseEnumConverter<NodeType>))]
    public required NodeType Type { get; init; }

    public required DateOnly ReleaseDate { get; init; }

    /// <summary>Gets the characters the finale introduces.</summary>
    public IReadOnlyList<PackCharacter>? Introduces { get; init; }

    /// <summary>Gets an optional TMDB image file (e.g. "abc.jpg") for the finale's background.</summary>
    public string? Backdrop { get; init; }

    /// <summary>Gets whether the finale releases on a streaming platform.</summary>
    public bool Streaming { get; init; }
}

/// <summary>Media kind, matching TMDB's and Seerr's "movie" / "tv".</summary>
[JsonConverter(typeof(CamelCaseEnumConverter<NodeType>))]
public enum NodeType
{
    Movie,

    Tv,
}
