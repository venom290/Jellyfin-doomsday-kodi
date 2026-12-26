using System.Text.Json.Serialization;

namespace Jellyfin.Plugin.Doomsday.Paths;

/// <summary>Where a user stands on one node of the map.</summary>
[JsonConverter(typeof(CamelCaseEnumConverter<NodeStatus>))]
public enum NodeStatus
{
    /// <summary>Not in the library (or not visible to this user).</summary>
    Missing,

    /// <summary>In the library, not started.</summary>
    Owned,

    /// <summary>Started: a movie with a resume point, or some episodes watched.</summary>
    InProgress,

    /// <summary>Fully watched.</summary>
    Watched,
}
