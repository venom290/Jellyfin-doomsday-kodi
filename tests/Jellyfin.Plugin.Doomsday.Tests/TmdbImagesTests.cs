using Jellyfin.Plugin.Doomsday.Artwork;

namespace Jellyfin.Plugin.Doomsday.Tests;

public class TmdbImagesTests
{
    [Theory]
    [InlineData("https://image.tmdb.org/t/p/original/6WBeq.jpg", TmdbImageSize.Poster, "https://image.tmdb.org/t/p/w342/6WBeq.jpg")]
    [InlineData("https://image.tmdb.org/t/p/w1280/abc.png", TmdbImageSize.Profile, "https://image.tmdb.org/t/p/w185/abc.png")]
    public void ResizesTmdbUrls(string input, TmdbImageSize size, string expected) =>
        Assert.Equal(expected, TmdbImages.Resize(input, size));

    [Fact]
    public void LeavesOtherHostsAlone()
    {
        const string Url = "https://assets.fanart.tv/fanart/movies/1726/movieposter/x.jpg";
        Assert.Equal(Url, TmdbImages.Resize(Url, TmdbImageSize.Poster));
    }

    [Fact]
    public void BuildsFileUrls() =>
        Assert.Equal("https://image.tmdb.org/t/p/w1280/abc.jpg", TmdbImages.FileUrl("abc.jpg", TmdbImageSize.Backdrop));
}
