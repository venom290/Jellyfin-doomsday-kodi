using Jellyfin.Plugin.Doomsday.Packs;
using Jellyfin.Plugin.Doomsday.Paths;
using Microsoft.Extensions.Logging.Abstractions;

namespace Jellyfin.Plugin.Doomsday.Tests;

public sealed class CustomRoutesTests : IDisposable
{
    private static readonly PathPack Pack = new()
    {
        Id = "t",
        Name = "Test",
        Version = 1,
        Nodes = new[] { "a", "b", "c" }.Select((k, i) => new PathNode { Key = k, Tmdb = i + 1, Type = NodeType.Movie, Title = k.ToUpperInvariant(), Year = 2000 + i }).ToList(),
        Routes = new Dictionary<string, PathRoute>
        {
            ["release"] = new() { Name = "Release", Keys = ["a", "b", "c"] },
            ["story"] = new() { Name = "Story", Keys = ["c", "a", "b"] },
        },
    };

    private readonly string _dir = Path.Combine(Path.GetTempPath(), "doomsday-custom-" + Guid.NewGuid().ToString("N"));

    private string File => Path.Combine(_dir, "custom-routes.json");

    [Fact]
    public void CleanTrimsTheNameAndDropsRepeats()
    {
        var route = CustomRoutes.Clean(Pack, "  Our rewatch ", "story", ["b", "a", "b"], out var error);
        Assert.Null(error);
        Assert.Equal("Our rewatch", route!.Name);
        Assert.Equal("story", route.Base);
        Assert.Equal(["b", "a"], route.Keys);
    }

    [Fact]
    public void CleanFillsInTheNameAndBase()
    {
        var route = CustomRoutes.Clean(Pack, " ", "nope", ["c"], out _)!;
        Assert.Equal(CustomRoutes.DefaultName, route.Name);
        Assert.Equal("release", route.Base);
    }

    [Theory]
    [InlineData(new string[0], "at least one title")]
    [InlineData(new[] { "a", "z" }, "'z' isn't a title")]
    public void CleanRefusesBadOrders(string[] keys, string message)
    {
        Assert.Null(CustomRoutes.Clean(Pack, null, null, keys, out var error));
        Assert.Contains(message, error, StringComparison.Ordinal);
    }

    [Fact]
    public void CleanRefusesALongName()
    {
        Assert.Null(CustomRoutes.Clean(Pack, new string('x', CustomRoutes.MaxNameLength + 1), null, ["a"], out var error));
        Assert.NotNull(error);
    }

    [Fact]
    public void OrdersSurviveARestartAndCanBeRemoved()
    {
        var user = Guid.NewGuid();
        new CustomRoutes(NullLogger<CustomRoutes>.Instance, File).Set(user, "t", new CustomRoute("Mine", "release", ["c", "b"]));

        var reloaded = new CustomRoutes(NullLogger<CustomRoutes>.Instance, File);
        var route = reloaded.GetRoute(user, Pack)!;
        Assert.Equal("Mine", route.Name);
        Assert.Equal(["c", "b"], route.Keys);
        Assert.Null(reloaded.GetRoute(Guid.NewGuid(), Pack));

        Assert.True(reloaded.Remove(user, "t"));
        Assert.Null(new CustomRoutes(NullLogger<CustomRoutes>.Instance, File).Get(user, "t"));
    }

    [Fact]
    public void TitlesAPackDroppedAreLeftOut()
    {
        var user = Guid.NewGuid();
        var store = new CustomRoutes(NullLogger<CustomRoutes>.Instance, File);
        store.Set(user, "t", new CustomRoute("Mine", "release", ["gone", "b"]));
        Assert.Equal(["b"], store.GetRoute(user, Pack)!.Keys);

        store.Set(user, "t", new CustomRoute("Mine", "release", ["gone"]));
        Assert.Null(store.GetRoute(user, Pack));
    }

    [Fact]
    public void ACorruptFileMeansNoOrders()
    {
        Directory.CreateDirectory(_dir);
        System.IO.File.WriteAllText(File, "{not json");
        Assert.Null(new CustomRoutes(NullLogger<CustomRoutes>.Instance, File).Get(Guid.NewGuid(), "t"));
    }

    public void Dispose()
    {
        if (Directory.Exists(_dir))
        {
            Directory.Delete(_dir, recursive: true);
        }
    }
}
