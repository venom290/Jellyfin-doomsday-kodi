using Jellyfin.Plugin.Doomsday.Paths;

namespace Jellyfin.Plugin.Doomsday.Tests;

public class ActorsTests
{
    [Theory]
    [InlineData("Robert Downey Jr.", "robert-downey-jr")]
    [InlineData("Zoe Saldaña", "zoe-saldana")]
    [InlineData("Daniel Brühl", "daniel-bruhl")]
    [InlineData("Vincent D'Onofrio", "vincent-d-onofrio")]
    [InlineData("  Ke Huy Quan ", "ke-huy-quan")]
    public void SlugsAreUrlSafe(string actor, string expected) => Assert.Equal(expected, Actors.Slug(actor));
}
