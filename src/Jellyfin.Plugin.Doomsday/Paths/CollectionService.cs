using Jellyfin.Data.Enums;
using Jellyfin.Plugin.Doomsday.Covers;
using Jellyfin.Plugin.Doomsday.Packs;
using MediaBrowser.Controller.Collections;
using MediaBrowser.Controller.Entities;
using MediaBrowser.Controller.Entities.Movies;
using MediaBrowser.Controller.Library;
using MediaBrowser.Controller.Providers;
using MediaBrowser.Model.IO;
using Microsoft.Extensions.Logging;

namespace Jellyfin.Plugin.Doomsday.Paths;

/// <summary>
/// Turns a route into a Jellyfin collection that keeps the route's order. Collections are shared
/// by everyone on the server (each person sees the titles they have access to), so only people
/// allowed to manage collections can make one. Rebuilt in full on each sync.
/// </summary>
public sealed class CollectionService
{
    // BoxSet sorts its children unless DisplayOrder is "Default", which keeps the order they were added in.
    private static readonly string KeepOrder = ItemSortBy.Default.ToString();

    private readonly ICollectionManager _collectionManager;
    private readonly ILibraryManager _libraryManager;
    private readonly IProviderManager _providerManager;
    private readonly IFileSystem _fileSystem;
    private readonly PathStateService _paths;
    private readonly PackRegistry _packs;
    private readonly RouteCovers _covers;
    private readonly ILogger<CollectionService> _logger;

    public CollectionService(
        ICollectionManager collectionManager,
        ILibraryManager libraryManager,
        IProviderManager providerManager,
        IFileSystem fileSystem,
        PathStateService paths,
        PackRegistry packs,
        RouteCovers covers,
        ILogger<CollectionService> logger)
    {
        _collectionManager = collectionManager;
        _libraryManager = libraryManager;
        _providerManager = providerManager;
        _fileSystem = fileSystem;
        _paths = paths;
        _packs = packs;
        _covers = covers;
        _logger = logger;
    }

    /// <summary>
    /// Creates the collection for a route, or replaces its contents if it already exists, with
    /// the titles the given user can see. Found again by name, so nothing extra is stored.
    /// </summary>
    /// <param name="user">The user making it; their library access decides what goes in.</param>
    /// <param name="packId">Pack id.</param>
    /// <param name="routeId">Route id.</param>
    /// <returns>The result, or null if the pack or route doesn't exist.</returns>
    public async Task<PlaylistSyncResult?> SyncAsync(JellyfinUser user, string packId, string routeId)
    {
        ArgumentNullException.ThrowIfNull(user);
        var pack = _packs.Get(packId);
        if (pack is null || !pack.Routes.TryGetValue(routeId, out var route))
        {
            return null;
        }

        var name = PlaylistService.PlaylistName(pack, route);
        var items = (_paths.GetCollectionItems(user, packId, routeId) ?? [])
            .Select(_libraryManager.GetItemById)
            .OfType<BaseItem>()
            .ToList();
        if (items.Count == 0)
        {
            return new PlaylistSyncResult(null, name, 0, PlaylistSyncOutcome.NothingOwned);
        }

        var collection = FindCollection(name);
        var outcome = PlaylistSyncOutcome.Updated;
        if (collection is null)
        {
            // Locked so Jellyfin doesn't look the name up online and replace our metadata.
            collection = await _collectionManager.CreateCollectionAsync(new CollectionCreationOptions
            {
                Name = name,
                IsLocked = true,
                UserIds = [user.Id],
            }).ConfigureAwait(false);
            outcome = PlaylistSyncOutcome.Created;
        }

        // Edit the library's cached instance; a queued refresh saves that one and would undo changes
        // made to a copy.
        collection = _libraryManager.GetItemById(collection.Id) as BoxSet ?? collection;

        // Cover first, so the refresh below finds it in place instead of building a collage.
        await _covers.ApplyOnceAsync(collection, packId, routeId, CoverShape.Poster, CancellationToken.None).ConfigureAwait(false);

        collection.DisplayOrder = KeepOrder;
        collection.LinkedChildren = items.Select(LinkedChild.Create).ToArray();
        await collection.UpdateToRepositoryAsync(ItemUpdateType.MetadataEdit, CancellationToken.None).ConfigureAwait(false);

        // ForceSave writes collection.xml, which is what keeps the order across library scans.
        _providerManager.QueueRefresh(
            collection.Id,
            new MetadataRefreshOptions(new DirectoryService(_fileSystem)) { ForceSave = true },
            RefreshPriority.High);

        _logger.LogInformation("{Outcome} collection {Name} for {User} with {Count} items", outcome, name, user.Username, items.Count);
        return new PlaylistSyncResult(collection.Id, name, items.Count, outcome);
    }

    private BoxSet? FindCollection(string name) => _libraryManager
        .GetItemList(new InternalItemsQuery
        {
            IncludeItemTypes = [BaseItemKind.BoxSet],
            Recursive = true,
            Name = name,
        })
        .OfType<BoxSet>()
        .FirstOrDefault(b => string.Equals(b.Name, name, StringComparison.Ordinal));
}
