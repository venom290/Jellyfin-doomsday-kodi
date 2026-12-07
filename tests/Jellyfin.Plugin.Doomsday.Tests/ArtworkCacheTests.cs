using Jellyfin.Plugin.Doomsday.Artwork;
using Microsoft.Extensions.Logging.Abstractions;
using SkiaSharp;

namespace Jellyfin.Plugin.Doomsday.Tests;

public sealed class ArtworkCacheTests : IDisposable
{
    private readonly string _folder = Directory.CreateTempSubdirectory("doomsday-art-").FullName;
    private readonly ArtworkCache _cache;

    public ArtworkCacheTests()
    {
        // Greyscale variants only read and write files, so the TMDB lookup services aren't needed.
        _cache = new ArtworkCache(null!, null!, NullLogger<ArtworkCache>.Instance, _folder);
    }

    public void Dispose() => Directory.Delete(_folder, recursive: true);

    [Fact]
    public async Task GrayCopyIsCachedBesideTheOriginal()
    {
        var poster = Write("poster-movie-1726.jpg", ImageEffectsTests.TwoColours(40, 60, SKColors.Red, SKColors.Red));

        var gray = await _cache.GetGrayAsync(poster, CancellationToken.None);

        Assert.Equal(Path.Combine(_folder, "poster-movie-1726-gray.jpg"), gray);
        using (var image = ImageEffectsTests.Decode(await File.ReadAllBytesAsync(gray)))
        {
            ImageEffectsTests.AssertGray(image.GetPixel(20, 30), 54);
        }

        // Made once: a second request serves the same file without re-encoding it.
        var written = File.GetLastWriteTimeUtc(gray);
        Assert.Equal(gray, await _cache.GetGrayAsync(poster, CancellationToken.None));
        Assert.Equal(written, File.GetLastWriteTimeUtc(gray));
        Assert.True(File.Exists(poster));
    }

    [Fact]
    public async Task ServesTheOriginalWhenTheCopyCantBeMade()
    {
        var person = Write("person-someone.jpg", "not an image"u8.ToArray());

        Assert.Equal(person, await _cache.GetGrayAsync(person, CancellationToken.None));
        Assert.False(File.Exists(Path.Combine(_folder, "person-someone-gray.jpg")));

        // And keeps doing so without trying again on every request.
        Assert.Equal(person, await _cache.GetGrayAsync(person, CancellationToken.None));
    }

    [Fact]
    public async Task LibraryImagesAreScaledAndRemadeWhenTheSourceChanges()
    {
        var source = Write("source.png", ImageEffectsTests.TwoColours(400, 600, SKColors.Blue, SKColors.Blue));
        var id = Guid.Parse("0c1f5e3c-8a4b-4d2e-9f6a-7b8c9d0e1f2a");

        var gray = await _cache.GetItemImageAsync(id, source, 160, gray: true, CancellationToken.None);
        var colour = await _cache.GetItemImageAsync(id, source, 160, gray: false, CancellationToken.None);

        Assert.Equal(Path.Combine(_folder, "item-0c1f5e3c8a4b4d2e9f6a7b8c9d0e1f2a-w160-gray.jpg"), gray);
        Assert.Equal(Path.Combine(_folder, "item-0c1f5e3c8a4b4d2e9f6a7b8c9d0e1f2a-w160.jpg"), colour);
        using (var image = ImageEffectsTests.Decode(await File.ReadAllBytesAsync(gray)))
        {
            Assert.Equal(160, image.Width);
            Assert.Equal(240, image.Height);
            ImageEffectsTests.AssertGray(image.GetPixel(80, 120), 18);
        }

        using (var image = ImageEffectsTests.Decode(await File.ReadAllBytesAsync(colour)))
        {
            Assert.True(image.GetPixel(80, 120).Blue > 200);
        }

        // A new photo in the library replaces the cached copy.
        Write("source.png", ImageEffectsTests.TwoColours(400, 600, SKColors.White, SKColors.White));
        File.SetLastWriteTimeUtc(source, File.GetLastWriteTimeUtc(gray).AddMinutes(1));
        Assert.Equal(gray, await _cache.GetItemImageAsync(id, source, 160, gray: true, CancellationToken.None));
        using (var image = ImageEffectsTests.Decode(await File.ReadAllBytesAsync(gray)))
        {
            ImageEffectsTests.AssertGray(image.GetPixel(80, 120), 255);
        }
    }

    [Fact]
    public async Task UnreadableLibraryImagesAreServedAsTheyAre()
    {
        var source = Write("source.webp", "RIFF0000WEBPjunk"u8.ToArray());
        Assert.Equal(source, await _cache.GetItemImageAsync(Guid.NewGuid(), source, 240, gray: true, CancellationToken.None));
    }

    [Theory]
    [InlineData(null, 480)]
    [InlineData(1, 80)]
    [InlineData(240, 240)]
    [InlineData(241, 320)]
    [InlineData(440, 480)]
    [InlineData(100000, 1280)]
    public void WidthsSnapToAFewSizes(int? requested, int expected) => Assert.Equal(expected, ArtworkCache.SnapWidth(requested));

    private string Write(string name, byte[] bytes)
    {
        var path = Path.Combine(_folder, name);
        File.WriteAllBytes(path, bytes);
        return path;
    }
}
