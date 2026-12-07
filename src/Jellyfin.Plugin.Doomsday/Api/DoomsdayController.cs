using System.Net.Mime;
using System.Reflection;
using Jellyfin.Plugin.Doomsday.Artwork;
using Jellyfin.Plugin.Doomsday.Packs;
using Jellyfin.Plugin.Doomsday.Paths;
using MediaBrowser.Controller.Entities;
using MediaBrowser.Controller.Library;
using MediaBrowser.Model.Entities;
using Microsoft.AspNetCore.Authorization;
using Microsoft.AspNetCore.Http;
using Microsoft.AspNetCore.Mvc;
using Microsoft.AspNetCore.StaticFiles;

namespace Jellyfin.Plugin.Doomsday.Api;

/// <summary>
/// Serves the map web app and its JSON API under /Doomsday.
/// </summary>
[ApiController]
[Route("Doomsday")]
public class DoomsdayController : ControllerBase
{
    private const string WebPrefix = "web/";
    private const string GrayEffect = "gray";
    private static readonly Assembly PluginAssembly = typeof(DoomsdayController).Assembly;
    private static readonly FileExtensionContentTypeProvider ContentTypes = new();
    private static readonly HashSet<string> WebResources = PluginAssembly
        .GetManifestResourceNames()
        .Where(n => n.StartsWith(WebPrefix, StringComparison.Ordinal))
        .ToHashSet(StringComparer.Ordinal);

    private readonly IUserManager _userManager;
    private readonly ILibraryManager _libraryManager;
    private readonly PathStateService _paths;
    private readonly PlaylistService _playlists;
    private readonly ArtworkCache _artwork;
    private readonly PackRegistry _packs;

    public DoomsdayController(IUserManager userManager, ILibraryManager libraryManager, PathStateService paths, PlaylistService playlists, ArtworkCache artwork, PackRegistry packs)
    {
        _userManager = userManager;
        _libraryManager = libraryManager;
        _paths = paths;
        _playlists = playlists;
        _artwork = artwork;
        _packs = packs;
    }

    /// <summary>
    /// The plugin's version, API level and optional features, with a fingerprint of each pack's
    /// titles. Anonymous, so clients can check what the server offers before signing in.
    /// </summary>
    /// <returns>Version information.</returns>
    [HttpGet("api/version")]
    [AllowAnonymous]
    [Produces(MediaTypeNames.Application.Json)]
    [ProducesResponseType(StatusCodes.Status200OK)]
    public ActionResult<VersionResponse> GetVersion() =>
        VersionResponse.Create(PluginAssembly.GetName().Version?.ToString() ?? "0.0.0.0", _packs.All);

    /// <summary>
    /// Poster for a pack title, including ones the user doesn't own, fetched once via Jellyfin's
    /// TMDB provider and cached on the server. Anonymous so plain &lt;img&gt; tags work; limited to
    /// titles that appear in a pack.
    /// </summary>
    /// <param name="type">"movie" or "tv".</param>
    /// <param name="tmdb">TMDB id.</param>
    /// <param name="fx">Optional effect: "gray" for a greyscale copy.</param>
    /// <param name="ct">Cancellation.</param>
    /// <returns>The image.</returns>
    [HttpGet("api/art/poster/{type}/{tmdb:int}")]
    [AllowAnonymous]
    [ProducesResponseType(StatusCodes.Status200OK)]
    [ProducesResponseType(StatusCodes.Status404NotFound)]
    public async Task<IActionResult> GetPoster(string type, int tmdb, [FromQuery] string? fx, CancellationToken ct)
    {
        var kind = type.Equals("tv", StringComparison.OrdinalIgnoreCase) ? NodeType.Tv : NodeType.Movie;
        if (!_packs.HasTitle(kind, tmdb))
        {
            return NotFound();
        }

        var file = await _artwork.GetPosterAsync(kind, tmdb, ct).ConfigureAwait(false);
        if (file is null)
        {
            return NotFound();
        }

        return await CachedImage(file, MediaTypeNames.Image.Jpeg, fx, ct).ConfigureAwait(false);
    }

    /// <summary>
    /// Creates or refreshes the signed-in user's private playlist for a route, in route order,
    /// with only the titles they own. Safe to call repeatedly.
    /// </summary>
    /// <param name="packId">Pack id.</param>
    /// <param name="routeId">Route id.</param>
    /// <returns>The playlist and what changed.</returns>
    [HttpPost("api/packs/{packId}/routes/{routeId}/playlist")]
    [Authorize]
    [Produces(MediaTypeNames.Application.Json)]
    [ProducesResponseType(StatusCodes.Status200OK)]
    [ProducesResponseType(StatusCodes.Status401Unauthorized)]
    [ProducesResponseType(StatusCodes.Status404NotFound)]
    public async Task<ActionResult<PlaylistSyncResult>> SyncPlaylist(string packId, string routeId)
    {
        var userId = User.GetJellyfinUserId();
        var user = userId is null ? null : _userManager.GetUserById(userId.Value);
        if (user is null)
        {
            return Unauthorized();
        }

        var result = await _playlists.SyncAsync(user, packId, routeId).ConfigureAwait(false);
        return result is null ? NotFound() : result;
    }

    /// <summary>Lists the available packs and their routes.</summary>
    /// <returns>Pack summaries.</returns>
    [HttpGet("api/packs")]
    [Authorize]
    [Produces(MediaTypeNames.Application.Json)]
    [ProducesResponseType(StatusCodes.Status200OK)]
    public ActionResult<IReadOnlyList<PackSummary>> GetPacks() => Ok(_paths.ListPacks());

    /// <summary>Headshot for an actor listed in a pack, cached on the server.</summary>
    /// <param name="slug">Actor slug, e.g. "chadwick-boseman".</param>
    /// <param name="fx">Optional effect: "gray" for a greyscale copy.</param>
    /// <param name="ct">Cancellation.</param>
    /// <returns>The image.</returns>
    [HttpGet("api/art/person/{slug}")]
    [AllowAnonymous]
    [ProducesResponseType(StatusCodes.Status200OK)]
    [ProducesResponseType(StatusCodes.Status404NotFound)]
    public async Task<IActionResult> GetPerson(string slug, [FromQuery] string? fx, CancellationToken ct)
    {
        var actor = _packs.FindActor(slug);
        if (actor is null)
        {
            return NotFound();
        }

        var file = await _artwork.GetPersonAsync(actor, ct).ConfigureAwait(false);
        if (file is null)
        {
            return NotFound();
        }

        return await CachedImage(file, MediaTypeNames.Image.Jpeg, fx, ct).ConfigureAwait(false);
    }

    /// <summary>
    /// A library person's photo, scaled down and optionally greyscale, for clients that can't process
    /// images themselves (unmet characters are shown in grey). Anonymous like Jellyfin's own image
    /// endpoints, and limited to people who play a character in a pack.
    /// </summary>
    /// <param name="itemId">The person's library item id (a character's PersonId).</param>
    /// <param name="fx">Optional effect: "gray" for a greyscale copy.</param>
    /// <param name="width">Width in pixels; rounded up to one of a few sizes.</param>
    /// <param name="ct">Cancellation.</param>
    /// <returns>The image.</returns>
    [HttpGet("api/art/item/{itemId:guid}/primary")]
    [AllowAnonymous]
    [ProducesResponseType(StatusCodes.Status200OK)]
    [ProducesResponseType(StatusCodes.Status404NotFound)]
    public async Task<IActionResult> GetItemPrimary(Guid itemId, [FromQuery] string? fx, [FromQuery] int? width, CancellationToken ct)
    {
        if (_libraryManager.GetItemById(itemId) is not Person person || !_packs.HasActor(person.Name))
        {
            return NotFound();
        }

        var image = person.GetImageInfo(ImageType.Primary, 0);
        if (image is null || !image.IsLocalFile || !System.IO.File.Exists(image.Path))
        {
            return NotFound();
        }

        var file = await _artwork.GetItemImageAsync(itemId, image.Path, ArtworkCache.SnapWidth(width), IsGray(fx), ct).ConfigureAwait(false);
        if (!ContentTypes.TryGetContentType(file, out var contentType))
        {
            contentType = MediaTypeNames.Image.Jpeg;
        }

        Response.Headers.CacheControl = "public, max-age=604800";
        return PhysicalFile(file, contentType);
    }

    /// <summary>
    /// Artwork a pack curates from TMDB, such as the finale's background. Fetched once through the
    /// server and cached; only file names listed in a pack are served.
    /// </summary>
    /// <param name="file">TMDB image file name, e.g. "abc.jpg".</param>
    /// <param name="fx">Optional effect: "gray" for a greyscale copy.</param>
    /// <param name="ct">Cancellation.</param>
    /// <returns>The image.</returns>
    [HttpGet("api/art/tmdb/{file}")]
    [AllowAnonymous]
    [ProducesResponseType(StatusCodes.Status200OK)]
    [ProducesResponseType(StatusCodes.Status404NotFound)]
    public async Task<IActionResult> GetTmdbImage(string file, [FromQuery] string? fx, CancellationToken ct)
    {
        if (!TmdbImageFile.IsValid(file) || !_packs.HasTmdbImage(file))
        {
            return NotFound();
        }

        var path = await _artwork.GetTmdbImageAsync(file, ct).ConfigureAwait(false);
        if (path is null)
        {
            return NotFound();
        }

        return await CachedImage(path, file.EndsWith(".png", StringComparison.Ordinal) ? MediaTypeNames.Image.Png : MediaTypeNames.Image.Jpeg, fx, ct).ConfigureAwait(false);
    }

    private static bool IsGray(string? fx) => string.Equals(fx, GrayEffect, StringComparison.OrdinalIgnoreCase);

    /// <summary>Serves a cached artwork file, or its greyscale copy for fx=gray (the original if that can't be made).</summary>
    private async Task<IActionResult> CachedImage(string path, string contentType, string? fx, CancellationToken ct)
    {
        if (IsGray(fx))
        {
            var gray = await _artwork.GetGrayAsync(path, ct).ConfigureAwait(false);
            if (!string.Equals(gray, path, StringComparison.Ordinal))
            {
                (path, contentType) = (gray, MediaTypeNames.Image.Jpeg);
            }
        }

        Response.Headers.CacheControl = "public, max-age=604800";
        return PhysicalFile(path, contentType);
    }

    /// <summary>The signed-in user's progress on one route of a pack.</summary>
    /// <param name="packId">Pack id, e.g. "mcu".</param>
    /// <param name="routeId">Route id, e.g. "release".</param>
    /// <returns>Nodes with owned and watched status, progress counts, and the next node to watch.</returns>
    [HttpGet("api/packs/{packId}/routes/{routeId}")]
    [Authorize]
    [Produces(MediaTypeNames.Application.Json)]
    [ProducesResponseType(StatusCodes.Status200OK)]
    [ProducesResponseType(StatusCodes.Status401Unauthorized)]
    [ProducesResponseType(StatusCodes.Status404NotFound)]
    public ActionResult<PathState> GetRouteState(string packId, string routeId)
    {
        var userId = User.GetJellyfinUserId();
        var user = userId is null ? null : _userManager.GetUserById(userId.Value);
        if (user is null)
        {
            return Unauthorized();
        }

        var state = _paths.GetState(user, packId, routeId);
        return state is null ? NotFound() : state;
    }

    /// <summary>Returns the signed-in Jellyfin user, resolved from the request token.</summary>
    /// <returns>The user's id and name.</returns>
    [HttpGet("api/me")]
    [Authorize]
    [Produces(MediaTypeNames.Application.Json)]
    [ProducesResponseType(StatusCodes.Status200OK)]
    [ProducesResponseType(StatusCodes.Status401Unauthorized)]
    public ActionResult<MeResponse> GetMe()
    {
        var userId = User.GetJellyfinUserId();
        if (userId is null)
        {
            return Unauthorized();
        }

        var user = _userManager.GetUserById(userId.Value);
        if (user is null)
        {
            return Unauthorized();
        }

        return new MeResponse(userId.Value, user.Username);
    }

    /// <summary>Serves the web app. Unknown paths fall back to index.html for client-side routing.</summary>
    /// <summary>The script that adds the Doomsday button to Jellyfin's header (see HeaderButtonRegistration).</summary>
    /// <returns>JavaScript.</returns>
    [HttpGet("header.js")]
    [AllowAnonymous]
    [ApiExplorerSettings(IgnoreApi = true)]
    public ContentResult GetHeaderScript()
    {
        using var stream = PluginAssembly.GetManifestResourceStream("integrations/header.js");
        var script = stream is null ? string.Empty : new StreamReader(stream).ReadToEnd();
        Response.Headers.CacheControl = "public, max-age=300";
        return Content(
            script.Replace("__IN_APP__", Integrations.PluginPagesRegistration.Registered ? "true" : "false", StringComparison.Ordinal),
            "text/javascript");
    }

    /// <summary>
    /// An HTML fragment that mounts the app inside Jellyfin's web client. Plugin Pages fetches it
    /// and inserts it into its page; the inline script loads the app bundle and mounts it with the
    /// web client's own session (window.ApiClient).
    /// </summary>
    /// <returns>HTML fragment.</returns>
    [HttpGet("embed")]
    [AllowAnonymous]
    [ApiExplorerSettings(IgnoreApi = true)]
    public ContentResult GetEmbed()
    {
        using var stream = PluginAssembly.GetManifestResourceStream(WebPrefix + "index.html");
        var shell = stream is null ? string.Empty : new StreamReader(stream).ReadToEnd();
        var script = AssetRefs(shell, "src").FirstOrDefault(s => s.EndsWith(".js", StringComparison.Ordinal)) ?? string.Empty;
        var styles = AssetRefs(shell, "href").Where(s => s.EndsWith(".css", StringComparison.Ordinal)).ToList();
        var hostId = "doomsday-" + Guid.NewGuid().ToString("N")[..8];

        // Paths go through ApiClient.getUrl so a server base URL (e.g. /jellyfin) is respected.
        var html = $$"""
            <div id="{{hostId}}" class="doomsday-host"></div>
            <script>
            (function () {
              var host = document.getElementById('{{hostId}}');
              var url = function (p) { return ApiClient.getUrl('Doomsday/' + p); };
              {{string.Join('\n', styles.Select(s => $"if (!document.querySelector('link[data-doomsday=\"{s}\"]')) {{ var l = document.createElement('link'); l.rel = 'stylesheet'; l.href = url('{s}'); l.dataset.doomsday = '{s}'; document.head.appendChild(l); }}"))}}
              var mount = function () { window.Doomsday.mount(host, { embedded: true }); };
              if (window.Doomsday) { mount(); } else { import(url('{{script}}')).then(mount); }
            })();
            </script>
            """;
        Response.Headers.CacheControl = "no-cache";
        return Content(html, MediaTypeNames.Text.Html);
    }

    private static IEnumerable<string> AssetRefs(string html, string attribute) =>
        System.Text.RegularExpressions.Regex
            .Matches(html, attribute + "=\"\\./(assets/[^\"]+)\"")
            .Select(m => m.Groups[1].Value);

    /// <param name="path">Path below /Doomsday/.</param>
    /// <returns>The embedded file.</returns>
    [HttpGet("")]
    [HttpGet("{**path}")]
    [AllowAnonymous]
    [ApiExplorerSettings(IgnoreApi = true)]
    public IActionResult GetWebFile(string? path)
    {
        // Relative asset URLs only resolve against a trailing slash.
        if (string.IsNullOrEmpty(path) && !Request.Path.Value!.EndsWith('/'))
        {
            return Redirect(Request.PathBase + Request.Path + "/" + Request.QueryString);
        }

        var name = WebPrefix + (string.IsNullOrEmpty(path) ? "index.html" : path);
        if (path is not null && path.StartsWith("api/", StringComparison.OrdinalIgnoreCase))
        {
            return NotFound();
        }

        if (!WebResources.Contains(name))
        {
            // Asset requests (with an extension) 404; app routes get the shell.
            if (Path.HasExtension(name))
            {
                return NotFound();
            }

            name = WebPrefix + "index.html";
        }

        var stream = PluginAssembly.GetManifestResourceStream(name);
        if (stream is null)
        {
            return NotFound();
        }

        if (!ContentTypes.TryGetContentType(name, out var contentType))
        {
            contentType = MediaTypeNames.Application.Octet;
        }

        // Hashed asset names can be cached forever; the shell must revalidate.
        Response.Headers.CacheControl = name.EndsWith("index.html", StringComparison.Ordinal)
            ? "no-cache"
            : "public, max-age=31536000, immutable";
        return File(stream, contentType);
    }
}
