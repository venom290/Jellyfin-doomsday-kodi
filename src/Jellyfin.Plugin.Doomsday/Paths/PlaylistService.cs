using Jellyfin.Data.Enums;
using Jellyfin.Database.Implementations.Entities;
using Jellyfin.Plugin.Doomsday.Packs;
using MediaBrowser.Controller.Playlists;
using MediaBrowser.Model.Playlists;
using Microsoft.Extensions.Logging;

namespace Jellyfin.Plugin.Doomsday.Paths;

/// <summary>
/// Turns a route into a native Jellyfin playlist, so the watch order works on every client
/// (TVs, phones), not just in the map. Private to the user, rebuilt in full on each sync.
/// </summary>
public sealed class PlaylistService
{
    private readonly IPlaylistManager _playlistManager;
    private readonly PathStateService _paths;
    private readonly PackRegistry _packs;
    private readonly ILogger<PlaylistService> _logger;

    public PlaylistService(IPlaylistManager playlistManager, PathStateService paths, PackRegistry packs, ILogger<PlaylistService> logger)
    {
        _playlistManager = playlistManager;
        _paths = paths;
        _packs = packs;
        _logger = logger;
    }

    /// <summary>The playlist name for a route, e.g. "Marvel Cinematic Universe · Release order".</summary>
    /// <param name="pack">Pack.</param>
    /// <param name="route">Route.</param>
    /// <returns>Name.</returns>
    public static string PlaylistName(PathPack pack, PathRoute route)
    {
        ArgumentNullException.ThrowIfNull(pack);
        ArgumentNullException.ThrowIfNull(route);
        return $"{pack.Name} · {route.Name}";
    }

    /// <summary>
    /// Creates the user's playlist for a route, or replaces its contents if it already exists.
    /// The playlist is found again by name, so nothing extra is stored.
    /// </summary>
    /// <param name="user">The Jellyfin user.</param>
    /// <param name="packId">Pack id.</param>
    /// <param name="routeId">Route id.</param>
    /// <returns>The result, or null if the pack or route doesn't exist.</returns>
    public async Task<PlaylistSyncResult?> SyncAsync(User user, string packId, string routeId)
    {
        ArgumentNullException.ThrowIfNull(user);
        var pack = _packs.Get(packId);
        if (pack is null || !pack.Routes.TryGetValue(routeId, out var route))
        {
            return null;
        }

        var ids = _paths.GetPlayableItems(user, packId, routeId) ?? [];
        var name = PlaylistName(pack, route);
        if (ids.Count == 0)
        {
            return new PlaylistSyncResult(null, name, 0, PlaylistSyncOutcome.NothingOwned);
        }

        var existing = _playlistManager.GetPlaylists(user.Id)
            .FirstOrDefault(p => p.OwnerUserId == user.Id && string.Equals(p.Name, name, StringComparison.Ordinal));

        if (existing is not null)
        {
            await _playlistManager.UpdatePlaylist(new PlaylistUpdateRequest
            {
                Id = existing.Id,
                UserId = user.Id,
                Ids = ids,
            }).ConfigureAwait(false);
            _logger.LogInformation("Updated playlist {Name} for {User} with {Count} items", name, user.Username, ids.Count);
            return new PlaylistSyncResult(existing.Id, name, ids.Count, PlaylistSyncOutcome.Updated);
        }

        var created = await _playlistManager.CreatePlaylist(new PlaylistCreationRequest
        {
            Name = name,
            ItemIdList = ids,
            MediaType = MediaType.Video,
            UserId = user.Id,
            Public = false,
        }).ConfigureAwait(false);
        _logger.LogInformation("Created playlist {Name} for {User} with {Count} items", name, user.Username, ids.Count);
        return new PlaylistSyncResult(Guid.Parse(created.Id), name, ids.Count, PlaylistSyncOutcome.Created);
    }
}

/// <summary>What a playlist sync did.</summary>
[System.Text.Json.Serialization.JsonConverter(typeof(System.Text.Json.Serialization.JsonStringEnumConverter<PlaylistSyncOutcome>))]
public enum PlaylistSyncOutcome
{
    /// <summary>A new playlist was made.</summary>
    [System.Text.Json.Serialization.JsonStringEnumMemberName("created")]
    Created,

    /// <summary>The existing playlist's items were replaced.</summary>
    [System.Text.Json.Serialization.JsonStringEnumMemberName("updated")]
    Updated,

    /// <summary>The user owns nothing on this route yet, so no playlist was made.</summary>
    [System.Text.Json.Serialization.JsonStringEnumMemberName("nothingOwned")]
    NothingOwned,
}

/// <summary>Result of syncing a route's playlist.</summary>
/// <param name="PlaylistId">The playlist, if there is one.</param>
/// <param name="Name">Playlist name.</param>
/// <param name="ItemCount">Items in it.</param>
/// <param name="Outcome">What happened.</param>
public sealed record PlaylistSyncResult(Guid? PlaylistId, string Name, int ItemCount, PlaylistSyncOutcome Outcome);
