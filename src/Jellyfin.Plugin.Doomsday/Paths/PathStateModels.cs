using System.Diagnostics.CodeAnalysis;
using Jellyfin.Plugin.Doomsday.Packs;

namespace Jellyfin.Plugin.Doomsday.Paths;

/// <summary>A pack and its routes, for the route picker.</summary>
public sealed record PackSummary(string Id, string Name, IReadOnlyList<RouteSummary> Routes, PackFinale? Finale);

/// <summary>A route and how many nodes it has.</summary>
public sealed record RouteSummary(string Id, string Name, string? Description, int Count);

/// <summary>One user's view of one route.</summary>
public sealed record PathState(
    string PackId,
    RouteSummary Route,
    IReadOnlyList<NodeState> Nodes,
    PathProgress Progress,
    string? NextUpKey,
    FinaleState? Finale)
{
    /// <summary>Gets the characters the finale introduces, with portraits.</summary>
    public IReadOnlyList<CharacterState>? FinaleIntroduces { get; init; }
}

/// <summary>The pack's finale as one user sees it: every field of <see cref="PackFinale"/>, plus the
/// library item once the title is in the user's library.</summary>
public sealed record FinaleState : PackFinale
{
    /// <summary>Initializes a new instance of the <see cref="FinaleState"/> class.</summary>
    /// <param name="finale">The pack's finale.</param>
    [SetsRequiredMembers]
    public FinaleState(PackFinale finale)
        : base(finale)
    {
    }

    /// <summary>Gets the finale's library item (matched by TMDB id, like the nodes), so clients can
    /// play it; null while it isn't in the user's library.</summary>
    public Guid? ItemId { get; init; }
}

/// <summary>Counts for the progress bar.</summary>
public sealed record PathProgress(int Total, int Owned, int Watched);

/// <summary>One node with the user's status.</summary>
public sealed record NodeState(
    string Key,
    string Title,
    int Year,
    NodeType Type,
    string? Group,
    IReadOnlyList<int>? Seasons,
    int Tmdb,
    NodeStatus Status,
    Guid? ItemId,
    EpisodeProgress? Episodes)
{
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
