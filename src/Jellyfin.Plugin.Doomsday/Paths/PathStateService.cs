using Jellyfin.Data.Enums;
using Jellyfin.Plugin.Doomsday.Packs;
using MediaBrowser.Controller.Entities;
using MediaBrowser.Controller.Entities.TV;
using MediaBrowser.Controller.Library;
using MediaBrowser.Model.Entities;

namespace Jellyfin.Plugin.Doomsday.Paths;

/// <summary>
/// Matches a pack's titles against the library as a given user sees it (see <see cref="LibraryMatcher"/>),
/// and reads that user's watch data. Everything is in-process: the HTTP API can't filter by provider id values.
/// </summary>
public sealed class PathStateService
{
    private readonly ILibraryManager _libraryManager;
    private readonly IUserDataManager _userDataManager;
    private readonly PackRegistry _packs;
    private readonly CustomRoutes _custom;
    private readonly WatchedElsewhere _marks;
    private readonly System.Collections.Concurrent.ConcurrentDictionary<string, (Guid? Id, DateTime At)> _people = new(StringComparer.OrdinalIgnoreCase);

    public PathStateService(ILibraryManager libraryManager, IUserDataManager userDataManager, PackRegistry packs, CustomRoutes custom, WatchedElsewhere marks)
    {
        _marks = marks;
        _libraryManager = libraryManager;
        _userDataManager = userDataManager;
        _packs = packs;
        _custom = custom;
    }

    /// <summary>Lists packs and their routes, with the user's own order last where they made one.</summary>
    /// <param name="userId">Jellyfin user id, for their own orders; null for the packs' routes only.</param>
    /// <returns>Pack summaries.</returns>
    public IReadOnlyList<PackSummary> ListPacks(Guid? userId = null) => _packs.All
        .Where(p => IsVisible(p.Id))
        .Select(p => new PackSummary(
            p.Id,
            p.Name,
            [
                .. p.Routes.Select(r => new RouteSummary(r.Key, r.Value.Name, r.Value.Description, r.Value.Keys.Count)),
                .. userId is { } id && _custom.GetRoute(id, p) is { } mine
                    ? [Summary(CustomRoutes.RouteId, mine) with { Base = _custom.Get(id, p.Id)?.Base }]
                    : Array.Empty<RouteSummary>(),
            ],
            p.Finale)
        {
            ShortName = p.ShortName ?? p.Name,
            Theme = p.Theme ?? PackTheme.Default,
            Titles = p.Nodes.Select(n => (n.Type, n.Tmdb)).Distinct().Count(),
            Category = PackCategories.Label(p.Category),
        })
        .ToList();

    /// <summary>
    /// A route of a pack as the user sees it: one of the pack's own, or their own order
    /// (<see cref="CustomRoutes.RouteId"/>). Null if there's no such route.
    /// </summary>
    /// <param name="userId">Jellyfin user id.</param>
    /// <param name="pack">The pack.</param>
    /// <param name="routeId">Route id.</param>
    /// <returns>The route, or null.</returns>
    public PathRoute? FindRoute(Guid userId, PathPack pack, string routeId)
    {
        ArgumentNullException.ThrowIfNull(pack);
        return routeId == CustomRoutes.RouteId
            ? _custom.GetRoute(userId, pack)
            : pack.Routes.GetValueOrDefault(routeId);
    }

    /// <summary>Whether a pack is shown on this server (admins can hide franchises).</summary>
    /// <param name="packId">Pack id.</param>
    /// <returns>False if an admin hid it.</returns>
    public static bool IsVisible(string packId) =>
        !(Plugin.Instance?.Configuration.HiddenPacks.Contains(packId, StringComparer.OrdinalIgnoreCase) ?? false);

    /// <summary>Counts, per pack, how many of its titles the user has in the library (for the franchise picker).</summary>
    /// <param name="user">The Jellyfin user; library access and parental controls apply.</param>
    /// <returns>Owned title counts by pack id.</returns>
    public IReadOnlyDictionary<string, int> CountOwned(JellyfinUser user) =>
        _packs.All.Where(p => IsVisible(p.Id)).ToDictionary(p => p.Id, p => FindOwned(user, p.Nodes).Count, StringComparer.Ordinal);

    /// <summary>Builds the user's state for one route, or null if the pack or route doesn't exist.</summary>
    /// <param name="user">The Jellyfin user; library access and parental controls apply.</param>
    /// <param name="packId">Pack id.</param>
    /// <param name="routeId">Route id.</param>
    /// <returns>The route state.</returns>
    public PathState? GetState(JellyfinUser user, string packId, string routeId)
    {
        var pack = _packs.Get(packId);
        if (pack is null || !IsVisible(pack.Id) || FindRoute(user.Id, pack, routeId) is not { } route)
        {
            return null;
        }

        var nodesByKey = pack.Nodes.ToDictionary(n => n.Key, StringComparer.Ordinal);
        var routeNodes = route.Keys.Select(k => nodesByKey[k]).ToList();
        var owned = FindOwned(user, routeNodes);

        // One batch read of watch data for every matched movie.
        var movies = owned.Values.Where(i => i is not Series).ToList();
        var movieData = UserDataFor(movies, user);

        var states = new List<NodeState>(routeNodes.Count);
        foreach (var node in routeNodes)
        {
            owned.TryGetValue((node.Type, node.Tmdb), out var item);
            states.Add(item switch
            {
                null => ToState(node, NodeStatus.Missing, null, null),
                Series series => SeriesState(user, node, series),
                _ => MovieState(node, item, movieData) with { Art = ArtworkOf(item) },
            });
        }

        var marked = _marks.For(user.Id);
        for (var k = 0; k < states.Count; k++)
        {
            var (status, byHand) = StatusRules.WithMark(states[k].Status, marked.Contains(WatchedElsewhere.TitleId(routeNodes[k])));
            if (byHand)
            {
                states[k] = states[k] with { Status = status, MarkedWatched = true };
            }

            if (routeNodes[k].Introduces is { Count: > 0 } intro)
            {
                states[k] = states[k] with { Introduces = ResolveCharacters(intro) };
            }
        }

        var next = StatusRules.NextUp(states.Select(s => s.Status).ToList());
        var progress = new PathProgress(
            states.Count,
            states.Count(s => s.ItemId is not null),
            states.Count(s => s.Status == NodeStatus.Watched));

        return new PathState(
            pack.Id,
            Summary(routeId, route),
            states,
            progress,
            next is int i ? states[i].Key : null,
            pack.Finale)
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
    public IReadOnlyList<Guid>? GetPlayableItems(JellyfinUser user, string packId, string routeId) =>
        GetRouteItems(user, packId, routeId, (node, series) => GetEpisodes(user, node, series)
            .OrderBy(e => e.ParentIndexNumber ?? 0)
            .ThenBy(e => e.IndexNumber ?? 0));

    /// <summary>
    /// The owned items on a route in watch order, as a collection shows them: movies, and TV nodes
    /// as their seasons (or the whole series for a node that doesn't name seasons).
    /// </summary>
    /// <param name="user">The Jellyfin user.</param>
    /// <param name="packId">Pack id.</param>
    /// <param name="routeId">Route id.</param>
    /// <returns>Item ids in order, or null if the pack or route doesn't exist.</returns>
    public IReadOnlyList<Guid>? GetCollectionItems(JellyfinUser user, string packId, string routeId) =>
        GetRouteItems(user, packId, routeId, (node, series) => node.Seasons is null
            ? [series]
            : _libraryManager.GetItemList(new InternalItemsQuery(user)
            {
                AncestorIds = [series.Id],
                IncludeItemTypes = [BaseItemKind.Season],
                Recursive = true,
                IsVirtualItem = false,
            })
                .OfType<Season>()
                .Where(season => season.IndexNumber is int n && node.Seasons.Contains(n))
                .OrderBy(season => season.IndexNumber));

    private List<Guid>? GetRouteItems(JellyfinUser user, string packId, string routeId, Func<PathNode, Series, IEnumerable<BaseItem>> expandSeries)
    {
        var pack = _packs.Get(packId);
        if (pack is null || !IsVisible(pack.Id) || FindRoute(user.Id, pack, routeId) is not { } route)
        {
            return null;
        }

        var nodesByKey = pack.Nodes.ToDictionary(n => n.Key, StringComparer.Ordinal);
        var routeNodes = route.Keys.Select(k => nodesByKey[k]).ToList();
        var owned = FindOwned(user, routeNodes);

        var ids = new List<Guid>();
        foreach (var node in routeNodes)
        {
            if (!owned.TryGetValue((node.Type, node.Tmdb), out var item))
            {
                continue;
            }

            if (item is Series series)
            {
                ids.AddRange(expandSeries(node, series).Select(i => i.Id));
            }
            else
            {
                ids.Add(item.Id);
            }
        }

        // A title can only be in a playlist or collection once, even if a route lists it twice.
        return ids.Distinct().ToList();
    }

    private List<Episode> GetEpisodes(JellyfinUser user, PathNode node, Series series) =>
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

    /// <summary>Reads the user's watch data for these items, keyed by item id.</summary>
    private Dictionary<Guid, UserItemData> UserDataFor(IReadOnlyList<BaseItem> items, JellyfinUser user)
    {
        if (items.Count == 0)
        {
            return new Dictionary<Guid, UserItemData>();
        }

#if JELLYFIN_10
        // Jellyfin 10.x has no batch read.
        var data = new Dictionary<Guid, UserItemData>();
        foreach (var item in items)
        {
            if (!data.ContainsKey(item.Id) && _userDataManager.GetUserData(user, item) is { } d)
            {
                data[item.Id] = d;
            }
        }

        return data;
#else
        return _userDataManager.GetUserDataBatch(items, user);
#endif
    }

    private Dictionary<(NodeType Type, int Tmdb), BaseItem> FindOwned(JellyfinUser user, IReadOnlyList<PathNode> nodes)
    {
        var matcher = new LibraryMatcher(nodes);
        var result = new Dictionary<(NodeType, int), BaseItem>();

#if JELLYFIN_10
        // Jellyfin 10.x can only filter by one id per provider, so match every movie and show here.
        // That covers unidentified titles too.
        AddMatches(_libraryManager.GetItemList(new InternalItemsQuery(user)
        {
            IncludeItemTypes = [BaseItemKind.Movie, BaseItemKind.Series],
            Recursive = true,
            IsVirtualItem = false,
        }));
        return result;
#else
        // One query for everything identified by TMDB, IMDb or TVDB (the filter ORs them).
        var identified = _libraryManager.GetItemList(new InternalItemsQuery(user)
        {
            IncludeItemTypes = [BaseItemKind.Movie, BaseItemKind.Series],
            Recursive = true,
            IsVirtualItem = false,
            HasAnyProviderIds = matcher.ProviderIdFilter,
        });
        AddMatches(identified);

        // Titles still missing may sit in the library unidentified; look for them by title and year.
        var wanted = nodes.Select(n => (n.Type, n.Tmdb)).Distinct().Count();
        if (result.Count < wanted)
        {
            AddMatches(_libraryManager.GetItemList(new InternalItemsQuery(user)
            {
                IncludeItemTypes = [BaseItemKind.Movie, BaseItemKind.Series],
                Recursive = true,
                IsVirtualItem = false,
                HasTmdbId = false,
                HasImdbId = false,
                Years = matcher.TitleYears,
            }));
        }

        return result;
#endif

        void AddMatches(IEnumerable<BaseItem> items)
        {
            foreach (var item in items)
            {
                var type = item is Series ? NodeType.Tv : NodeType.Movie;
                if (matcher.Match(type, item.ProviderIds, item.Name, item.OriginalTitle, item.ProductionYear) is int tmdb)
                {
                    // Several copies (e.g. 4K and 1080p) can be the same title; keep the first.
                    result.TryAdd((type, tmdb), item);
                }
            }
        }
    }

    private static NodeState MovieState(PathNode node, BaseItem item, Dictionary<Guid, UserItemData> data)
    {
        data.TryGetValue(item.Id, out var d);
        var status = StatusRules.ForMovie(d?.Played ?? false, d?.PlaybackPositionTicks ?? 0);
        return ToState(node, status, item.Id, null);
    }

    private NodeState SeriesState(JellyfinUser user, PathNode node, Series series)
    {
        var episodes = GetEpisodes(user, node, series).ToList<BaseItem>();
        if (episodes.Count == 0)
        {
            // The show is here but none of this node's seasons are, so it's missing like any other title:
            // no item, so it isn't counted as owned and doesn't link to the show.
            return ToState(node, NodeStatus.Missing, null, null);
        }

        var data = UserDataFor(episodes, user);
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
        return ToState(node, status, series.Id, new EpisodeProgress(watched, episodes.Count)) with { Art = ArtworkOf(series) };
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

    private static RouteSummary Summary(string id, PathRoute route) =>
        new(id, route.Name, route.Description, route.Keys.Count) { Custom = id == CustomRoutes.RouteId };

    private static Artwork ArtworkOf(BaseItem item) =>
        new(item.HasImage(ImageType.Backdrop, 0), item.HasImage(ImageType.Logo, 0));

    private static NodeState ToState(PathNode node, NodeStatus status, Guid? itemId, EpisodeProgress? episodes) =>
        new(node.Key, node.Title, node.Year, node.Type, node.Group, node.Seasons, node.Tmdb, status, itemId, episodes);
}
