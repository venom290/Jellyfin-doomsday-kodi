using System.Text.RegularExpressions;

namespace Jellyfin.Plugin.Doomsday.Packs;

/// <summary>TMDB image file names as packs reference them, e.g. "YFQKidKvY63lgYI2GQNGC3QTvz.jpg".</summary>
public static partial class TmdbImageFile
{
    /// <summary>Whether this is a bare TMDB image file name (no path, no host).</summary>
    /// <param name="file">Candidate file name.</param>
    /// <returns>True if valid.</returns>
    public static bool IsValid(string file) => FilePattern().IsMatch(file);

    [GeneratedRegex(@"^[A-Za-z0-9]{10,64}\.(jpg|png)$")]
    private static partial Regex FilePattern();
}
