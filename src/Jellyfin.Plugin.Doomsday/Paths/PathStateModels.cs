using Jellyfin.Plugin.Doomsday.Packs;

namespace Jellyfin.Plugin.Doomsday.Paths;

/// <summary>A pack and its routes, for the route picker.</summary>
public sealed record PackSummary(string Id, string Name, IReadOnlyList<RouteSummary> Routes, PackFinale? Finale)
{
    /// <summary>Gets the short label for buttons and tabs.</summary>
    public required string ShortName { get; init; }

    /// <summary>Gets the accent colour and emblem.</summary>
    public required PackTheme Theme { get; init; }

    /// <summary>Gets how many distinct titles (movies and shows) the pack has.</summary>
    public required int Titles { get; init; }

    /// <summary>Gets the heading of the shelf it sits on, e.g. "Superheroes".</summary>
    public required string Category { get; init; }
}

/// <summary>A route and how many nodes it has.</summary>
public sealed record RouteSummary(string Id, string Name, string? Description, int Count)
{
    /// <summary>Gets a value indicating whether this is the user's own order rather than one of the pack's.</summary>
    public bool Custom { get; init; }

    /// <summary>Gets the pack route a custom order started from.</summary>
    public string? Base { get; init; }
}

/// <summary>One user's view of one route.</summary>
public sealed record PathState(
    string PackId,
    RouteSummary Route,
    IReadOnlyList<NodeState> Nodes,
    PathProgress Progress,
    string? NextUpKey,
    PackFinale? Finale)
{
    /// <summary>Gets the characters the finale introduces, with portraits.</summary>
    public IReadOnlyList<CharacterState>? FinaleIntroduces { get; init; }
}

/// <summary>Counts for the progress bar.</summary>
public sealed record PathProgress(int Total, int Owned, int Watched);

/// <summary>One node with the user's status.</summary>
public sealed record NodeState(
    string Key,
    string Title,
    int Year,
    [property: System.Text.Json.Serialization.JsonConverter(typeof(CamelCaseEnumConverter<NodeType>))] NodeType Type,
    string? Group,
    IReadOnlyList<int>? Seasons,
    int Tmdb,
    [property: System.Text.Json.Serialization.JsonConverter(typeof(CamelCaseEnumConverter<NodeStatus>))] NodeStatus Status,
    Guid? ItemId,
    EpisodeProgress? Episodes)
{
    /// <summary>
    /// Gets a value indicating whether the title counts as watched only because the person marked it
    /// by hand (seen somewhere else), rather than from Jellyfin's watch data.
    /// </summary>
    public bool MarkedWatched { get; init; }

    /// <summary>Gets which artwork the library has for this title (owned titles only).</summary>
    public Artwork? Art { get; init; }

    /// <summary>Gets the characters who first appear in this title (curated in the pack), with portraits.</summary>
    public IReadOnlyList<CharacterState>? Introduces { get; init; }
}

/// <summary>Artwork available from the library, served by Jellyfin's /Items/{id}/Images/{type}.</summary>
/// <param name="Backdrop">Has a backdrop (fan art) image.</param>
/// <param name="Logo">Has a transparent title logo.</param>
public sealed record Artwork(bool Backdrop, bool Logo);

/// <summary>Episode counts for a TV node.</summary>
public sealed record EpisodeProgress(int Watched, int Owned);
