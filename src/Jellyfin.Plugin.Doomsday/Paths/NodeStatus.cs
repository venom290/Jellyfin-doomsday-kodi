using System.Text.Json.Serialization;

namespace Jellyfin.Plugin.Doomsday.Paths;

/// <summary>Where a user stands on one node of the map.</summary>
[JsonConverter(typeof(JsonStringEnumConverter<NodeStatus>))]
public enum NodeStatus
{
    /// <summary>Not in the library (or not visible to this user).</summary>
    [JsonStringEnumMemberName("missing")]
    Missing,

    /// <summary>In the library, not started.</summary>
    [JsonStringEnumMemberName("owned")]
    Owned,

    /// <summary>Started: a movie with a resume point, or some episodes watched.</summary>
    [JsonStringEnumMemberName("inProgress")]
    InProgress,

    /// <summary>Fully watched.</summary>
    [JsonStringEnumMemberName("watched")]
    Watched,
}
