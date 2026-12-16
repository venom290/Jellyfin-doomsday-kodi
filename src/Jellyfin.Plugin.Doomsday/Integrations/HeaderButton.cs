using Jellyfin.Plugin.Doomsday.Packs;
using Jellyfin.Plugin.Doomsday.Paths;
using Microsoft.Extensions.Hosting;
using Microsoft.Extensions.Logging;

namespace Jellyfin.Plugin.Doomsday.Integrations;

/// <summary>
/// Puts a "Doomsday" button (with the mask mark) in the Jellyfin web app's header, using the
/// optional File Transformation plugin (github.com/IAmParadox27/jellyfin-plugin-file-transformation)
/// to add one script tag to index.html. The script is served by /Doomsday/header.js.
/// </summary>
public sealed class HeaderButtonRegistration : IHostedService
{
    /// <summary>Our transformation's id; stable so re-registering replaces it.</summary>
    internal static readonly Guid TransformationId = new("c5b0e2f4-7d1a-4f39-9a8e-d00d5da7f00d");

    private readonly ILogger<HeaderButtonRegistration> _logger;

    public HeaderButtonRegistration(ILogger<HeaderButtonRegistration> logger)
    {
        _logger = logger;
    }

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
            var api = OptionalPlugins.FindType("Jellyfin.Plugin.FileTransformation", "Jellyfin.Plugin.FileTransformation.PluginInterface");
            if (api is null)
            {
                _logger.LogInformation("File Transformation isn't installed; no Doomsday button in the Jellyfin header");
                return;
            }

            // Always loaded: besides the buttons, it sends Plugin Pages links to /Doomsday/ when the
            // browser's cached web app doesn't have Plugin Pages' page yet. Without either it does nothing.
            OptionalPlugins.InvokeWithJson(api, "RegisterTransformation", new
            {
                id = TransformationId,
                // The exact name, not a regex: File Transformation runs only the first matching
                // pipeline, so we must join the one Plugin Pages and others use for index.html.
                fileNamePattern = "index.html",
                callbackAssembly = typeof(HeaderInjection).Assembly.FullName,
                callbackClass = typeof(HeaderInjection).FullName,
                callbackMethod = nameof(HeaderInjection.Transform),
            });
            _logger.LogInformation("Added Doomsday's header script via File Transformation");
        }
#pragma warning disable CA1031 // An optional integration must never break server startup.
        catch (Exception ex)
#pragma warning restore CA1031
        {
            _logger.LogWarning(ex, "Couldn't register with File Transformation; Doomsday is still available at /Doomsday/");
        }
    }
}

/// <summary>The buttons header.js draws: the main Doomsday button and any per-franchise ones.</summary>
public static class HeaderButtons
{
    /// <summary>Lists the buttons to draw, main button first.</summary>
    /// <param name="packs">Installed packs.</param>
    /// <returns>Buttons, as header.js expects them.</returns>
    public static IReadOnlyList<HeaderButton> For(PackRegistry packs)
    {
        ArgumentNullException.ThrowIfNull(packs);
        var config = Plugin.Instance?.Configuration;
        var buttons = new List<HeaderButton>();
        if (config?.ShowInJellyfinHeader ?? true)
        {
            buttons.Add(new HeaderButton(null, "Doomsday", "#5ce39a", "mask"));
        }

        foreach (var pack in packs.All)
        {
            if ((config?.HeaderPacks.Contains(pack.Id, StringComparer.OrdinalIgnoreCase) ?? false) && PathStateService.IsVisible(pack.Id))
            {
                var theme = pack.Theme ?? PackTheme.Default;
                buttons.Add(new HeaderButton(pack.Id, pack.ShortName ?? pack.Name, theme.Accent, theme.Emblem));
            }
        }

        return buttons;
    }
}

/// <summary>One header button.</summary>
/// <param name="Pack">Pack id it opens, or null for the main button (opens your franchises).</param>
/// <param name="Label">Text on the button.</param>
/// <param name="Accent">Colour, "#rrggbb".</param>
/// <param name="Emblem">Emblem file name.</param>
public sealed record HeaderButton(string? Pack, string Label, string Accent, string Emblem);

/// <summary>The File Transformation callback: adds our script to the web app's index.html.</summary>
public static class HeaderInjection
{
    private const string ScriptPath = "../Doomsday/header.js";

    /// <summary>
    /// Gets the script tag. Its URL carries a version that changes with the plugin and its button
    /// settings, so browsers fetch the new script even where a CDN (e.g. Cloudflare's Browser Cache
    /// TTL) overrides our no-cache header and tells them to keep the old one for hours.
    /// </summary>
    internal static string ScriptTag => $"<script src=\"{ScriptPath}?v={Version()}\" defer></script>";

    private static string Version()
    {
        var config = Plugin.Instance?.Configuration;
        var state = string.Join(
            '|',
            typeof(HeaderInjection).Assembly.GetName().Version?.ToString() ?? "0",
            PluginPagesRegistration.Registered,
            config?.ShowInJellyfinHeader,
            string.Join(',', config?.HeaderPacks ?? []),
            string.Join(',', config?.HiddenPacks ?? []));
        var hash = System.Security.Cryptography.SHA256.HashData(System.Text.Encoding.UTF8.GetBytes(state));
        return Convert.ToHexString(hash.AsSpan(0, 5)).ToLowerInvariant();
    }

    /// <summary>Returns index.html with the header script added (once). Anything else comes back unchanged:
    /// File Transformation treats the pattern as a regex too, so web app chunks such as
    /// session-login-index-html.*.chunk.js also reach this callback.</summary>
    /// <param name="payload">The file as File Transformation passes it.</param>
    /// <returns>The transformed file.</returns>
    public static string Transform(IndexHtml payload)
    {
        ArgumentNullException.ThrowIfNull(payload);
        var html = payload.Contents ?? string.Empty;
        if (html.Contains(ScriptPath, StringComparison.Ordinal))
        {
            return html;
        }

        var end = html.LastIndexOf("</body>", StringComparison.OrdinalIgnoreCase);
        return end < 0 ? html : html.Insert(end, ScriptTag);
    }
}

/// <summary>File Transformation's callback payload: { "contents": "..." }.</summary>
public sealed class IndexHtml
{
    /// <summary>Gets or sets the file's current contents.</summary>
    public string? Contents { get; set; }
}
