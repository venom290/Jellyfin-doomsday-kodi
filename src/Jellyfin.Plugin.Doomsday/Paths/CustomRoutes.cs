using System.Text.Json;
using Jellyfin.Plugin.Doomsday.Packs;
using Microsoft.Extensions.Logging;

namespace Jellyfin.Plugin.Doomsday.Paths;

/// <summary>A person's own order for a franchise.</summary>
/// <param name="Name">What they called it, e.g. "My order".</param>
/// <param name="Base">The route it started from; its cover goes on the playlist.</param>
/// <param name="Keys">Node keys in their order.</param>
public sealed record CustomRoute(string Name, string Base, IReadOnlyList<string> Keys);

/// <summary>
/// Everyone's own watch orders, one per franchise per person, so people who disagree with a pack's
/// routes can watch their way. Kept in one small JSON file in the plugin's data folder, keyed by
/// Jellyfin user id and pack id, and shown as an extra route with the id <see cref="RouteId"/>.
/// </summary>
public sealed class CustomRoutes
{
    /// <summary>The route id a person's own order uses. Packs can't use it (see PackValidator).</summary>
    public const string RouteId = "mine";

    /// <summary>The name used when someone doesn't give one.</summary>
    public const string DefaultName = "My order";

    /// <summary>The longest name allowed, so it fits a tab and a playlist name.</summary>
    public const int MaxNameLength = 40;

    private readonly ILogger<CustomRoutes> _logger;
    private readonly string? _path;
    private readonly object _lock = new();
    private Dictionary<Guid, Dictionary<string, CustomRoute>>? _routes;

    public CustomRoutes(ILogger<CustomRoutes> logger)
        : this(logger, Plugin.Instance is { } plugin ? Path.Combine(plugin.DataFolderPath, "custom-routes.json") : null)
    {
    }

    internal CustomRoutes(ILogger<CustomRoutes> logger, string? path)
    {
        _logger = logger;
        _path = path;
    }

    /// <summary>
    /// Checks an order someone wants to save against the pack and tidies it: trims the name, drops
    /// repeated keys. Unknown keys are refused rather than dropped, since they mean a stale client.
    /// </summary>
    /// <param name="pack">The pack.</param>
    /// <param name="name">Requested name; blank means <see cref="DefaultName"/>.</param>
    /// <param name="baseRoute">The route it started from; unknown means the pack's first route.</param>
    /// <param name="keys">Node keys in order.</param>
    /// <param name="error">Why it was refused.</param>
    /// <returns>The route to store, or null with <paramref name="error"/> set.</returns>
    public static CustomRoute? Clean(PathPack pack, string? name, string? baseRoute, IReadOnlyList<string>? keys, out string? error)
    {
        ArgumentNullException.ThrowIfNull(pack);
        var known = pack.Nodes.Select(n => n.Key).ToHashSet(StringComparer.Ordinal);
        var order = (keys ?? []).Distinct(StringComparer.Ordinal).ToList();
        if (order.Count == 0)
        {
            error = "Your order needs at least one title.";
            return null;
        }

        if (order.FirstOrDefault(k => !known.Contains(k)) is { } unknown)
        {
            error = $"'{unknown}' isn't a title in {pack.Name}.";
            return null;
        }

        var trimmed = string.IsNullOrWhiteSpace(name) ? DefaultName : name.Trim();
        if (trimmed.Length > MaxNameLength)
        {
            error = $"Keep the name to {MaxNameLength} characters.";
            return null;
        }

        error = null;
        var from = baseRoute is not null && pack.Routes.ContainsKey(baseRoute) ? baseRoute : pack.Routes.Keys.First();
        return new CustomRoute(trimmed, from, order);
    }

    /// <summary>
    /// A person's order for a pack as a route, or null if they haven't made one. Titles a pack
    /// update removed are left out.
    /// </summary>
    /// <param name="userId">Jellyfin user id.</param>
    /// <param name="pack">The pack.</param>
    /// <returns>The route, or null.</returns>
    public PathRoute? GetRoute(Guid userId, PathPack pack)
    {
        ArgumentNullException.ThrowIfNull(pack);
        var custom = Get(userId, pack.Id);
        if (custom is null)
        {
            return null;
        }

        var known = pack.Nodes.Select(n => n.Key).ToHashSet(StringComparer.Ordinal);
        var keys = custom.Keys.Where(known.Contains).ToList();
        return keys.Count == 0 ? null : new PathRoute { Name = custom.Name, Keys = keys };
    }

    /// <summary>Returns a person's stored order for a pack, or null.</summary>
    /// <param name="userId">Jellyfin user id.</param>
    /// <param name="packId">Pack id.</param>
    /// <returns>The stored order, or null.</returns>
    public CustomRoute? Get(Guid userId, string packId)
    {
        lock (_lock)
        {
            return Load().TryGetValue(userId, out var mine) && mine.TryGetValue(packId, out var route) ? route : null;
        }
    }

    /// <summary>Saves a person's order for a pack, replacing any earlier one.</summary>
    /// <param name="userId">Jellyfin user id.</param>
    /// <param name="packId">Pack id.</param>
    /// <param name="route">The order (see <see cref="Clean"/>).</param>
    public void Set(Guid userId, string packId, CustomRoute route)
    {
        ArgumentNullException.ThrowIfNull(route);
        lock (_lock)
        {
            var all = Load();
            if (!all.TryGetValue(userId, out var mine))
            {
                all[userId] = mine = new Dictionary<string, CustomRoute>(StringComparer.Ordinal);
            }

            mine[packId] = route;
            Save(all);
        }
    }

    /// <summary>Deletes a person's order for a pack.</summary>
    /// <param name="userId">Jellyfin user id.</param>
    /// <param name="packId">Pack id.</param>
    /// <returns>True if there was one.</returns>
    public bool Remove(Guid userId, string packId)
    {
        lock (_lock)
        {
            var all = Load();
            if (!all.TryGetValue(userId, out var mine) || !mine.Remove(packId))
            {
                return false;
            }

            if (mine.Count == 0)
            {
                all.Remove(userId);
            }

            Save(all);
            return true;
        }
    }

    private Dictionary<Guid, Dictionary<string, CustomRoute>> Load()
    {
        if (_routes is not null)
        {
            return _routes;
        }

        _routes = [];
        if (_path is null || !File.Exists(_path))
        {
            return _routes;
        }

        try
        {
            using var stream = File.OpenRead(_path);
            var read = JsonSerializer.Deserialize<Dictionary<Guid, Dictionary<string, CustomRoute>>>(stream) ?? [];
            _routes = read.ToDictionary(
                u => u.Key,
                u => new Dictionary<string, CustomRoute>(u.Value, StringComparer.Ordinal));
        }
        catch (Exception ex) when (ex is IOException or JsonException or UnauthorizedAccessException)
        {
            _logger.LogWarning(ex, "Couldn't read {Path}; everyone's custom watch orders start over", _path);
        }

        return _routes;
    }

    private void Save(Dictionary<Guid, Dictionary<string, CustomRoute>> all)
    {
        if (_path is null)
        {
            return;
        }

        Directory.CreateDirectory(Path.GetDirectoryName(_path)!);
        var temp = _path + ".tmp";
        File.WriteAllText(temp, JsonSerializer.Serialize(all));
        File.Move(temp, _path, overwrite: true);
    }
}
