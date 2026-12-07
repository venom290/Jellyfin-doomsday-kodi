using Microsoft.Extensions.Hosting;
using Microsoft.Extensions.Logging;

namespace Jellyfin.Plugin.Doomsday.Integrations;

/// <summary>
/// Adds a "Doomsday" entry to Jellyfin's web menu through the optional Plugin Pages plugin
/// (github.com/IAmParadox27/jellyfin-plugin-pages). Plugin Pages fetches /Doomsday/embed and
/// renders it inside the web app, so users stay signed in and in Jellyfin's navigation.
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

    public PluginPagesRegistration(ILogger<PluginPagesRegistration> logger)
    {
        _logger = logger;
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

            if (Plugin.Instance?.Configuration.ShowInJellyfinMenu ?? true)
            {
                OptionalPlugins.InvokeWithJson(api, "RegisterPage", new
                {
                    Id = PageId,
                    Url = "/Doomsday/embed",
                    DisplayText = "Doomsday",
                    Icon = "route",
                });
                Registered = true;
                _logger.LogInformation("Added Doomsday to the Jellyfin menu via Plugin Pages");
            }
            else
            {
                api.GetMethod("RemovePage")?.Invoke(null, [PageId]);
                Registered = false;
            }
        }
#pragma warning disable CA1031 // An optional integration must never break server startup.
        catch (Exception ex)
#pragma warning restore CA1031
        {
            _logger.LogWarning(ex, "Couldn't register with Plugin Pages; Doomsday is still available at /Doomsday/");
        }
    }
}
