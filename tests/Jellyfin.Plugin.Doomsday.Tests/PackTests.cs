using System.Text;
using Jellyfin.Plugin.Doomsday.Packs;

namespace Jellyfin.Plugin.Doomsday.Tests;

public class PackTests
{
    private static readonly PackRegistry Registry = new();

    [Fact]
    public void ShippedPacksLoadAndValidate()
    {
        Assert.NotEmpty(Registry.All);
        foreach (var pack in Registry.All)
        {
            Assert.Empty(PackValidator.Validate(pack));
        }
    }

    [Fact]
    public void McuPackHasTheThreeRoutes()
    {
        var mcu = Registry.Get("mcu");
        Assert.NotNull(mcu);
        Assert.Equal(["chronological", "essentials", "release"], mcu.Routes.Keys.Order());
        Assert.Equal(new DateOnly(2026, 12, 18), mcu.Finale!.ReleaseDate);
    }

    [Fact]
    public void FullRoutesCoverEveryNode()
    {
        var mcu = Registry.Get("mcu")!;
        var all = mcu.Nodes.Select(n => n.Key).Order().ToList();
        Assert.Equal(all, mcu.Routes["release"].Keys.Order());
        Assert.Equal(all, mcu.Routes["chronological"].Keys.Order());
    }

    [Fact]
    public void ReleaseRouteIsInYearOrder()
    {
        var mcu = Registry.Get("mcu")!;
        var byKey = mcu.Nodes.ToDictionary(n => n.Key);
        var years = mcu.Routes["release"].Keys.Select(k => byKey[k].Year).ToList();
        Assert.Equal(years.Order(), years);
    }

    [Fact]
    public void McuNodesHaveImdbAndTvdbIds()
    {
        var mcu = Registry.Get("mcu")!;
        Assert.All(mcu.Nodes, n => Assert.NotNull(n.Imdb));
        Assert.All(mcu.Nodes.Where(n => n.Type == NodeType.Tv), n => Assert.NotNull(n.Tvdb));
        Assert.Equal("tt0371746", mcu.Nodes.Single(n => n.Key == "iron-man").Imdb);
    }

    [Fact]
    public void TvNodesParseSeasons()
    {
        var loki = Registry.Get("mcu")!.Nodes.Single(n => n.Key == "loki-s2");
        Assert.Equal(NodeType.Tv, loki.Type);
        Assert.Equal([2], loki.Seasons!);
    }

    [Fact]
    public void ValidatorCatchesUnknownAndDuplicateKeys()
    {
        var pack = Parse("""
            {"id":"t","name":"T","version":1,
             "nodes":[{"key":"a","tmdb":1,"type":"movie","title":"A","year":2000},
                      {"key":"a","tmdb":2,"type":"movie","title":"A2","year":2001}],
             "routes":{"r":{"name":"R","keys":["a","b","a"]}}}
            """, validate: false);
        var errors = PackValidator.Validate(pack);
        Assert.Contains(errors, e => e.Contains("duplicate node key 'a'", StringComparison.Ordinal));
        Assert.Contains(errors, e => e.Contains("unknown key 'b'", StringComparison.Ordinal));
        Assert.Contains(errors, e => e.Contains("lists 'a' twice", StringComparison.Ordinal));
    }

    [Fact]
    public void ValidatorChecksExternalIds()
    {
        var pack = Parse("""
            {"id":"t","name":"T","version":1,
             "nodes":[{"key":"m","tmdb":1,"imdb":"nm123","tvdb":9,"type":"movie","title":"M","year":2000},
                      {"key":"s1","tmdb":5,"imdb":"tt0000005","tvdb":50,"type":"tv","seasons":[1],"title":"S","year":2000},
                      {"key":"s2","tmdb":5,"imdb":"tt0000005","tvdb":51,"type":"tv","seasons":[2],"title":"S","year":2001}],
             "routes":{"r":{"name":"R","keys":["m","s1","s2"]}}}
            """, validate: false);
        var errors = PackValidator.Validate(pack);
        Assert.Contains(errors, e => e.Contains("invalid IMDb id 'nm123'", StringComparison.Ordinal));
        Assert.Contains(errors, e => e.Contains("'m' has a TVDB id but is not tv", StringComparison.Ordinal));
        Assert.Contains(errors, e => e.Contains("different IMDb or TVDB ids", StringComparison.Ordinal));
    }

    [Fact]
    public void ValidatorKeepsTheCustomRouteIdFree()
    {
        var pack = Parse("""
            {"id":"t","name":"T","version":1,
             "nodes":[{"key":"a","tmdb":1,"type":"movie","title":"A","year":2000}],
             "routes":{"mine":{"name":"Mine","keys":["a"]}}}
            """, validate: false);
        Assert.Contains(PackValidator.Validate(pack), e => e.Contains("route id 'mine' is kept", StringComparison.Ordinal));
    }

    [Fact]
    public void ValidatorChecksCategoryAndPopularity()
    {
        var pack = Parse("""
            {"id":"t","name":"T","version":1,"category":"westerns","popularity":120,
             "nodes":[{"key":"a","tmdb":1,"type":"movie","title":"A","year":2000}],
             "routes":{"r":{"name":"R","keys":["a"]}}}
            """, validate: false);
        var errors = PackValidator.Validate(pack);
        Assert.Contains(errors, e => e.Contains("unknown category 'westerns'", StringComparison.Ordinal));
        Assert.Contains(errors, e => e.Contains("popularity 120", StringComparison.Ordinal));
    }

    [Fact]
    public void PacksAreListedByShelfThenPopularity()
    {
        var all = Registry.All;
        Assert.Equal("mcu", all[0].Id);
        Assert.All(all, p => Assert.NotNull(p.Category));
        var ranks = all.Select(p => PackCategories.Rank(p.Category)).ToList();
        Assert.Equal(ranks.Order().ToList(), ranks);
        foreach (var shelf in all.GroupBy(p => p.Category))
        {
            var pops = shelf.Select(p => p.Popularity).ToList();
            Assert.Equal(pops.OrderDescending().ToList(), pops);
        }
    }

    [Fact]
    public void CategoryLabelsFallBackToTheLastShelf()
    {
        Assert.Equal("Superheroes", PackCategories.Label("superheroes"));
        Assert.Equal("More franchises", PackCategories.Label(null));
        Assert.Equal("More franchises", PackCategories.Label("nope"));
    }

    [Fact]
    public void ValidatorAllowsSameShowWithDistinctSeasons()
    {
        var pack = Parse("""
            {"id":"t","name":"T","version":1,
             "nodes":[{"key":"s1","tmdb":5,"type":"tv","seasons":[1],"title":"S","year":2000},
                      {"key":"s2","tmdb":5,"type":"tv","seasons":[2],"title":"S","year":2001}],
             "routes":{"r":{"name":"R","keys":["s1","s2"]}}}
            """, validate: false);
        Assert.Empty(PackValidator.Validate(pack));
    }

    [Fact]
    public void ValidatorRejectsACharacterIntroducedTwice()
    {
        var pack = Parse("""
            {"id":"t","name":"T","version":1,
             "nodes":[{"key":"a","tmdb":1,"type":"movie","title":"A","year":2000,"introduces":[{"name":"Hulk","actor":"Edward Norton"}]},
                      {"key":"b","tmdb":2,"type":"movie","title":"B","year":2001,"introduces":[{"name":"hulk","actor":"Mark Ruffalo"}]}],
             "routes":{"r":{"name":"R","keys":["a","b"]}}}
            """, validate: false);
        Assert.Contains(PackValidator.Validate(pack), e => e.Contains("'Hulk' is introduced more than once (a, b)", StringComparison.Ordinal));
    }

    [Fact]
    public void McuDebutsAreWhereTheyHappened()
    {
        var mcu = Registry.Get("mcu")!;
        string DebutOf(string name) => mcu.Nodes.Single(n => (n.Introduces ?? []).Any(c => c.Name == name)).Key;
        Assert.Equal("incredible-hulk", DebutOf("Hulk"));
        Assert.Equal("iron-man-2", DebutOf("Black Widow"));
        Assert.Equal("civil-war", DebutOf("Black Panther"));
        Assert.Equal("civil-war", DebutOf("Spider-Man"));
        Assert.Equal("guardians", DebutOf("Thanos"));
        Assert.Equal("what-if-s2", DebutOf("Kahhori"));
        Assert.Equal("visionquest", DebutOf("Jocasta"));
        Assert.Contains(mcu.Finale!.Introduces!, c => c.Name == "Doctor Doom");
    }

    [Theory]
    [InlineData("https://evil.example/x.jpg")]
    [InlineData("../art/x.jpg")]
    [InlineData("abc.gif")]
    public void CuratedImagesMustBeTmdbFileNames(string file)
    {
        var pack = Parse("""
            {"id":"t","name":"T","version":1,
             "finale":{"title":"F","type":"movie","releaseDate":"2030-01-01","backdrop":"FILE"},
             "nodes":[{"key":"a","tmdb":1,"type":"movie","title":"A","year":2000}],
             "routes":{"r":{"name":"R","keys":["a"]}}}
            """.Replace("FILE", file, StringComparison.Ordinal), validate: false);
        Assert.Contains(PackValidator.Validate(pack), e => e.Contains("invalid TMDB image", StringComparison.Ordinal));
    }

    [Fact]
    public void CuratedImagesAreTheOnlyOnesServed()
    {
        var mcu = Registry.Get("mcu")!;
        Assert.True(Registry.HasTmdbImage(mcu.Finale!.Backdrop!));
        Assert.True(Registry.HasTmdbImage(mcu.Finale.Introduces!.Single(c => c.Name == "Doctor Doom").Image!));
        Assert.False(Registry.HasTmdbImage("aaaaaaaaaaaaaaaa.jpg"));
    }

    [Fact]
    public void ValidatorChecksTheme()
    {
        var pack = Parse("""
            {"id":"t","name":"T","version":1,"theme":{"accent":"red","emblem":"logo"},
             "nodes":[{"key":"a","tmdb":1,"type":"movie","title":"A","year":2000}],
             "routes":{"r":{"name":"R","keys":["a"]}}}
            """, validate: false);
        var errors = PackValidator.Validate(pack);
        Assert.Contains(errors, e => e.Contains("accent 'red'", StringComparison.Ordinal));
        Assert.Contains(errors, e => e.Contains("emblem 'logo'", StringComparison.Ordinal));
    }

    [Fact]
    public void ThemeEmblemDefaultsToTheMask()
    {
        var pack = Parse("""
            {"id":"t","name":"T","version":1,"theme":{"accent":"#123456"},
             "nodes":[{"key":"a","tmdb":1,"type":"movie","title":"A","year":2000}],
             "routes":{"r":{"name":"R","keys":["a"]}}}
            """);
        Assert.Equal(PackTheme.DefaultEmblem, pack.Theme!.Emblem);
        Assert.True(PackTheme.EmblemExists(pack.Theme.Emblem));
    }

    [Fact]
    public void NoTwoFranchisesShareAnEmblem()
    {
        // Only Doomsday's own mask may repeat; anything else would make two header buttons look alike.
        var shared = Registry.All
            .Select(p => (p.Theme ?? PackTheme.Default).Emblem)
            .Where(e => e != PackTheme.DefaultEmblem)
            .GroupBy(e => e)
            .Where(g => g.Count() > 1)
            .Select(g => g.Key);
        Assert.Empty(shared);
    }

    [Fact]
    public void EveryShippedRouteHasBothCovers()
    {
        // Covers are rendered by scripts/covers.sh in CI, not committed, so a local build may have none.
        if (Environment.GetEnvironmentVariable("CI") is null)
        {
            return;
        }

        foreach (var pack in Registry.All)
        {
            foreach (var route in pack.Routes.Keys)
            {
                Assert.True(Covers.RouteCovers.Exists(pack.Id, route, Covers.CoverShape.Square), $"{pack.Id}/{route} square");
                Assert.True(Covers.RouteCovers.Exists(pack.Id, route, Covers.CoverShape.Poster), $"{pack.Id}/{route} poster");
            }
        }
    }

    [Fact]
    public void ParseRejectsInvalidPack()
    {
        var ex = Assert.Throws<InvalidDataException>(() => Parse("""
            {"id":"t","name":"T","version":1,
             "nodes":[{"key":"a","tmdb":1,"type":"movie","title":"A","year":2000}],
             "routes":{"r":{"name":"R","keys":["missing"]}}}
            """));
        Assert.Contains("unknown key 'missing'", ex.Message, StringComparison.Ordinal);
    }

    private static PathPack Parse(string json, bool validate = true)
    {
        using var stream = new MemoryStream(Encoding.UTF8.GetBytes(json));
        if (validate)
        {
            return PackRegistry.Parse(stream);
        }

        return System.Text.Json.JsonSerializer.Deserialize<PathPack>(stream, new System.Text.Json.JsonSerializerOptions { PropertyNameCaseInsensitive = true })!;
    }
}
