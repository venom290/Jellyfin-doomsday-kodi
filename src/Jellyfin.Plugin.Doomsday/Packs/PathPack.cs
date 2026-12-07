using System.Text.Json.Serialization;

namespace Jellyfin.Plugin.Doomsday.Packs;

/// <summary>A franchise: its titles and the routes through them. See packs/schema.json.</summary>
public sealed record PathPack
{
    public required string Id { get; init; }

    public required string Name { get; init; }

    public required int Version { get; init; }

    public PackFinale? Finale { get; init; }

    public required IReadOnlyList<PathNode> Nodes { get; init; }

    public required IReadOnlyDictionary<string, PathRoute> Routes { get; init; }
}

/// <summary>One title on the map. A TV node can cover specific seasons.</summary>
public sealed record PathNode
{
    public required string Key { get; init; }

    public required int Tmdb { get; init; }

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

/// <summary>An ordering of node keys.</summary>
public sealed record PathRoute
{
    public required string Name { get; init; }

    public string? Description { get; init; }

    public required IReadOnlyList<string> Keys { get; init; }
}

/// <summary>The upcoming title a path builds toward.</summary>
public sealed record PackFinale
{
    public required string Title { get; init; }

    public int? Tmdb { get; init; }

    public required NodeType Type { get; init; }

    public required DateOnly ReleaseDate { get; init; }

    /// <summary>Gets the characters the finale introduces.</summary>
    public IReadOnlyList<PackCharacter>? Introduces { get; init; }

    /// <summary>Gets an optional TMDB image file (e.g. "abc.jpg") for the finale's background.</summary>
    public string? Backdrop { get; init; }
}

/// <summary>Media kind, matching TMDB's and Seerr's "movie" / "tv".</summary>
[JsonConverter(typeof(JsonStringEnumConverter<NodeType>))]
public enum NodeType
{
    [JsonStringEnumMemberName("movie")]
    Movie,

    [JsonStringEnumMemberName("tv")]
    Tv,
}
