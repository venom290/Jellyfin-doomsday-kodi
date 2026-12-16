using System.Text.Json;
using Jellyfin.Plugin.Doomsday.Packs;
using Microsoft.Extensions.Logging;

namespace Jellyfin.Plugin.Doomsday.Paths;

/// <summary>
/// Titles people marked as watched by hand, for things they saw somewhere else (a cinema, another
/// service) and don't want to download just to tick off. Kept per Jellyfin user in one small JSON
/// file in the plugin's data folder. Marks are by title rather than by pack, so a title that sits in
/// two franchises is ticked off in both.
/// </summary>
public sealed class WatchedElsewhere
{
    private readonly ILogger<WatchedElsewhere> _logger;
    private readonly string? _path;
    private readonly object _lock = new();
    private Dictionary<Guid, HashSet<string>>? _marks;

    public WatchedElsewhere(ILogger<WatchedElsewhere> logger)
        : this(logger, Plugin.Instance is { } plugin ? Path.Combine(plugin.DataFolderPath, "watched-elsewhere.json") : null)
    {
    }

    internal WatchedElsewhere(ILogger<WatchedElsewhere> logger, string? path)
    {
        _logger = logger;
        _path = path;
    }

    /// <summary>
    /// The id a mark is stored under: the title's type and TMDB id, plus its seasons for a node that
    /// covers only some of a show (so marking Season 1 doesn't tick off Season 2).
    /// </summary>
    /// <param name="node">The pack node.</param>
    /// <returns>E.g. "movie:9532" or "tv:1403:1,2".</returns>
    public static string TitleId(PathNode node)
    {
        ArgumentNullException.ThrowIfNull(node);
        var id = (node.Type == NodeType.Tv ? "tv:" : "movie:") + node.Tmdb.ToString(System.Globalization.CultureInfo.InvariantCulture);
        return node.Seasons is { Count: > 0 } seasons ? id + ":" + string.Join(',', seasons.Order()) : id;
    }

    /// <summary>The titles a person marked as watched.</summary>
    /// <param name="userId">Jellyfin user id.</param>
    /// <returns>Title ids (see <see cref="TitleId"/>).</returns>
    public IReadOnlySet<string> For(Guid userId)
    {
        lock (_lock)
        {
            return Load().TryGetValue(userId, out var mine) ? new HashSet<string>(mine, StringComparer.Ordinal) : new HashSet<string>();
        }
    }

    /// <summary>Marks or unmarks a title as watched for a person.</summary>
    /// <param name="userId">Jellyfin user id.</param>
    /// <param name="node">The pack node.</param>
    /// <param name="watched">True to mark, false to unmark.</param>
    public void Set(Guid userId, PathNode node, bool watched)
    {
        var id = TitleId(node);
        lock (_lock)
        {
            var all = Load();
            if (!all.TryGetValue(userId, out var mine))
            {
                if (!watched)
                {
                    return;
                }

                all[userId] = mine = new HashSet<string>(StringComparer.Ordinal);
            }

            var changed = watched ? mine.Add(id) : mine.Remove(id);
            if (!changed)
            {
                return;
            }

            if (mine.Count == 0)
            {
                all.Remove(userId);
            }

            Save(all);
        }
    }

    private Dictionary<Guid, HashSet<string>> Load()
    {
        if (_marks is not null)
        {
            return _marks;
        }

        _marks = [];
        if (_path is null || !File.Exists(_path))
        {
            return _marks;
        }

        try
        {
            using var stream = File.OpenRead(_path);
            var read = JsonSerializer.Deserialize<Dictionary<Guid, List<string>>>(stream) ?? [];
            _marks = read.ToDictionary(u => u.Key, u => new HashSet<string>(u.Value, StringComparer.Ordinal));
        }
        catch (Exception ex) when (ex is IOException or JsonException or UnauthorizedAccessException)
        {
            _logger.LogWarning(ex, "Couldn't read {Path}; titles marked as watched by hand start over", _path);
        }

        return _marks;
    }

    private void Save(Dictionary<Guid, HashSet<string>> all)
    {
        if (_path is null)
        {
            return;
        }

        Directory.CreateDirectory(Path.GetDirectoryName(_path)!);
        var temp = _path + ".tmp";
        File.WriteAllText(temp, JsonSerializer.Serialize(all.ToDictionary(u => u.Key, u => u.Value.Order(StringComparer.Ordinal).ToList())));
        File.Move(temp, _path, overwrite: true);
    }
}
