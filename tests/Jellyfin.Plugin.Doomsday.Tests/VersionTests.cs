using System.Text;
using System.Text.Json;
using Jellyfin.Extensions.Json;
using Jellyfin.Plugin.Doomsday.Api;
using Jellyfin.Plugin.Doomsday.Packs;

namespace Jellyfin.Plugin.Doomsday.Tests;

public class VersionTests
{
    private static readonly PackRegistry Registry = new();

    [Fact]
    public void HashIsSha256OfTheNodeKeysInPackOrder()
    {
        // Clients compute the same: sha256("a\nb").hexdigest() in Python.
        Assert.Equal("7e18f737311b2dc3b2f269dd78396b0351f14fb66efa879f768cb23181883c78", PackRegistry.NodeKeysHash(Pack("a", "b")));
        Assert.NotEqual(PackRegistry.NodeKeysHash(Pack("a", "b")), PackRegistry.NodeKeysHash(Pack("b", "a")));
    }

    [Fact]
    public void ListsFeaturesAndEveryPack()
    {
        var version = VersionResponse.Create("1.0.1.7", Registry.All);
        Assert.Equal("1.0.1.7", version.Plugin);
        Assert.Equal(1, version.ApiLevel);
        Assert.Equal(["gray", "finaleItem"], version.Features);
        var mcu = Assert.Single(version.Packs, p => p.Id == "mcu");
        Assert.Equal(Registry.Get("mcu")!.Version, mcu.Version);
        Assert.Matches("^[0-9a-f]{64}$", mcu.Hash);
    }

    [Fact]
    public void SerializesAsTheServerWritesIt()
    {
        var json = JsonSerializer.Serialize(VersionResponse.Create("1.0.1.7", [Pack("a", "b")]), JsonDefaults.Options);
        Assert.Equal(
            """{"Plugin":"1.0.1.7","ApiLevel":1,"Features":["gray","finaleItem"],"Packs":[{"Id":"t","Version":3,"Hash":"7e18f737311b2dc3b2f269dd78396b0351f14fb66efa879f768cb23181883c78"}]}""",
            json);
    }

    private static PathPack Pack(params string[] keys)
    {
        var json = JsonSerializer.Serialize(new
        {
            id = "t",
            name = "T",
            version = 3,
            nodes = keys.Select((k, i) => new { key = k, tmdb = i + 1, type = "movie", title = k, year = 2000 }),
            routes = new { r = new { name = "R", keys } },
        });
        using var stream = new MemoryStream(Encoding.UTF8.GetBytes(json));
        return PackRegistry.Parse(stream);
    }
}
