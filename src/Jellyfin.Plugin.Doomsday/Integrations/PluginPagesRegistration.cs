using Jellyfin.Plugin.Doomsday.Packs;
using Jellyfin.Plugin.Doomsday.Paths;
using Microsoft.Extensions.Hosting;
using Microsoft.Extensions.Logging;

namespace Jellyfin.Plugin.Doomsday.Integrations;

/// <summary>
/// Adds a "Doomsday" entry to Jellyfin's web menu through the optional Plugin Pages plugin
/// (github.com/IAmParadox27/jellyfin-plugin-pages). Plugin Pages fetches /Doomsday/embed and
/// renders it inside the web app, so users stay signed in and in Jellyfin's navigation. Admins can
/// also give individual franchises their own menu link, which opens the app on that franchise.
/// </summary>
/// <remarks>
/// Plugin Pages has no NuGet package, so it's called by reflection, the same way its own docs
/// and Home Screen Sections do. Its RegisterPage takes a Newtonsoft JObject; we build one from
/// the parameter's own type so this plugin doesn't depend on Newtonsoft.
/// </remarks>
public sealed class PluginPagesRegistration : IHostedService
{
    internal const string PageId = "Jellyfin.Plugin.Doomsday";

    private readonly ILogger<PluginPagesRegistration> _logger;
    private readonly PackRegistry _packs;

    public PluginPagesRegistration(ILogger<PluginPagesRegistration> logger, PackRegistry packs)
    {
        _logger = logger;
        _packs = packs;
    }

    /// <summary>Gets a value indicating whether the page is currently registered with Plugin Pages.</summary>
    internal static bool Registered { get; private set; }

    /// <inheritdoc />
    public Task StartAsync(CancellationToken cancellationToken)
    {
        Sync();
        if (Plugin.Instance is not null)
        {
            Plugin.Instance.ConfigurationChanged += (_, _) => Sync();
        }

        return Task.CompletedTask;
    }

    /// <inheritdoc />
    public Task StopAsync(CancellationToken cancellationToken) => Task.CompletedTask;

    private void Sync()
    {
        try
        {
            var api = OptionalPlugins.FindType("Jellyfin.Plugin.PluginPages", "Jellyfin.Plugin.PluginPages.PluginInterface");
            if (api is null)
            {
                _logger.LogInformation("Plugin Pages isn't installed; Doomsday is available at /Doomsday/ only");
                return;
            }

            var config = Plugin.Instance?.Configuration;
            var registered = Sync(api, PageId, "/Doomsday/embed", "Doomsday", config?.ShowInJellyfinMenu ?? true);
            foreach (var pack in _packs.All)
            {
                var wanted = (config?.MenuPacks.Contains(pack.Id, StringComparer.OrdinalIgnoreCase) ?? false) && PathStateService.IsVisible(pack.Id);
                registered |= Sync(api, PageId + "." + pack.Id, "/Doomsday/embed?pack=" + Uri.EscapeDataString(pack.Id), pack.Name, wanted);
            }

            Registered = registered;
            _logger.LogInformation("Synced Doomsday's Jellyfin menu links via Plugin Pages");
        }
#pragma warning disable CA1031 // An optional integration must never break server startup.
        catch (Exception ex)
#pragma warning restore CA1031
        {
            _logger.LogWarning(ex, "Couldn't register with Plugin Pages; Doomsday is still available at /Doomsday/");
        }
    }

    private static bool Sync(Type api, string id, string url, string text, bool wanted)
    {
        if (wanted)
        {
            OptionalPlugins.InvokeWithJson(api, "RegisterPage", new { Id = id, Url = url, DisplayText = text, Icon = "route" });
        }
        else
        {
            api.GetMethod("RemovePage")?.Invoke(null, [id]);
        }

        return wanted;
    }
}
