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
    private readonly ConcurrentDictionary<string, Lazy<Task<string?>>> _deriving = new();
    private readonly ConcurrentDictionary<string, DateTime> _deriveFailures = new();
    private readonly Lazy<bool> _canReencode;
    private readonly string? _folder;

    public ArtworkCache(IProviderManager providers, IHttpClientFactory http, ILogger<ArtworkCache> logger)
    {
        _providers = providers;
        _http = http;
        _logger = logger;
        _canReencode = new Lazy<bool>(ProbeImageEffects);
    }

    /// <summary>Initializes a new instance of the <see cref="ArtworkCache"/> class with its own cache folder (tests).</summary>
    internal ArtworkCache(IProviderManager providers, IHttpClientFactory http, ILogger<ArtworkCache> logger, string folder)
        : this(providers, http, logger)
    {
        _folder = folder;
    }

    private string Folder => _folder ?? Path.Combine(Plugin.Instance?.DataFolderPath ?? Path.GetTempPath(), "art");

    /// <summary>Gets a cached poster file for a title, fetching it the first time.</summary>
    /// <param name="type">Movie or TV.</param>
    /// <param name="tmdb">TMDB id.</param>
    /// <param name="ct">Cancellation.</param>
    /// <returns>Path to a JPEG, or null if none could be found.</returns>
    public Task<string?> GetPosterAsync(NodeType type, int tmdb, CancellationToken ct) =>
        GetAsync($"poster-{(type == NodeType.Tv ? "tv" : "movie")}-{tmdb}", TmdbImageSize.Poster, () => LookupPoster(type, tmdb, ct), ct);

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

    /// <summary>
    /// A greyscale copy of a cached image (a locked poster, an unmet character), made once and kept
    /// beside it as "&lt;key&gt;-gray.jpg". Clients that can't process images themselves (Kodi) use it.
    /// </summary>
    /// <param name="path">A file this cache returned.</param>
    /// <param name="ct">Cancellation.</param>
    /// <returns>Path to the greyscale JPEG, or <paramref name="path"/> itself when the copy can't be
    /// made (e.g. SkiaSharp isn't usable on this server): a coloured picture beats a broken one.</returns>
    public Task<string> GetGrayAsync(string path, CancellationToken ct)
    {
        ArgumentNullException.ThrowIfNull(path);
        var gray = Path.Combine(Path.GetDirectoryName(path) ?? Folder, Path.GetFileNameWithoutExtension(path) + GraySuffix + ".jpg");
        return DeriveAsync(path, gray, null, true, ct);
    }

    /// <summary>
    /// A library image (a person's photo) scaled down to a width and optionally greyscale, cached as
    /// "item-{id}-w{width}.jpg" or "item-{id}-w{width}-gray.jpg" and remade when the source changes.
    /// </summary>
    /// <param name="itemId">The library item the image belongs to.</param>
    /// <param name="source">The image file on the server.</param>
    /// <param name="width">Target width; pass a <see cref="SnapWidth"/> value so the cache stays small.</param>
    /// <param name="gray">Whether to make it greyscale.</param>
    /// <param name="ct">Cancellation.</param>
    /// <returns>Path to the JPEG, or <paramref name="source"/> itself when it can't be re-encoded.</returns>
    public Task<string> GetItemImageAsync(Guid itemId, string source, int width, bool gray, CancellationToken ct)
    {
        ArgumentNullException.ThrowIfNull(source);
        var key = string.Create(System.Globalization.CultureInfo.InvariantCulture, $"item-{itemId:N}-w{width}");
        var target = Path.Combine(Folder, key + (gray ? GraySuffix : string.Empty) + ".jpg");
        return DeriveAsync(source, target, width, gray, ct);
    }

    /// <summary>Rounds a requested width up to one of a few sizes, so callers can't fill the cache with variants.</summary>
    /// <param name="width">Requested width, or null for the default.</param>
    /// <returns>A width from <see cref="Widths"/>.</returns>
    public static int SnapWidth(int? width) =>
        width is int w ? Widths.FirstOrDefault(s => s >= w, Widths[^1]) : DefaultWidth;

    /// <summary>Gets the widths <see cref="SnapWidth"/> picks from.</summary>
    internal static int[] Widths { get; } = [80, 160, 240, 320, 480, 640, 960, 1280];

    /// <summary>Suffix of greyscale variants: "poster-movie-1726.jpg" becomes "poster-movie-1726-gray.jpg".</summary>
    internal const string GraySuffix = "-gray";

    private const int DefaultWidth = 480;

    private async Task<string?> LookupPoster(NodeType type, int tmdb, CancellationToken ct)
    {
        var ids = new Dictionary<string, string> { [MetadataProvider.Tmdb.ToString()] = tmdb.ToString(System.Globalization.CultureInfo.InvariantCulture) };
        IEnumerable<RemoteSearchResult> results = type == NodeType.Tv
            ? await _providers.GetRemoteSearchResults<Series, SeriesInfo>(new RemoteSearchQuery<SeriesInfo> { SearchInfo = new SeriesInfo { ProviderIds = ids } }, ct).ConfigureAwait(false)
            : await _providers.GetRemoteSearchResults<Movie, MovieInfo>(new RemoteSearchQuery<MovieInfo> { SearchInfo = new MovieInfo { ProviderIds = ids } }, ct).ConfigureAwait(false);
        return results.FirstOrDefault(r => r.ImageUrl is not null)?.ImageUrl;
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

    /// <summary>
    /// Re-encodes <paramref name="source"/> into <paramref name="target"/> once (again when the source
    /// is newer), one at a time per target. Never fails: on any error the answer is the source.
    /// </summary>
    private async Task<string> DeriveAsync(string source, string target, int? width, bool gray, CancellationToken ct)
    {
        if (IsUpToDate(target, source))
        {
            return target;
        }

        // A file SkiaSharp couldn't read fails the same way every time; try again after a day.
        if (!_canReencode.Value
            || (_deriveFailures.TryGetValue(target, out var failedAt) && DateTime.UtcNow - failedAt < TimeSpan.FromDays(1)))
        {
            return source;
        }

        // Shared by concurrent requests, so it doesn't take any one request's cancellation.
        var task = _deriving.GetOrAdd(target, _ => new Lazy<Task<string?>>(() => Task.Run(() => Reencode(source, target, width, gray)))).Value;
        _ = task.ContinueWith(_ => _deriving.TryRemove(target, out var _), TaskScheduler.Default);
        return await task.WaitAsync(ct).ConfigureAwait(false) ?? source;
    }

    private string? Reencode(string source, string target, int? width, bool gray)
    {
        try
        {
            var jpeg = ImageEffects.ToJpeg(File.ReadAllBytes(source), width, gray);
            Directory.CreateDirectory(Path.GetDirectoryName(target)!);
            var tmp = target + ".tmp";
            File.WriteAllBytes(tmp, jpeg);
            File.Move(tmp, target, overwrite: true);
            return target;
        }
#pragma warning disable CA1031 // The original image is always a fine answer.
        catch (Exception ex)
#pragma warning restore CA1031
        {
            _logger.LogWarning(ex, "Couldn't re-encode {File}; serving the original", Path.GetFileName(source));
            _deriveFailures[target] = DateTime.UtcNow;
            return null;
        }
    }

    private static bool IsUpToDate(string target, string source)
    {
        try
        {
            return File.Exists(target) && File.GetLastWriteTimeUtc(target) >= File.GetLastWriteTimeUtc(source);
        }
        catch (Exception ex) when (ex is IOException or UnauthorizedAccessException)
        {
            return false;
        }
    }

    /// <summary>
    /// Whether SkiaSharp works on this server: it's the server's copy, and a server without a working
    /// one (a missing native library) runs on without image processing. Checked once.
    /// </summary>
    private bool ProbeImageEffects()
    {
        try
        {
            ImageEffects.SelfTest();
            return true;
        }
#pragma warning disable CA1031 // Any failure means: serve originals.
        catch (Exception ex)
#pragma warning restore CA1031
        {
            _logger.LogWarning(ex, "SkiaSharp isn't usable on this server; greyscale artwork falls back to the originals");
            return false;
        }
    }
}
