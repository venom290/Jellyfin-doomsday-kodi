using MediaBrowser.Model.Plugins;

namespace Jellyfin.Plugin.Doomsday.Configuration;

/// <summary>
/// Admin settings, stored by Jellyfin as XML in the plugin config folder.
/// </summary>
public class PluginConfiguration : BasePluginConfiguration
{
    /// <summary>Gets or sets the Seerr base URL, e.g. http://seerr:5055. Empty disables requests.</summary>
    public string SeerrUrl { get; set; } = string.Empty;

    /// <summary>Gets or sets the Seerr admin API key. Never sent to browsers.</summary>
    public string SeerrApiKey { get; set; } = string.Empty;

    /// <summary>Gets or sets a value indicating whether to add a Doomsday link to Jellyfin's menu (needs the Plugin Pages plugin).</summary>
    public bool ShowInJellyfinMenu { get; set; } = true;

    /// <summary>Gets or sets a value indicating whether to add a Doomsday button to Jellyfin's header (needs the File Transformation plugin).</summary>
    public bool ShowInJellyfinHeader { get; set; } = true;

    /// <summary>Gets or sets a value indicating whether users can request missing titles.</summary>
    public bool EnableRequests { get; set; } = true;
}
