using MediaBrowser.Controller.Entities;
using MediaBrowser.Controller.Library;
using MediaBrowser.Model.Entities;
using MediaBrowser.Model.IO;
using Microsoft.Extensions.Logging;

namespace Jellyfin.Plugin.Doomsday.Covers;

/// <summary>The cover shape: square for playlists, poster for collections.</summary>
public enum CoverShape
{
    /// <summary>1:1, as Jellyfin shows playlists.</summary>
    Square,

    /// <summary>2:3, as Jellyfin shows collections.</summary>
    Poster,
}

/// <summary>
/// Puts a route's cover on the playlist or collection made from it. Covers ship with the plugin as
/// covers/{pack}-{route}-{shape}.jpg; a route without one keeps Jellyfin's own collage.
/// </summary>
public sealed class RouteCovers
{
    private static readonly System.Reflection.Assembly PluginAssembly = typeof(RouteCovers).Assembly;

    private readonly ILibraryManager _libraryManager;
    private readonly IFileSystem _fileSystem;
    private readonly ILogger<RouteCovers> _logger;

    public RouteCovers(ILibraryManager libraryManager, IFileSystem fileSystem, ILogger<RouteCovers> logger)
    {
        _libraryManager = libraryManager;
        _fileSystem = fileSystem;
        _logger = logger;
    }

    /// <summary>The embedded resource name for a route's cover.</summary>
    /// <param name="packId">Pack id.</param>
    /// <param name="routeId">Route id.</param>
    /// <param name="shape">Shape.</param>
    /// <returns>Resource name.</returns>
    public static string ResourceName(string packId, string routeId, CoverShape shape) =>
        $"covers/{packId}-{routeId}-{(shape == CoverShape.Square ? "square" : "poster")}.jpg";

    /// <summary>Whether the plugin ships a cover for a route.</summary>
    /// <param name="packId">Pack id.</param>
    /// <param name="routeId">Route id.</param>
    /// <param name="shape">Shape.</param>
    /// <returns>True if there is one.</returns>
    public static bool Exists(string packId, string routeId, CoverShape shape) =>
        PluginAssembly.GetManifestResourceInfo(ResourceName(packId, routeId, shape)) is not null;

    /// <summary>
    /// Gives a playlist or collection its route cover the first time Doomsday sees it, including ones
    /// made before covers existed. Afterwards the item is left alone, so a cover someone uploads stays.
    /// </summary>
    /// <param name="item">The playlist or collection.</param>
    /// <param name="packId">Pack id.</param>
    /// <param name="routeId">Route id.</param>
    /// <param name="shape">Shape.</param>
    /// <param name="ct">Cancellation.</param>
    /// <returns>True if the cover was set.</returns>
    public async Task<bool> ApplyOnceAsync(BaseItem item, string packId, string routeId, CoverShape shape, CancellationToken ct)
    {
        ArgumentNullException.ThrowIfNull(item);
        var plugin = Plugin.Instance;
        if (plugin is null || plugin.Configuration.CoveredItems.Contains(item.Id))
        {
            return false;
        }

        if (!await ApplyAsync(item, packId, routeId, shape, replace: true, ct).ConfigureAwait(false))
        {
            return false;
        }

        lock (plugin)
        {
            plugin.Configuration.CoveredItems.Add(item.Id);
            plugin.SaveConfiguration();
        }

        return true;
    }

    /// <summary>
    /// Sets the route's cover as the item's primary image, unless the item already has a primary
    /// image and <paramref name="replace"/> is false.
    /// </summary>
    /// <param name="item">The playlist or collection.</param>
    /// <param name="packId">Pack id.</param>
    /// <param name="routeId">Route id.</param>
    /// <param name="shape">Shape.</param>
    /// <param name="replace">Whether to replace an existing primary image.</param>
    /// <param name="ct">Cancellation.</param>
    /// <returns>True if the cover was set.</returns>
    public async Task<bool> ApplyAsync(BaseItem item, string packId, string routeId, CoverShape shape, bool replace, CancellationToken ct)
    {
        ArgumentNullException.ThrowIfNull(item);
        if (!replace && item.HasImage(ImageType.Primary, 0))
        {
            return false;
        }

        var resource = PluginAssembly.GetManifestResourceStream(ResourceName(packId, routeId, shape));
        if (resource is null || Plugin.Instance is not { } plugin)
        {
            resource?.Dispose();
            return false;
        }

        try
        {
            // The cover lives in the plugin's data folder, one copy per item, rather than the item's
            // metadata folder: Jellyfin regenerates playlist and collection collages over any image in
            // there. A copy per item means deleting one cover in Jellyfin can't break another.
            var dir = Path.Combine(plugin.DataFolderPath, "covers");
            Directory.CreateDirectory(dir);
            var path = Path.Combine(dir, item.Id.ToString("N", System.Globalization.CultureInfo.InvariantCulture) + ".jpg");
            await using (resource.ConfigureAwait(false))
            {
                var file = new FileStream(path, FileMode.Create, FileAccess.Write, FileShare.None, 81920, useAsync: true);
                await using (file.ConfigureAwait(false))
                {
                    await resource.CopyToAsync(file, ct).ConfigureAwait(false);
                }
            }

            // Write through the library's cached instance: a refresh Jellyfin has queued for this item
            // (playlist and collection edits queue one) saves that instance, and would otherwise put
            // the old image back.
            var target = _libraryManager.GetItemById(item.Id) ?? item;

            // An image Jellyfin kept in the item's metadata folder (a collage, from before covers)
            // would be found again on the next refresh and put back, so it goes.
            if (target.GetImageInfo(ImageType.Primary, 0) is { IsLocalFile: true } previous
                && !string.Equals(previous.Path, path, StringComparison.Ordinal)
                && _fileSystem.ContainsSubPath(target.GetInternalMetadataPath(), previous.Path)
                && File.Exists(previous.Path))
            {
                File.Delete(previous.Path);
            }

            target.SetImagePath(ImageType.Primary, 0, _fileSystem.GetFileInfo(path));
            await target.UpdateToRepositoryAsync(ItemUpdateType.ImageUpdate, ct).ConfigureAwait(false);
            return true;
        }
        catch (Exception ex) when (ex is IOException or UnauthorizedAccessException)
        {
            // A cover is a nicety; never fail the playlist over it.
            _logger.LogWarning(ex, "Couldn't set the cover on {Name}", item.Name);
            return false;
        }
    }
}
