using System.Collections.Concurrent;
using Jellyfin.Plugin.Doomsday.Packs;
using MediaBrowser.Controller.Entities;
using MediaBrowser.Controller.Entities.Movies;
using MediaBrowser.Controller.Entities.TV;
using MediaBrowser.Controller.Providers;
using MediaBrowser.Model.Entities;
using MediaBrowser.Model.Providers;
using Microsoft.Extensions.Logging;

namespace Jellyfin.Plugin.Doomsday.Artwork;

/// <summary>
/// Artwork for things that aren't in the library (a missing title's poster, an actor's photo).
/// Looks them up once through Jellyfin's own metadata providers (TMDB), downloads a small
/// version, and keeps it on disk, so browsers only ever talk to the Jellyfin server.
/// </summary>
public sealed class ArtworkCache
{
    private readonly IProviderManager _providers;
    private readonly IHttpClientFactory _http;
    private readonly ILogger<ArtworkCache> _logger;
    private readonly ConcurrentDictionary<string, Lazy<Task<string?>>> _inflight = new();
    private readonly ConcurrentDictionary<string, DateTime> _misses = new();

    public ArtworkCache(IProviderManager providers, IHttpClientFactory http, ILogger<ArtworkCache> logger)
    {
        _providers = providers;
        _http = http;
        _logger = logger;
    }

    private static string Folder => Path.Combine(Plugin.Instance?.DataFolderPath ?? Path.GetTempPath(), "art");

    /// <summary>Gets a cached poster file for a title, fetching it the first time.</summary>
    /// <param name="type">Movie or TV.</param>
    /// <param name="tmdb">TMDB id.</param>
    /// <param name="ct">Cancellation.</param>
    /// <returns>Path to a JPEG, or null if none could be found.</returns>
    public Task<string?> GetPosterAsync(NodeType type, int tmdb, CancellationToken ct) =>
        GetAsync($"poster-{(type == NodeType.Tv ? "tv" : "movie")}-{tmdb}", TmdbImageSize.Poster, () => LookupPoster(type, tmdb, ct), ct);

    /// <summary>
    /// Gets a cached backdrop for a title, fetching it the first time. Fills the hero and chapter
    /// cards when you don't own a title from them yet.
    /// </summary>
    /// <param name="type">Movie or TV.</param>
    /// <param name="tmdb">TMDB id.</param>
    /// <param name="ct">Cancellation.</param>
    /// <returns>Path to a JPEG, or null if none could be found.</returns>
    public Task<string?> GetBackdropAsync(NodeType type, int tmdb, CancellationToken ct) =>
        GetAsync($"backdrop-{(type == NodeType.Tv ? "tv" : "movie")}-{tmdb}", TmdbImageSize.Backdrop, () => LookupBackdrop(type, tmdb, ct), ct);

    /// <summary>Gets a cached headshot for an actor, fetching it the first time.</summary>
    /// <param name="actor">Actor name.</param>
    /// <param name="ct">Cancellation.</param>
    /// <returns>Path to a JPEG, or null if none could be found.</returns>
    public Task<string?> GetPersonAsync(string actor, CancellationToken ct) =>
        GetAsync("person-" + Paths.Actors.Slug(actor), TmdbImageSize.Profile, async () =>
        {
            var results = await _providers.GetRemoteSearchResults<Person, PersonLookupInfo>(
                new RemoteSearchQuery<PersonLookupInfo> { SearchInfo = new PersonLookupInfo { Name = actor } }, ct).ConfigureAwait(false);
            // Prefer an exact name match; TMDB search also returns similar names.
            var list = results.Where(r => r.ImageUrl is not null).ToList();
            return (list.FirstOrDefault(r => string.Equals(r.Name, actor, StringComparison.OrdinalIgnoreCase)) ?? list.FirstOrDefault())?.ImageUrl;
        }, ct);

    /// <summary>Gets a cached copy of a TMDB image file a pack curates (e.g. the finale's backdrop).</summary>
    /// <param name="file">Bare TMDB file name; callers check it's one a pack lists.</param>
    /// <param name="ct">Cancellation.</param>
    /// <returns>Path to the image, or null if it couldn't be downloaded.</returns>
    public Task<string?> GetTmdbImageAsync(string file, CancellationToken ct) =>
        GetAsync("tmdb-" + Path.GetFileNameWithoutExtension(file), TmdbImageSize.Backdrop, () => Task.FromResult<string?>(TmdbImages.FileUrl(file, TmdbImageSize.Backdrop)), ct);

    private async Task<string?> LookupPoster(NodeType type, int tmdb, CancellationToken ct)
    {
        var ids = new Dictionary<string, string> { [MetadataProvider.Tmdb.ToString()] = tmdb.ToString(System.Globalization.CultureInfo.InvariantCulture) };
        IEnumerable<RemoteSearchResult> results = type == NodeType.Tv
            ? await _providers.GetRemoteSearchResults<Series, SeriesInfo>(new RemoteSearchQuery<SeriesInfo> { SearchInfo = new SeriesInfo { ProviderIds = ids } }, ct).ConfigureAwait(false)
            : await _providers.GetRemoteSearchResults<Movie, MovieInfo>(new RemoteSearchQuery<MovieInfo> { SearchInfo = new MovieInfo { ProviderIds = ids } }, ct).ConfigureAwait(false);
        return results.FirstOrDefault(r => r.ImageUrl is not null)?.ImageUrl;
    }

    private async Task<string?> LookupBackdrop(NodeType type, int tmdb, CancellationToken ct)
    {
        // Image providers work from an item's provider ids, so a throwaway item that isn't in the
        // library is enough to ask TMDB for its backdrops.
        BaseItem item = type == NodeType.Tv ? new Series() : new Movie();
        item.SetProviderId(MetadataProvider.Tmdb, tmdb.ToString(System.Globalization.CultureInfo.InvariantCulture));
        var images = await _providers.GetAvailableRemoteImages(
            item,
            new RemoteImageQuery("TheMovieDb") { ImageType = ImageType.Backdrop, IncludeAllLanguages = true, IncludeDisabledProviders = true },
            ct).ConfigureAwait(false);
        // Textless backdrops first (no title baked in), then the best rated.
        return images
            .OrderBy(i => string.IsNullOrEmpty(i.Language) ? 0 : 1)
            .ThenByDescending(i => i.CommunityRating ?? 0)
            .FirstOrDefault()?.Url;
    }

    /// <summary>Shared fetch-once logic: disk first, then a single in-flight lookup per key.</summary>
    internal Task<string?> GetAsync(string key, TmdbImageSize size, Func<Task<string?>> lookup, CancellationToken ct)
    {
        var path = Path.Combine(Folder, key + ".jpg");
        if (File.Exists(path))
        {
            return Task.FromResult<string?>(path);
        }

        // Don't hammer TMDB for things that don't exist; retry misses after a day.
        if (_misses.TryGetValue(key, out var missedAt) && DateTime.UtcNow - missedAt < TimeSpan.FromDays(1))
        {
            return Task.FromResult<string?>(null);
        }

        var task = _inflight.GetOrAdd(key, _ => new Lazy<Task<string?>>(() => FetchAsync(key, path, size, lookup, ct))).Value;
        _ = task.ContinueWith(_ => _inflight.TryRemove(key, out var _), TaskScheduler.Default);
        return task;
    }

    private async Task<string?> FetchAsync(string key, string path, TmdbImageSize size, Func<Task<string?>> lookup, CancellationToken ct)
    {
        try
        {
            var url = await lookup().ConfigureAwait(false);
            if (url is null)
            {
                _misses[key] = DateTime.UtcNow;
                return null;
            }

            using var client = _http.CreateClient();
            var bytes = await client.GetByteArrayAsync(new Uri(TmdbImages.Resize(url, size)), ct).ConfigureAwait(false);
            Directory.CreateDirectory(Folder);
            var tmp = path + ".tmp";
            await File.WriteAllBytesAsync(tmp, bytes, ct).ConfigureAwait(false);
            File.Move(tmp, path, overwrite: true);
            return path;
        }
#pragma warning disable CA1031 // A missing picture must never fail the page.
        catch (Exception ex) when (ex is not OperationCanceledException)
#pragma warning restore CA1031
        {
            _logger.LogInformation(ex, "No artwork for {Key}", key);
            _misses[key] = DateTime.UtcNow;
            return null;
        }
    }
}
