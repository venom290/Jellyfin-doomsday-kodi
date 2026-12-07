using Jellyfin.Data.Enums;
using Jellyfin.Database.Implementations.Entities;
using Jellyfin.Plugin.Doomsday.Packs;
using MediaBrowser.Controller.Entities;
using MediaBrowser.Controller.Entities.TV;
using MediaBrowser.Controller.Library;
using MediaBrowser.Model.Entities;

namespace Jellyfin.Plugin.Doomsday.Paths;

/// <summary>
/// Matches a pack's TMDB ids against the library as a given user sees it, and reads that
/// user's watch data. Everything is in-process: the HTTP API can't filter by a TMDB id value.
/// </summary>
public sealed class PathStateService
{
    private static readonly string TmdbKey = MetadataProvider.Tmdb.ToString();

    private readonly ILibraryManager _libraryManager;
    private readonly IUserDataManager _userDataManager;
    private readonly PackRegistry _packs;
    private readonly System.Collections.Concurrent.ConcurrentDictionary<string, (Guid? Id, DateTime At)> _people = new(StringComparer.OrdinalIgnoreCase);

    public PathStateService(ILibraryManager libraryManager, IUserDataManager userDataManager, PackRegistry packs)
    {
        _libraryManager = libraryManager;
        _userDataManager = userDataManager;
        _packs = packs;
    }

    /// <summary>Lists packs and their routes.</summary>
    /// <returns>Pack summaries.</returns>
    public IReadOnlyList<PackSummary> ListPacks() => _packs.All
        .Select(p => new PackSummary(
            p.Id,
            p.Name,
            p.Routes.Select(r => new RouteSummary(r.Key, r.Value.Name, r.Value.Description, r.Value.Keys.Count)).ToList(),
            p.Finale))
        .ToList();

    /// <summary>Builds the user's state for one route, or null if the pack or route doesn't exist.</summary>
    /// <param name="user">The Jellyfin user; library access and parental controls apply.</param>
    /// <param name="packId">Pack id.</param>
    /// <param name="routeId">Route id.</param>
    /// <returns>The route state.</returns>
    public PathState? GetState(User user, string packId, string routeId)
    {
        var pack = _packs.Get(packId);
        if (pack is null || !pack.Routes.TryGetValue(routeId, out var route))
        {
            return null;
        }

        var nodesByKey = pack.Nodes.ToDictionary(n => n.Key, StringComparer.Ordinal);
        var routeNodes = route.Keys.Select(k => nodesByKey[k]).ToList();

        // The finale is looked up with the nodes (same query), so clients can play it once it's owned.
        var tmdbIds = routeNodes.Select(n => n.Tmdb).ToList();
        if (pack.Finale?.Tmdb is int finaleTmdb)
        {
            tmdbIds.Add(finaleTmdb);
        }

        var owned = FindOwned(user, tmdbIds);
        Guid? finaleItemId = pack.Finale is { Tmdb: int ft } f && owned.TryGetValue((f.Type, ft), out var finaleItem) ? finaleItem.Id : null;

        // One batch read of watch data for every matched movie.
        var movies = owned.Values.Where(i => i is not Series).ToList();
        var movieData = movies.Count > 0 ? _userDataManager.GetUserDataBatch(movies, user) : [];

        var states = new List<NodeState>(routeNodes.Count);
        foreach (var node in routeNodes)
        {
            owned.TryGetValue((node.Type, node.Tmdb), out var item);
            states.Add(item switch
            {
                null => ToState(node, NodeStatus.Missing, null, null),
                Series series => SeriesState(user, node, series) with { Art = ArtworkOf(series) },
                _ => MovieState(node, item, movieData) with { Art = ArtworkOf(item) },
            });
        }

        for (var k = 0; k < states.Count; k++)
        {
            if (routeNodes[k].Introduces is { Count: > 0 } intro)
            {
                states[k] = states[k] with { Introduces = ResolveCharacters(intro) };
            }
        }

        var next = StatusRules.NextUp(states.Select(s => s.Status).ToList());
        var progress = new PathProgress(
            states.Count,
            states.Count(s => s.Status != NodeStatus.Missing),
            states.Count(s => s.Status == NodeStatus.Watched));

        return new PathState(
            pack.Id,
            new RouteSummary(routeId, route.Name, route.Description, route.Keys.Count),
            states,
            progress,
            next is int i ? states[i].Key : null,
            pack.Finale is null ? null : new FinaleState(pack.Finale) { ItemId = finaleItemId })
        {
            FinaleIntroduces = pack.Finale?.Introduces is { Count: > 0 } fi ? ResolveCharacters(fi) : null,
        };
    }

    /// <summary>
    /// The owned, playable items on a route in watch order: movies as themselves, and TV nodes as
    /// their episodes from just the node's seasons (adding a whole series would add every season).
    /// </summary>
    /// <param name="user">The Jellyfin user.</param>
    /// <param name="packId">Pack id.</param>
    /// <param name="routeId">Route id.</param>
    /// <returns>Item ids in order, or null if the pack or route doesn't exist.</returns>
    public IReadOnlyList<Guid>? GetPlayableItems(User user, string packId, string routeId)
    {
        var pack = _packs.Get(packId);
        if (pack is null || !pack.Routes.TryGetValue(routeId, out var route))
        {
            return null;
        }

        var nodesByKey = pack.Nodes.ToDictionary(n => n.Key, StringComparer.Ordinal);
        var routeNodes = route.Keys.Select(k => nodesByKey[k]).ToList();
        var owned = FindOwned(user, routeNodes.Select(n => n.Tmdb));

        var ids = new List<Guid>();
        foreach (var node in routeNodes)
        {
            if (!owned.TryGetValue((node.Type, node.Tmdb), out var item))
            {
                continue;
            }

            if (item is Series series)
            {
                ids.AddRange(GetEpisodes(user, node, series)
                    .OrderBy(e => e.ParentIndexNumber ?? 0)
                    .ThenBy(e => e.IndexNumber ?? 0)
                    .Select(e => e.Id));
            }
            else
            {
                ids.Add(item.Id);
            }
        }

        return ids;
    }

    private List<Episode> GetEpisodes(User user, PathNode node, Series series) =>
        _libraryManager.GetItemList(new InternalItemsQuery(user)
        {
            AncestorIds = [series.Id],
            IncludeItemTypes = [BaseItemKind.Episode],
            Recursive = true,
            IsVirtualItem = false,
        })
            .OfType<Episode>()
            .Where(e => node.Seasons is null || (e.ParentIndexNumber is int s && node.Seasons.Contains(s)))
            .ToList();

    private Dictionary<(NodeType Type, int Tmdb), BaseItem> FindOwned(User user, IEnumerable<int> tmdbIds)
    {
        var ids = tmdbIds.Select(id => id.ToString(System.Globalization.CultureInfo.InvariantCulture)).Distinct().ToArray();
        var items = _libraryManager.GetItemList(new InternalItemsQuery(user)
        {
            IncludeItemTypes = [BaseItemKind.Movie, BaseItemKind.Series],
            Recursive = true,
            IsVirtualItem = false,
            HasAnyProviderIds = new Dictionary<string, string[]> { [TmdbKey] = ids },
        });

        var result = new Dictionary<(NodeType, int), BaseItem>();
        foreach (var item in items)
        {
            if (!int.TryParse(item.GetProviderId(MetadataProvider.Tmdb), out var tmdb))
            {
                continue;
            }

            var type = item is Series ? NodeType.Tv : NodeType.Movie;

            // Several copies (e.g. 4K and 1080p) can share an id; keep the first.
            result.TryAdd((type, tmdb), item);
        }

        return result;
    }

    private static NodeState MovieState(PathNode node, BaseItem item, Dictionary<Guid, UserItemData> data)
    {
        data.TryGetValue(item.Id, out var d);
        var status = StatusRules.ForMovie(d?.Played ?? false, d?.PlaybackPositionTicks ?? 0);
        return ToState(node, status, item.Id, null);
    }

    private NodeState SeriesState(User user, PathNode node, Series series)
    {
        var episodes = GetEpisodes(user, node, series).ToList<BaseItem>();

        var data = episodes.Count > 0 ? _userDataManager.GetUserDataBatch(episodes, user) : [];
        var watched = 0;
        var resume = false;
        foreach (var ep in episodes)
        {
            if (data.TryGetValue(ep.Id, out var d))
            {
                watched += d.Played ? 1 : 0;
                resume |= !d.Played && d.PlaybackPositionTicks > 0;
            }
        }

        var status = StatusRules.ForSeasons(episodes.Count, watched, resume);
        return ToState(node, status, series.Id, new EpisodeProgress(watched, episodes.Count));
    }

    /// <summary>
    /// Portraits come from the library when it knows the actor (and has their photo); otherwise the
    /// client falls back to the artwork endpoint. Lookups are cached for an hour per actor.
    /// </summary>
    private List<CharacterState> ResolveCharacters(IReadOnlyList<PackCharacter> characters) =>
        characters.Select(c => new CharacterState(c.Name, c.Actor, c.Image is null ? PersonWithPhoto(c.Actor) : null, Actors.Slug(c.Actor)) { Image = c.Image }).ToList();

    private Guid? PersonWithPhoto(string actor)
    {
        if (_people.TryGetValue(actor, out var hit) && DateTime.UtcNow - hit.At < TimeSpan.FromHours(1))
        {
            return hit.Id;
        }

        var person = _libraryManager.GetPerson(actor);
        Guid? id = person is not null && person.HasImage(ImageType.Primary, 0) ? person.Id : null;
        _people[actor] = (id, DateTime.UtcNow);
        return id;
    }

    private static Artwork ArtworkOf(BaseItem item) =>
        new(item.HasImage(ImageType.Backdrop, 0), item.HasImage(ImageType.Logo, 0));

    private static NodeState ToState(PathNode node, NodeStatus status, Guid? itemId, EpisodeProgress? episodes) =>
        new(node.Key, node.Title, node.Year, node.Type, node.Group, node.Seasons, node.Tmdb, status, itemId, episodes);
}
