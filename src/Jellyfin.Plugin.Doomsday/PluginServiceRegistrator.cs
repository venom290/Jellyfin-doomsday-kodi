using Jellyfin.Plugin.Doomsday.Packs;
using Jellyfin.Plugin.Doomsday.Paths;
using MediaBrowser.Controller;
using MediaBrowser.Controller.Plugins;
using Microsoft.Extensions.DependencyInjection;

namespace Jellyfin.Plugin.Doomsday;

/// <summary>Registers the plugin's services with Jellyfin's container.</summary>
public class PluginServiceRegistrator : IPluginServiceRegistrator
{
    /// <inheritdoc />
    public void RegisterServices(IServiceCollection serviceCollection, IServerApplicationHost applicationHost)
    {
        serviceCollection.AddSingleton<PackRegistry>();
        serviceCollection.AddSingleton<PathStateService>();
        serviceCollection.AddSingleton<PackChoices>();
        serviceCollection.AddSingleton<CustomRoutes>();
        serviceCollection.AddSingleton<WatchedElsewhere>();
        serviceCollection.AddSingleton<Seerr.SeerrClient>();
        serviceCollection.AddSingleton<Covers.RouteCovers>();
        serviceCollection.AddSingleton<PlaylistService>();
        serviceCollection.AddSingleton<CollectionService>();
        serviceCollection.AddSingleton<Artwork.ArtworkCache>();
        serviceCollection.AddHostedService<Integrations.PluginPagesRegistration>();
        serviceCollection.AddHostedService<Integrations.HeaderButtonRegistration>();
    }
}
