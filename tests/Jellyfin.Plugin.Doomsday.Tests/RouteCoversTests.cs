using Jellyfin.Plugin.Doomsday.Covers;
using Jellyfin.Plugin.Doomsday.Packs;

namespace Jellyfin.Plugin.Doomsday.Tests;

public class RouteCoversTests
{
    [Fact]
    public void UnknownRoutesHaveNoCover() =>
        Assert.False(RouteCovers.Exists("mcu", "nope", CoverShape.Square));

    [Fact]
    public void ResourceNamesFollowTheConvention() =>
        Assert.Equal("covers/mcu-release-poster.jpg", RouteCovers.ResourceName("mcu", "release", CoverShape.Poster));
}
