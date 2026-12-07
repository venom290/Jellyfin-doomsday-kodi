using Jellyfin.Plugin.Doomsday.Paths;

namespace Jellyfin.Plugin.Doomsday.Tests;

public class StatusRulesTests
{
    [Theory]
    [InlineData(true, 0, NodeStatus.Watched)]
    [InlineData(true, 500, NodeStatus.Watched)]
    [InlineData(false, 500, NodeStatus.InProgress)]
    [InlineData(false, 0, NodeStatus.Owned)]
    public void Movie(bool played, long ticks, NodeStatus expected) =>
        Assert.Equal(expected, StatusRules.ForMovie(played, ticks));

    [Theory]
    [InlineData(0, 0, false, NodeStatus.Missing)]
    [InlineData(6, 6, false, NodeStatus.Watched)]
    [InlineData(6, 2, false, NodeStatus.InProgress)]
    [InlineData(6, 0, true, NodeStatus.InProgress)]
    [InlineData(6, 0, false, NodeStatus.Owned)]
    public void Seasons(int owned, int watched, bool resume, NodeStatus expected) =>
        Assert.Equal(expected, StatusRules.ForSeasons(owned, watched, resume));

    [Fact]
    public void NextUpPrefersInProgress()
    {
        var s = new[] { NodeStatus.Watched, NodeStatus.Owned, NodeStatus.Missing, NodeStatus.InProgress };
        Assert.Equal(3, StatusRules.NextUp(s));
    }

    [Fact]
    public void NextUpSkipsMissingAndWatched()
    {
        var s = new[] { NodeStatus.Watched, NodeStatus.Missing, NodeStatus.Owned, NodeStatus.Owned };
        Assert.Equal(2, StatusRules.NextUp(s));
    }

    [Fact]
    public void NextUpIsNullWhenNothingLeft()
    {
        Assert.Null(StatusRules.NextUp([NodeStatus.Watched, NodeStatus.Missing]));
    }
}
