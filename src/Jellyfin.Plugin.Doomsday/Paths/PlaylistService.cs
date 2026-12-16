using Jellyfin.Data.Enums;
using Jellyfin.Plugin.Doomsday.Covers;
using Jellyfin.Plugin.Doomsday.Packs;
using MediaBrowser.Controller.Library;
using MediaBrowser.Controller.Playlists;
using MediaBrowser.Model.Playlists;
using Microsoft.Extensions.Logging;

namespace Jellyfin.Plugin.Doomsday.Paths;

/// <summary>
/// Turns a route into a native Jellyfin playlist, so the watch order works on every client
/// (TVs, phones), not just in the map. Private to the user, rebuilt in full on each sync, with the
/// route's cover.
/// </summary>
public sealed class PlaylistService
{
    private readonly IPlaylistManager _playlistManager;
    private readonly PathStateService _paths;
    private readonly PackRegistry _packs;
    private readonly ILibraryManager _libraryManager;
    private readonly RouteCovers _covers;
    private readonly CustomRoutes _custom;
    private readonly ILogger<PlaylistService> _logger;

    public PlaylistService(IPlaylistManager playlistManager, PathStateService paths, PackRegistry packs, ILibraryManager libraryManager, RouteCovers covers, CustomRoutes custom, ILogger<PlaylistService> logger)
    {
        _custom = custom;
        _playlistManager = playlistManager;
        _paths = paths;
        _packs = packs;
        _libraryManager = libraryManager;
        _covers = covers;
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
    public async Task<PlaylistSyncResult?> SyncAsync(JellyfinUser user, string packId, string routeId)
    {
        ArgumentNullException.ThrowIfNull(user);
        var pack = _packs.Get(packId);
        if (pack is null || _paths.FindRoute(user.Id, pack, routeId) is not { } route)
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

        var outcome = PlaylistSyncOutcome.Updated;
        var playlistId = existing?.Id ?? Guid.Empty;
        if (existing is null)
        {
            // Made empty, so the cover goes on before Jellyfin has items to build a collage from.
            var created = await _playlistManager.CreatePlaylist(new PlaylistCreationRequest
            {
                Name = name,
                ItemIdList = [],
                MediaType = MediaType.Video,
                UserId = user.Id,
                Public = false,
            }).ConfigureAwait(false);
            playlistId = Guid.Parse(created.Id);
            outcome = PlaylistSyncOutcome.Created;
        }

        // Cover first: the refresh UpdatePlaylist queues then finds it in place and leaves it alone.
        if (_libraryManager.GetItemById(playlistId) is { } playlist)
        {
            var coverRoute = routeId == CustomRoutes.RouteId ? _custom.Get(user.Id, packId)?.Base ?? routeId : routeId;
            await _covers.ApplyOnceAsync(playlist, packId, coverRoute, CoverShape.Square, CancellationToken.None).ConfigureAwait(false);
        }

        await _playlistManager.UpdatePlaylist(new PlaylistUpdateRequest
        {
            Id = playlistId,
            UserId = user.Id,
            Ids = ids,
        }).ConfigureAwait(false);

        _logger.LogInformation("{Outcome} playlist {Name} for {User} with {Count} items", outcome, name, user.Username, ids.Count);
        return new PlaylistSyncResult(playlistId, name, ids.Count, outcome);
    }
}

/// <summary>What a playlist or collection sync did.</summary>
[System.Text.Json.Serialization.JsonConverter(typeof(CamelCaseEnumConverter<PlaylistSyncOutcome>))]
public enum PlaylistSyncOutcome
{
    /// <summary>A new playlist or collection was made.</summary>
    Created,

    /// <summary>The existing playlist's or collection's items were replaced.</summary>
    Updated,

    /// <summary>The user owns nothing on this route yet, so nothing was made.</summary>
    NothingOwned,
}

/// <summary>Result of syncing a route's playlist or collection.</summary>
/// <param name="PlaylistId">The playlist or collection, if there is one.</param>
/// <param name="Name">Its name.</param>
/// <param name="ItemCount">Items in it.</param>
/// <param name="Outcome">What happened.</param>
public sealed record PlaylistSyncResult(Guid? PlaylistId, string Name, int ItemCount, [property: System.Text.Json.Serialization.JsonConverter(typeof(CamelCaseEnumConverter<PlaylistSyncOutcome>))] PlaylistSyncOutcome Outcome);
