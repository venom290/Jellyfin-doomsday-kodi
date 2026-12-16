using System.Text.Json.Nodes;
using Jellyfin.Plugin.Doomsday.Packs;
using Jellyfin.Plugin.Doomsday.Seerr;

namespace Jellyfin.Plugin.Doomsday.Tests;

public class SeerrStatusTests
{
    private static readonly PathNode Movie = new() { Key = "m", Tmdb = 1, Type = NodeType.Movie, Title = "M", Year = 2020 };
    private static readonly PathNode WholeShow = new() { Key = "s", Tmdb = 2, Type = NodeType.Tv, Title = "S", Year = 2020 };
    private static readonly PathNode SeasonTwo = WholeShow with { Key = "s2", Seasons = [2] };

    [Fact]
    public void NeverRequested() =>
        Assert.Equal(SeerrState.None, SeerrClient.StateOf(JsonNode.Parse("""{"mediaInfo":null}""")!, Movie));

    [Theory]
    [InlineData(1, SeerrState.None)]
    [InlineData(2, SeerrState.Pending)]
    [InlineData(3, SeerrState.Processing)]
    [InlineData(4, SeerrState.Partial)]
    [InlineData(5, SeerrState.Available)]
    [InlineData(6, SeerrState.Blocked)]
    [InlineData(7, SeerrState.None)]
    public void MovieFollowsMediaStatus(int status, SeerrState expected) =>
        Assert.Equal(expected, SeerrClient.StateOf(new JsonObject { ["mediaInfo"] = new JsonObject { ["status"] = status } }, Movie));

    [Fact]
    public void WholeShowUsesTheShowStatus() =>
        Assert.Equal(SeerrState.Partial, SeerrClient.StateOf(Show(4, (1, 5), (2, 1)), WholeShow));

    [Fact]
    public void SeasonNodeIsAvailableOnlyWhenItsSeasonIs()
    {
        Assert.Equal(SeerrState.Available, SeerrClient.StateOf(Show(4, (1, 1), (2, 5)), SeasonTwo));
        Assert.Equal(SeerrState.None, SeerrClient.StateOf(Show(4, (1, 5), (2, 1)), SeasonTwo));
    }

    [Fact]
    public void SeasonNodeShowsItsOwnRequest() =>
        Assert.Equal(SeerrState.Processing, SeerrClient.StateOf(Show(4, (1, 5), (2, 3)), SeasonTwo));

    [Fact]
    public void SeasonNodeFallsBackToAPendingShowRequest() =>
        Assert.Equal(SeerrState.Pending, SeerrClient.StateOf(Show(2), SeasonTwo));

    [Fact]
    public void SeasonCoveredBySomeoneElsesApprovedRequest()
    {
        // What If...?: season 1 still unknown in Seerr, but an approved request covers seasons 1 to 3.
        var title = WithRequest(Show(4, (1, 1), (2, 5), (3, 5)), status: 2, 1, 2, 3);
        Assert.Equal(SeerrState.Processing, SeerrClient.StateOf(title, WholeShow with { Seasons = [1] }));
    }

    [Fact]
    public void SeasonCoveredByAPendingRequest() =>
        Assert.Equal(SeerrState.Pending, SeerrClient.StateOf(WithRequest(Show(4, (1, 5), (2, 1)), status: 1, 2), SeasonTwo));

    [Theory]
    [InlineData(3)]
    [InlineData(5)]
    public void DeclinedAndCompletedRequestsDontCount(int status) =>
        Assert.Equal(SeerrState.None, SeerrClient.StateOf(WithRequest(Show(4, (1, 5), (2, 1)), status, 2), SeasonTwo));

    [Fact]
    public void A4kRequestDoesntCount()
    {
        var title = WithRequest(Show(4, (1, 5), (2, 1)), status: 2, 2);
        title["mediaInfo"]!["requests"]![0]!["is4k"] = true;
        Assert.Equal(SeerrState.None, SeerrClient.StateOf(title, SeasonTwo));
    }

    [Fact]
    public void WholeShowWithEveryMissingSeasonRequested()
    {
        var title = WithRequest(Show(4, (1, 5), (2, 1), (3, 1)), status: 2, 2, 3);
        title["seasons"] = new JsonArray(new JsonObject { ["seasonNumber"] = 0 }, new JsonObject { ["seasonNumber"] = 1 }, new JsonObject { ["seasonNumber"] = 2 }, new JsonObject { ["seasonNumber"] = 3 });
        Assert.Equal(SeerrState.Processing, SeerrClient.StateOf(title, WholeShow));
    }

    [Fact]
    public void WholeShowWithOneSeasonLeftToRequest()
    {
        var title = WithRequest(Show(4, (1, 5), (2, 1), (3, 1)), status: 2, 2);
        title["seasons"] = new JsonArray(new JsonObject { ["seasonNumber"] = 1 }, new JsonObject { ["seasonNumber"] = 2 }, new JsonObject { ["seasonNumber"] = 3 });
        Assert.Equal(SeerrState.Partial, SeerrClient.StateOf(title, WholeShow));
    }

    [Fact]
    public void SeasonNumbersSkipSpecials() =>
        Assert.Equal([1, 2, 3], SeerrClient.SeasonNumbers(JsonNode.Parse("""{"seasons":[{"seasonNumber":0},{"seasonNumber":1},{"seasonNumber":2},{"seasonNumber":3}]}""")));

    private static JsonNode WithRequest(JsonNode title, int status, params int[] seasons)
    {
        title["mediaInfo"]!["requests"] = new JsonArray(new JsonObject
        {
            ["status"] = status,
            ["is4k"] = false,
            ["seasons"] = new JsonArray(seasons.Select(n => (JsonNode)new JsonObject { ["seasonNumber"] = n }).ToArray()),
        });
        return title;
    }

    private static JsonNode Show(int status, params (int Season, int Status)[] seasons) =>
        new JsonObject
        {
            ["mediaInfo"] = new JsonObject
            {
                ["status"] = status,
                ["seasons"] = new JsonArray(seasons.Select(s => (JsonNode)new JsonObject { ["seasonNumber"] = s.Season, ["status"] = s.Status }).ToArray()),
            },
        };
}
