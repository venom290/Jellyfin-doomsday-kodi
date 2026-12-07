using Jellyfin.Plugin.Doomsday.Packs;

namespace Jellyfin.Plugin.Doomsday.Api;

/// <summary>What this build of the plugin offers, for clients that adapt to it (e.g. a TV add-on).</summary>
/// <param name="Plugin">Plugin version, e.g. "1.0.1.0".</param>
/// <param name="ApiLevel">Raised when the JSON API changes in a way clients need to know about.</param>
/// <param name="Features">Optional extras this build supports; see the constants.</param>
/// <param name="Packs">The packs it serves, with a fingerprint of each one's titles.</param>
public sealed record VersionResponse(string Plugin, int ApiLevel, IReadOnlyList<string> Features, IReadOnlyList<PackVersion> Packs)
{
    /// <summary>The current API level.</summary>
    public const int CurrentApiLevel = 1;

    /// <summary>Feature: the art endpoints take fx=gray, and /Doomsday/api/art/item/{id}/primary exists.</summary>
    public const string Gray = "gray";

    /// <summary>Feature: a route's Finale has ItemId when the finale title is in the user's library.</summary>
    public const string FinaleItem = "finaleItem";

    /// <summary>Describes this build.</summary>
    /// <param name="plugin">Plugin version.</param>
    /// <param name="packs">The loaded packs.</param>
    /// <returns>The response.</returns>
    public static VersionResponse Create(string plugin, IEnumerable<PathPack> packs) =>
        new(
            plugin,
            CurrentApiLevel,
            [Gray, FinaleItem],
            packs.Select(p => new PackVersion(p.Id, p.Version, PackRegistry.NodeKeysHash(p))).ToList());
}

/// <summary>A pack the server serves.</summary>
/// <param name="Id">Pack id, e.g. "mcu".</param>
/// <param name="Version">The pack's own version number.</param>
/// <param name="Hash">SHA-256 (lowercase hex) of the pack's node keys in pack order, joined with "\n";
/// see <see cref="PackRegistry.NodeKeysHash"/>.</param>
public sealed record PackVersion(string Id, int Version, string Hash);
