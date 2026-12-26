using System.Text.Json;
using Microsoft.Extensions.Logging;

namespace Jellyfin.Plugin.Doomsday.Paths;

/// <summary>
/// Which franchises each person chose to see, so the choice follows them across devices. Kept in
/// one small JSON file in the plugin's data folder, keyed by Jellyfin user id.
/// </summary>
public sealed class PackChoices
{
    private readonly ILogger<PackChoices> _logger;
    private readonly string? _path;
    private readonly object _lock = new();
    private Dictionary<Guid, string[]>? _choices;

    public PackChoices(ILogger<PackChoices> logger)
        : this(logger, Plugin.Instance is { } plugin ? Path.Combine(plugin.DataFolderPath, "franchises.json") : null)
    {
    }

    internal PackChoices(ILogger<PackChoices> logger, string? path)
    {
        _logger = logger;
        _path = path;
    }

    /// <summary>Returns the pack ids a user chose, or null if they haven't chosen yet.</summary>
    /// <param name="userId">Jellyfin user id.</param>
    /// <returns>Pack ids in the order they were saved, or null.</returns>
    public IReadOnlyList<string>? Get(Guid userId)
    {
        lock (_lock)
        {
            return Load().TryGetValue(userId, out var ids) ? ids : null;
        }
    }

    /// <summary>Saves a user's choice.</summary>
    /// <param name="userId">Jellyfin user id.</param>
    /// <param name="packIds">Pack ids to show them.</param>
    public void Set(Guid userId, IEnumerable<string> packIds)
    {
        ArgumentNullException.ThrowIfNull(packIds);
        lock (_lock)
        {
            var all = Load();
            all[userId] = packIds.Distinct(StringComparer.Ordinal).ToArray();
            Save(all);
        }
    }

    private Dictionary<Guid, string[]> Load()
    {
        if (_choices is not null)
        {
            return _choices;
        }

        _choices = [];
        if (_path is null || !File.Exists(_path))
        {
            return _choices;
        }

        try
        {
            using var stream = File.OpenRead(_path);
            _choices = JsonSerializer.Deserialize<Dictionary<Guid, string[]>>(stream) ?? [];
        }
        catch (Exception ex) when (ex is IOException or JsonException or UnauthorizedAccessException)
        {
            _logger.LogWarning(ex, "Couldn't read {Path}; everyone will be asked to pick franchises again", _path);
        }

        return _choices;
    }

    private void Save(Dictionary<Guid, string[]> all)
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
