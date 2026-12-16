namespace Jellyfin.Plugin.Doomsday.Paths;

/// <summary>Pure rules that turn watch data into a node status. Kept free of Jellyfin types so they're easy to test.</summary>
public static class StatusRules
{
    /// <summary>Status of a movie the user owns.</summary>
    /// <param name="played">Whether Jellyfin marks it played.</param>
    /// <param name="positionTicks">Resume position.</param>
    /// <returns>The status.</returns>
    public static NodeStatus ForMovie(bool played, long positionTicks)
    {
        if (played)
        {
            return NodeStatus.Watched;
        }

        return positionTicks > 0 ? NodeStatus.InProgress : NodeStatus.Owned;
    }

    /// <summary>Status of a TV node from its episodes in the library.</summary>
    /// <param name="episodesOwned">Episodes of the node's seasons present in the library.</param>
    /// <param name="episodesWatched">How many of those are played.</param>
    /// <param name="anyResumePoint">Whether any unplayed episode has a resume point.</param>
    /// <returns>The status.</returns>
    public static NodeStatus ForSeasons(int episodesOwned, int episodesWatched, bool anyResumePoint)
    {
        if (episodesOwned == 0)
        {
            return NodeStatus.Missing;
        }

        if (episodesWatched >= episodesOwned)
        {
            return NodeStatus.Watched;
        }

        return episodesWatched > 0 || anyResumePoint ? NodeStatus.InProgress : NodeStatus.Owned;
    }

    /// <summary>
    /// Applies a by-hand "watched" mark: a marked title counts as watched, whether or not it's in
    /// the library. Jellyfin's own watch data wins when it already says watched.
    /// </summary>
    /// <param name="status">Status from the library.</param>
    /// <param name="marked">Whether the person marked the title as watched.</param>
    /// <returns>The status, and whether it's watched only because of the mark.</returns>
    public static (NodeStatus Status, bool ByHand) WithMark(NodeStatus status, bool marked) =>
        marked && status != NodeStatus.Watched ? (NodeStatus.Watched, true) : (status, false);

    /// <summary>The first node on a route the user can watch next: in progress first, then the first owned one.</summary>
    /// <param name="ordered">Statuses in route order.</param>
    /// <returns>Index of the next node, or null when nothing owned is left.</returns>
    public static int? NextUp(IReadOnlyList<NodeStatus> ordered)
    {
        ArgumentNullException.ThrowIfNull(ordered);
        for (var i = 0; i < ordered.Count; i++)
        {
            if (ordered[i] == NodeStatus.InProgress)
            {
                return i;
            }
        }

        for (var i = 0; i < ordered.Count; i++)
        {
            if (ordered[i] == NodeStatus.Owned)
            {
                return i;
            }
        }

        return null;
    }
}
