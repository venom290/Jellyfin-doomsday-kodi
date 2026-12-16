using System.Text.Json;
using System.Text.Json.Serialization;
using Jellyfin.Plugin.Doomsday.Packs;
using Jellyfin.Plugin.Doomsday.Paths;

namespace Jellyfin.Plugin.Doomsday.Tests;

// The web app and pack files use these names, on every Jellyfin build.
public class EnumJsonTests
{
    [Theory]
    [InlineData(NodeStatus.Missing, "missing")]
    [InlineData(NodeStatus.Owned, "owned")]
    [InlineData(NodeStatus.InProgress, "inProgress")]
    [InlineData(NodeStatus.Watched, "watched")]
    public void NodeStatusUsesCamelCase(NodeStatus status, string name) => RoundTrips(status, name);

    [Theory]
    [InlineData(NodeType.Movie, "movie")]
    [InlineData(NodeType.Tv, "tv")]
    public void NodeTypeUsesCamelCase(NodeType type, string name) => RoundTrips(type, name);

    [Theory]
    [InlineData(PlaylistSyncOutcome.Created, "created")]
    [InlineData(PlaylistSyncOutcome.Updated, "updated")]
    [InlineData(PlaylistSyncOutcome.NothingOwned, "nothingOwned")]
    public void SyncOutcomeUsesCamelCase(PlaylistSyncOutcome outcome, string name) => RoundTrips(outcome, name);

    // Jellyfin's API serializer carries its own enum converter, which would otherwise write "InProgress".
    private static readonly JsonSerializerOptions JellyfinLike = new() { Converters = { new JsonStringEnumConverter() } };

    [Fact]
    public void ApiModelsKeepCamelCaseUnderJellyfinsConverter()
    {
        var state = new NodeState("iron-man", "Iron Man", 2008, NodeType.Movie, null, null, 1726, NodeStatus.InProgress, null, null);
        var json = JsonSerializer.Serialize(state, JellyfinLike);
        Assert.Contains("\"Type\":\"movie\"", json);
        Assert.Contains("\"Status\":\"inProgress\"", json);

        Assert.Contains("\"Type\":\"tv\"", JsonSerializer.Serialize(new Api.PackTitle("loki", "Loki", 2021, NodeType.Tv, 84958, null, null), JellyfinLike));
        Assert.Contains("\"Outcome\":\"nothingOwned\"", JsonSerializer.Serialize(new PlaylistSyncResult(null, "x", 0, PlaylistSyncOutcome.NothingOwned), JellyfinLike));
    }

    private static void RoundTrips<T>(T value, string name)
    {
        Assert.Equal($"\"{name}\"", JsonSerializer.Serialize(value));
        Assert.Equal(value, JsonSerializer.Deserialize<T>($"\"{name}\""));
    }
}
