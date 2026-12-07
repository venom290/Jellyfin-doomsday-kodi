using System.Reflection;
using System.Text.Json;
using Jellyfin.Database.Implementations.Entities;
using Jellyfin.Extensions.Json;
using Jellyfin.Plugin.Doomsday.Packs;
using Jellyfin.Plugin.Doomsday.Paths;
using MediaBrowser.Controller.Entities;
using MediaBrowser.Controller.Entities.Movies;
using MediaBrowser.Controller.Library;
using MediaBrowser.Model.Entities;

namespace Jellyfin.Plugin.Doomsday.Tests;

public class FinaleItemTests
{
    private static readonly PackRegistry Registry = new();
    private static readonly PackFinale McuFinale = Registry.Get("mcu")!.Finale!;

    [Fact]
    public void FinaleHasItsLibraryItemOnceOwned()
    {
        var finale = MovieWithTmdb(McuFinale.Tmdb!.Value);
        var ironMan = MovieWithTmdb(Registry.Get("mcu")!.Nodes.Single(n => n.Key == "iron-man").Tmdb);

        var state = Service(finale, ironMan).GetState(TestUser(), "mcu", "release")!;

        Assert.Equal(finale.Id, state.Finale!.ItemId);
        Assert.Equal(ironMan.Id, state.Nodes.Single(n => n.Key == "iron-man").ItemId);
        Assert.Equal(1, state.Progress.Owned); // the finale isn't a node: progress is unchanged
        Assert.DoesNotContain(state.Nodes, n => n.ItemId == finale.Id);
    }

    [Fact]
    public void FinaleKeepsThePacksFieldsAndHasNoItemUntilOwned()
    {
        var state = Service().GetState(TestUser(), "mcu", "essentials")!;

        Assert.Null(state.Finale!.ItemId);
        Assert.Equal(McuFinale.Title, state.Finale.Title);
        Assert.Equal(McuFinale.Tmdb, state.Finale.Tmdb);
        Assert.Equal(McuFinale.ReleaseDate, state.Finale.ReleaseDate);
        Assert.Equal(McuFinale.Backdrop, state.Finale.Backdrop);
        Assert.Equal(McuFinale.Introduces, state.Finale.Introduces);
    }

    [Fact]
    public void SerializesThePackFieldsPlusItemId()
    {
        var id = Guid.Parse("6f9619ff-8b86-d011-b42d-00c04fc964ff");
        using var owned = JsonDocument.Parse(JsonSerializer.Serialize(new FinaleState(McuFinale) { ItemId = id }, JsonDefaults.Options));
        var props = owned.RootElement.EnumerateObject().Select(p => p.Name).ToHashSet();
        Assert.Superset(new HashSet<string> { "Title", "Tmdb", "Type", "ReleaseDate", "Introduces", "Backdrop", "ItemId" }, props);
        Assert.Equal("movie", owned.RootElement.GetProperty("Type").GetString());
        Assert.Equal("2026-12-18", owned.RootElement.GetProperty("ReleaseDate").GetString());
        Assert.Equal("6f9619ff8b86d011b42d00c04fc964ff", owned.RootElement.GetProperty("ItemId").GetString()); // like node ItemIds

        // Jellyfin leaves out nulls: a client sees no ItemId until the title is owned.
        using var missing = JsonDocument.Parse(JsonSerializer.Serialize(new FinaleState(McuFinale), JsonDefaults.Options));
        Assert.False(missing.RootElement.TryGetProperty("ItemId", out _));
    }

    private static PathStateService Service(params BaseItem[] library)
    {
        var libraryManager = Fake<ILibraryManager>.Create((method, args) => method.Name switch
        {
            nameof(ILibraryManager.GetItemList) => Matching(library, (InternalItemsQuery)args![0]!),
            nameof(ILibraryManager.GetPerson) => null,
            _ => throw new NotSupportedException(method.Name),
        });
        var userData = Fake<IUserDataManager>.Create((method, _) => method.Name switch
        {
            nameof(IUserDataManager.GetUserDataBatch) => new Dictionary<Guid, UserItemData>(),
            _ => throw new NotSupportedException(method.Name),
        });
        return new PathStateService(libraryManager, userData, Registry);
    }

    /// <summary>What the library returns for the service's provider-id query.</summary>
    private static List<BaseItem> Matching(IEnumerable<BaseItem> library, InternalItemsQuery query)
    {
        var tmdb = query.HasAnyProviderIds?.GetValueOrDefault(MetadataProvider.Tmdb.ToString()) ?? [];
        return library.Where(i => tmdb.Contains(i.GetProviderId(MetadataProvider.Tmdb))).ToList();
    }

    private static Movie MovieWithTmdb(int tmdb)
    {
        var movie = new Movie { Id = Guid.NewGuid(), Name = "Movie " + tmdb };
        movie.SetProviderId(MetadataProvider.Tmdb, tmdb.ToString(System.Globalization.CultureInfo.InvariantCulture));
        return movie;
    }

    private static User TestUser() => new("tester", "DefaultAuthenticationProvider", "DefaultPasswordResetProvider");

    /// <summary>A stand-in for a Jellyfin service interface; calls go to one handler.</summary>
    public class Fake<T> : DispatchProxy
        where T : class
    {
        private Func<MethodInfo, object?[]?, object?> _handler = (_, _) => null;

        public static T Create(Func<MethodInfo, object?[]?, object?> handler)
        {
            var proxy = Create<T, Fake<T>>();
            ((Fake<T>)(object)proxy)._handler = handler;
            return proxy;
        }

        protected override object? Invoke(MethodInfo? targetMethod, object?[]? args) => _handler(targetMethod!, args);
    }
}
