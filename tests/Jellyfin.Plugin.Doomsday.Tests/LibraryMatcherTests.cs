using Jellyfin.Plugin.Doomsday.Packs;
using Jellyfin.Plugin.Doomsday.Paths;

namespace Jellyfin.Plugin.Doomsday.Tests;

public class LibraryMatcherTests
{
    private static readonly PathNode[] Nodes =
    [
        new() { Key = "iron-man", Tmdb = 1726, Imdb = "tt0371746", Type = NodeType.Movie, Title = "Iron Man", Year = 2008 },
        new() { Key = "hulk", Tmdb = 1724, Imdb = "tt0800080", Type = NodeType.Movie, Title = "The Incredible Hulk", Year = 2008 },
        new() { Key = "what-if-s1", Tmdb = 91363, Imdb = "tt10168312", Tvdb = 367147, Type = NodeType.Tv, Seasons = [1], Title = "What If...?", Year = 2021 },
        new() { Key = "what-if-s2", Tmdb = 91363, Imdb = "tt10168312", Tvdb = 367147, Type = NodeType.Tv, Seasons = [2], Title = "What If...?", Year = 2023 },
    ];

    private static readonly LibraryMatcher Matcher = new(Nodes);

    private static Dictionary<string, string> Ids(params (string Key, string Value)[] ids) =>
        ids.ToDictionary(i => i.Key, i => i.Value);

    [Fact]
    public void MatchesByTmdb() =>
        Assert.Equal(1726, Matcher.Match(NodeType.Movie, Ids(("Tmdb", "1726")), "Iron Man", null, 2008));

    [Fact]
    public void MatchesByImdbWhenTheLibraryHasNoTmdbId() =>
        Assert.Equal(1724, Matcher.Match(NodeType.Movie, Ids(("Imdb", "tt0800080")), "Der unglaubliche Hulk", null, 2008));

    [Fact]
    public void MatchesShowsByTvdb() =>
        Assert.Equal(91363, Matcher.Match(NodeType.Tv, Ids(("Tvdb", "367147")), "What If…?", null, 2021));

    [Fact]
    public void ProviderKeysAreCaseInsensitive() =>
        Assert.Equal(1726, Matcher.Match(NodeType.Movie, Ids(("imdb", "tt0371746")), "Iron Man", null, 2008));

    [Fact]
    public void TypeMustAgree() =>
        Assert.Null(Matcher.Match(NodeType.Tv, Ids(("Tmdb", "1726")), "Iron Man", null, 2008));

    [Fact]
    public void UnidentifiedItemsMatchByOriginalTitleAndYear() =>
        Assert.Equal(1724, Matcher.Match(NodeType.Movie, null, "Der unglaubliche Hulk", "The Incredible Hulk", 2008));

    [Fact]
    public void UnidentifiedItemsMatchByNameIgnoringPunctuationAndCase() =>
        Assert.Equal(91363, Matcher.Match(NodeType.Tv, Ids(), "what if", null, 2021));

    [Fact]
    public void TitleFallbackAllowsAYearEitherSide() =>
        Assert.Equal(1726, Matcher.Match(NodeType.Movie, null, "Iron Man", null, 2009));

    [Fact]
    public void TitleFallbackRejectsOtherYears() =>
        Assert.Null(Matcher.Match(NodeType.Movie, null, "Iron Man", null, 1994));

    [Fact]
    public void IdentifiedItemsNeverFallBackToTitles() =>
        Assert.Null(Matcher.Match(NodeType.Movie, Ids(("Tmdb", "999999")), "Iron Man", null, 2008));

    [Fact]
    public void FilterCoversEveryProviderOnce()
    {
        var filter = Matcher.ProviderIdFilter;
        Assert.Equal(["1724", "1726", "91363"], filter["Tmdb"].Order());
        Assert.Equal(3, filter["Imdb"].Length);
        Assert.Equal(["367147"], filter["Tvdb"]);
    }

    [Theory]
    [InlineData("The Incredible Hulk", "incrediblehulk")]
    [InlineData("What If...?", "whatif")]
    [InlineData("Thunderbolts*", "thunderbolts")]
    [InlineData("Pokémon", "pokemon")]
    public void NormalizesTitles(string title, string expected) =>
        Assert.Equal(expected, LibraryMatcher.Normalize(title));
}
