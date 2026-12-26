using System.Net.Mime;
using System.Reflection;
using Jellyfin.Plugin.Doomsday.Artwork;
using Jellyfin.Plugin.Doomsday.Packs;
using Jellyfin.Data;
using Jellyfin.Plugin.Doomsday.Paths;
using Jellyfin.Plugin.Doomsday.Seerr;
using MediaBrowser.Common.Api;
using MediaBrowser.Controller.Library;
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
public partial class DoomsdayController : ControllerBase
{
    private const string WebPrefix = "web/";
    private static readonly Assembly PluginAssembly = typeof(DoomsdayController).Assembly;
    private static readonly FileExtensionContentTypeProvider ContentTypes = new();
    private static readonly HashSet<string> WebResources = PluginAssembly
        .GetManifestResourceNames()
        .Where(n => n.StartsWith(WebPrefix, StringComparison.Ordinal))
        .ToHashSet(StringComparer.Ordinal);

    private readonly IUserManager _userManager;
    private readonly PathStateService _paths;
    private readonly PlaylistService _playlists;
    private readonly CollectionService _collections;
    private readonly ArtworkCache _artwork;
    private readonly PackRegistry _packs;
    private readonly PackChoices _choices;
    private readonly CustomRoutes _custom;
    private readonly WatchedElsewhere _marks;
    private readonly SeerrClient _seerr;

    public DoomsdayController(IUserManager userManager, PathStateService paths, PlaylistService playlists, CollectionService collections, ArtworkCache artwork, PackRegistry packs, PackChoices choices, CustomRoutes custom, WatchedElsewhere marks, SeerrClient seerr)
    {
        _seerr = seerr;
        _custom = custom;
        _marks = marks;
        _choices = choices;
        _userManager = userManager;
        _paths = paths;
        _playlists = playlists;
        _collections = collections;
        _artwork = artwork;
        _packs = packs;
    }

    /// <summary>
    /// Poster for a pack title, including ones the user doesn't own, fetched once via Jellyfin's
    /// TMDB provider and cached on the server. Anonymous so plain &lt;img&gt; tags work; limited to
    /// titles that appear in a pack.
    /// </summary>
    /// <param name="type">"movie" or "tv".</param>
    /// <param name="tmdb">TMDB id.</param>
    /// <param name="ct">Cancellation.</param>
    /// <returns>The image.</returns>
    [HttpGet("api/art/poster/{type}/{tmdb:int}")]
    [AllowAnonymous]
    [ProducesResponseType(StatusCodes.Status200OK)]
    [ProducesResponseType(StatusCodes.Status404NotFound)]
    public async Task<IActionResult> GetPoster(string type, int tmdb, CancellationToken ct)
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

        Response.Headers.CacheControl = "public, max-age=604800";
        return PhysicalFile(file, MediaTypeNames.Image.Jpeg);
    }

    /// <summary>
    /// Backdrop for a pack title, for the hero and chapter cards when you don't own anything from
    /// them yet. Fetched once via Jellyfin's TMDB provider and cached, like posters.
    /// </summary>
    /// <param name="type">"movie" or "tv".</param>
    /// <param name="tmdb">TMDB id.</param>
    /// <param name="ct">Cancellation.</param>
    /// <returns>The image.</returns>
    [HttpGet("api/art/backdrop/{type}/{tmdb:int}")]
    [AllowAnonymous]
    [ProducesResponseType(StatusCodes.Status200OK)]
    [ProducesResponseType(StatusCodes.Status404NotFound)]
    public async Task<IActionResult> GetBackdrop(string type, int tmdb, CancellationToken ct)
    {
        var kind = type.Equals("tv", StringComparison.OrdinalIgnoreCase) ? NodeType.Tv : NodeType.Movie;
        if (!_packs.HasTitle(kind, tmdb))
        {
            return NotFound();
        }

        var file = await _artwork.GetBackdropAsync(kind, tmdb, ct).ConfigureAwait(false);
        if (file is null)
        {
            return NotFound();
        }

        Response.Headers.CacheControl = "public, max-age=604800";
        return PhysicalFile(file, MediaTypeNames.Image.Jpeg);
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

    /// <summary>
    /// Creates or refreshes the server's collection for a route, in route order, with the titles
    /// the signed-in user can see. Collections are shared, so this needs collection management.
    /// </summary>
    /// <param name="packId">Pack id.</param>
    /// <param name="routeId">Route id.</param>
    /// <returns>The collection and what changed.</returns>
    [HttpPost("api/packs/{packId}/routes/{routeId}/collection")]
    [Authorize(Policy = Policies.CollectionManagement)]
    [Produces(MediaTypeNames.Application.Json)]
    [ProducesResponseType(StatusCodes.Status200OK)]
    [ProducesResponseType(StatusCodes.Status401Unauthorized)]
    [ProducesResponseType(StatusCodes.Status403Forbidden)]
    [ProducesResponseType(StatusCodes.Status404NotFound)]
    public async Task<ActionResult<PlaylistSyncResult>> SyncCollection(string packId, string routeId)
    {
        var userId = User.GetJellyfinUserId();
        var user = userId is null ? null : _userManager.GetUserById(userId.Value);
        if (user is null)
        {
            return Unauthorized();
        }

        var result = await _collections.SyncAsync(user, packId, routeId).ConfigureAwait(false);
        return result is null ? NotFound() : result;
    }

    /// <summary>Lists the available packs and their routes, including the user's own orders.</summary>
    /// <returns>Pack summaries.</returns>
    [HttpGet("api/packs")]
    [Authorize]
    [Produces(MediaTypeNames.Application.Json)]
    [ProducesResponseType(StatusCodes.Status200OK)]
    public ActionResult<IReadOnlyList<PackSummary>> GetPacks() => Ok(_paths.ListPacks(User.GetJellyfinUserId()));

    /// <summary>
    /// Every title in a pack and the order of each of its routes, for building your own watch order.
    /// </summary>
    /// <param name="packId">Pack id.</param>
    /// <returns>The titles in the pack's order, each route's keys, and the user's own order.</returns>
    [HttpGet("api/packs/{packId}/titles")]
    [Authorize]
    [Produces(MediaTypeNames.Application.Json)]
    [ProducesResponseType(StatusCodes.Status200OK)]
    [ProducesResponseType(StatusCodes.Status404NotFound)]
    public ActionResult<PackTitles> GetTitles(string packId)
    {
        var pack = _packs.Get(packId);
        if (pack is null || !PathStateService.IsVisible(pack.Id))
        {
            return NotFound();
        }

        return new PackTitles(
            pack.Nodes.Select(n => new PackTitle(n.Key, n.Title, n.Year, n.Type, n.Tmdb, n.Group, n.Seasons)).ToList(),
            pack.Routes.ToDictionary(r => r.Key, r => r.Value.Keys, StringComparer.Ordinal))
        {
            Mine = User.GetJellyfinUserId() is { } userId ? _custom.GetRoute(userId, pack)?.Keys : null,
        };
    }

    /// <summary>
    /// Saves the signed-in user's own watch order for a pack. It shows up as an extra route
    /// ("mine") that works like the pack's own, playlists included.
    /// </summary>
    /// <param name="packId">Pack id.</param>
    /// <param name="request">Name, the route it started from, and the titles in order.</param>
    /// <returns>The saved route.</returns>
    [HttpPut("api/me/packs/{packId}/route")]
    [Authorize]
    [Produces(MediaTypeNames.Application.Json)]
    [ProducesResponseType(StatusCodes.Status200OK)]
    [ProducesResponseType(StatusCodes.Status400BadRequest)]
    [ProducesResponseType(StatusCodes.Status401Unauthorized)]
    [ProducesResponseType(StatusCodes.Status404NotFound)]
    public ActionResult<RouteSummary> SetCustomRoute(string packId, [FromBody] CustomRouteRequest request)
    {
        ArgumentNullException.ThrowIfNull(request);
        var user = CurrentUser();
        if (user is null)
        {
            return Unauthorized();
        }

        var pack = _packs.Get(packId);
        if (pack is null || !PathStateService.IsVisible(pack.Id))
        {
            return NotFound();
        }

        var route = CustomRoutes.Clean(pack, request.Name, request.Base, request.Keys, out var error);
        if (route is null)
        {
            return BadRequest(error);
        }

        _custom.Set(user.Id, pack.Id, route);
        return new RouteSummary(CustomRoutes.RouteId, route.Name, null, route.Keys.Count) { Custom = true, Base = route.Base };
    }

    /// <summary>Deletes the signed-in user's own watch order for a pack.</summary>
    /// <param name="packId">Pack id.</param>
    /// <returns>No content.</returns>
    [HttpDelete("api/me/packs/{packId}/route")]
    [Authorize]
    [ProducesResponseType(StatusCodes.Status204NoContent)]
    [ProducesResponseType(StatusCodes.Status401Unauthorized)]
    public IActionResult DeleteCustomRoute(string packId)
    {
        var user = CurrentUser();
        if (user is null)
        {
            return Unauthorized();
        }

        _custom.Remove(user.Id, packId);
        return NoContent();
    }

    /// <summary>
    /// Marks a title as watched for the signed-in user, for something they saw outside Jellyfin and
    /// don't have in the library. It counts as watched on every route and franchise it's in.
    /// </summary>
    /// <param name="packId">Pack id.</param>
    /// <param name="key">Node key in the pack.</param>
    /// <returns>No content.</returns>
    [HttpPut("api/me/packs/{packId}/titles/{key}/watched")]
    [Authorize]
    [ProducesResponseType(StatusCodes.Status204NoContent)]
    [ProducesResponseType(StatusCodes.Status401Unauthorized)]
    [ProducesResponseType(StatusCodes.Status404NotFound)]
    public IActionResult MarkWatched(string packId, string key) => SetWatched(packId, key, true);

    /// <summary>Takes back a by-hand "watched" mark for the signed-in user.</summary>
    /// <param name="packId">Pack id.</param>
    /// <param name="key">Node key in the pack.</param>
    /// <returns>No content.</returns>
    [HttpDelete("api/me/packs/{packId}/titles/{key}/watched")]
    [Authorize]
    [ProducesResponseType(StatusCodes.Status204NoContent)]
    [ProducesResponseType(StatusCodes.Status401Unauthorized)]
    [ProducesResponseType(StatusCodes.Status404NotFound)]
    public IActionResult UnmarkWatched(string packId, string key) => SetWatched(packId, key, false);

    /// <summary>Where a missing title stands in Seerr for the signed-in user.</summary>
    /// <param name="packId">Pack id.</param>
    /// <param name="key">Node key in the pack.</param>
    /// <param name="ct">Cancellation.</param>
    /// <returns>The title's Seerr state.</returns>
    [HttpGet("api/me/packs/{packId}/titles/{key}/request")]
    [Authorize]
    [Produces(MediaTypeNames.Application.Json)]
    [ProducesResponseType(StatusCodes.Status200OK)]
    [ProducesResponseType(StatusCodes.Status401Unauthorized)]
    [ProducesResponseType(StatusCodes.Status404NotFound)]
    public async Task<ActionResult<SeerrStatus>> GetRequest(string packId, string key, CancellationToken ct)
    {
        var user = CurrentUser();
        if (user is null)
        {
            return Unauthorized();
        }

        var node = FindNode(packId, key);
        return node is null ? NotFound() : await _seerr.GetStatusAsync(user.Id, node, ct).ConfigureAwait(false);
    }

    /// <summary>
    /// Requests a missing title in Seerr as the signed-in user, so their own Seerr permissions,
    /// quota and approval rules apply. For a show, only the seasons on the road are requested.
    /// </summary>
    /// <param name="packId">Pack id.</param>
    /// <param name="key">Node key in the pack.</param>
    /// <param name="ct">Cancellation.</param>
    /// <returns>The title's Seerr state afterwards, with Seerr's message if it said no.</returns>
    [HttpPost("api/me/packs/{packId}/titles/{key}/request")]
    [Authorize]
    [Produces(MediaTypeNames.Application.Json)]
    [ProducesResponseType(StatusCodes.Status200OK)]
    [ProducesResponseType(StatusCodes.Status401Unauthorized)]
    [ProducesResponseType(StatusCodes.Status404NotFound)]
    public async Task<ActionResult<SeerrStatus>> RequestTitle(string packId, string key, CancellationToken ct)
    {
        var user = CurrentUser();
        if (user is null)
        {
            return Unauthorized();
        }

        var node = FindNode(packId, key);
        return node is null ? NotFound() : await _seerr.RequestAsync(user.Id, node, ct).ConfigureAwait(false);
    }

    /// <summary>Headshot for an actor listed in a pack, cached on the server.</summary>
    /// <param name="slug">Actor slug, e.g. "chadwick-boseman".</param>
    /// <param name="ct">Cancellation.</param>
    /// <returns>The image.</returns>
    [HttpGet("api/art/person/{slug}")]
    [AllowAnonymous]
    [ProducesResponseType(StatusCodes.Status200OK)]
    [ProducesResponseType(StatusCodes.Status404NotFound)]
    public async Task<IActionResult> GetPerson(string slug, CancellationToken ct)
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

        Response.Headers.CacheControl = "public, max-age=604800";
        return PhysicalFile(file, MediaTypeNames.Image.Jpeg);
    }

    /// <summary>
    /// Artwork a pack curates from TMDB, such as the finale's background. Fetched once through the
    /// server and cached; only file names listed in a pack are served.
    /// </summary>
    /// <param name="file">TMDB image file name, e.g. "abc.jpg".</param>
    /// <param name="ct">Cancellation.</param>
    /// <returns>The image.</returns>
    [HttpGet("api/art/tmdb/{file}")]
    [AllowAnonymous]
    [ProducesResponseType(StatusCodes.Status200OK)]
    [ProducesResponseType(StatusCodes.Status404NotFound)]
    public async Task<IActionResult> GetTmdbImage(string file, CancellationToken ct)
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

        Response.Headers.CacheControl = "public, max-age=604800";
        return PhysicalFile(path, file.EndsWith(".png", StringComparison.Ordinal) ? MediaTypeNames.Image.Png : MediaTypeNames.Image.Jpeg);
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

        var canManageCollections = user.HasPermission(PermissionKind.IsAdministrator)
            || user.HasPermission(PermissionKind.EnableCollectionManagement);
        return new MeResponse(userId.Value, user.Username, canManageCollections) { CanRequest = SeerrClient.Enabled };
    }

    /// <summary>Every installed franchise, hidden ones included, for the plugin settings page.</summary>
    /// <returns>Pack ids and names.</returns>
    [HttpGet("api/admin/packs")]
    [Authorize(Policy = Policies.RequiresElevation)]
    [Produces(MediaTypeNames.Application.Json)]
    [ProducesResponseType(StatusCodes.Status200OK)]
    public ActionResult<IReadOnlyList<AdminPack>> GetAllPacks() =>
        Ok(_packs.All.Select(p => new AdminPack(p.Id, p.Name, p.ShortName ?? p.Name, PackCategories.Label(p.Category))).ToList());

    /// <summary>The franchises the signed-in user chose to see, and how much of each they own.</summary>
    /// <returns>Their choice (null if they haven't chosen) and owned counts per pack.</returns>
    [HttpGet("api/me/franchises")]
    [Authorize]
    [Produces(MediaTypeNames.Application.Json)]
    [ProducesResponseType(StatusCodes.Status200OK)]
    [ProducesResponseType(StatusCodes.Status401Unauthorized)]
    public ActionResult<FranchiseChoice> GetFranchises()
    {
        var user = CurrentUser();
        if (user is null)
        {
            return Unauthorized();
        }

        var known = _paths.ListPacks().Select(p => p.Id).ToHashSet(StringComparer.Ordinal);
        var chosen = _choices.Get(user.Id)?.Where(known.Contains).ToList();
        return new FranchiseChoice(chosen is { Count: > 0 } ? chosen : null, _paths.CountOwned(user));
    }

    /// <summary>Saves which franchises the signed-in user wants to see.</summary>
    /// <param name="request">Pack ids, at least one.</param>
    /// <returns>No content.</returns>
    [HttpPut("api/me/franchises")]
    [Authorize]
    [ProducesResponseType(StatusCodes.Status204NoContent)]
    [ProducesResponseType(StatusCodes.Status400BadRequest)]
    [ProducesResponseType(StatusCodes.Status401Unauthorized)]
    public IActionResult SetFranchises([FromBody] FranchiseChoiceRequest request)
    {
        ArgumentNullException.ThrowIfNull(request);
        var user = CurrentUser();
        if (user is null)
        {
            return Unauthorized();
        }

        var known = _paths.ListPacks().Select(p => p.Id).ToHashSet(StringComparer.Ordinal);
        var packs = (request.Packs ?? []).Where(known.Contains).ToList();
        if (packs.Count == 0)
        {
            return BadRequest("Choose at least one franchise.");
        }

        _choices.Set(user.Id, packs);
        return NoContent();
    }

    private IActionResult SetWatched(string packId, string key, bool watched)
    {
        var user = CurrentUser();
        if (user is null)
        {
            return Unauthorized();
        }

        var node = FindNode(packId, key);
        if (node is null)
        {
            return NotFound();
        }

        _marks.Set(user.Id, node, watched);
        return NoContent();
    }

    private PathNode? FindNode(string packId, string key)
    {
        var pack = _packs.Get(packId);
        return pack is not null && PathStateService.IsVisible(pack.Id)
            ? pack.Nodes.FirstOrDefault(n => string.Equals(n.Key, key, StringComparison.Ordinal))
            : null;
    }

    private JellyfinUser? CurrentUser() =>
        User.GetJellyfinUserId() is { } id ? _userManager.GetUserById(id) : null;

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
        // The buttons change when an admin saves the settings, so browsers and proxies must check back
        // every time (it's a small file).
        Response.Headers.CacheControl = "no-cache";
        var buttons = System.Text.Json.JsonSerializer.Serialize(
            Integrations.HeaderButtons.For(_packs),
            new System.Text.Json.JsonSerializerOptions { PropertyNamingPolicy = System.Text.Json.JsonNamingPolicy.CamelCase });
        return Content(
            script
                .Replace("__IN_APP__", Integrations.PluginPagesRegistration.Registered ? "true" : "false", StringComparison.Ordinal)
                .Replace("__BUTTONS__", buttons.Replace("</", "<\\/", StringComparison.Ordinal), StringComparison.Ordinal),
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
    public ContentResult GetEmbed([FromQuery] string? pack)
    {
        // Menu links for one franchise pass ?pack=; only a plain pack id gets through to the script.
        var packOption = pack is not null && PackId().IsMatch(pack) ? $", pack: '{pack}'" : string.Empty;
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
              var mount = function () { window.Doomsday.mount(host, { embedded: true{{packOption}} }); };
              if (window.Doomsday) { mount(); } else { import(url('{{script}}')).then(mount); }
            })();
            </script>
            """;
        Response.Headers.CacheControl = "no-cache";
        return Content(html, MediaTypeNames.Text.Html);
    }

    [System.Text.RegularExpressions.GeneratedRegex("^[a-z0-9-]{1,40}$")]
    private static partial System.Text.RegularExpressions.Regex PackId();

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
