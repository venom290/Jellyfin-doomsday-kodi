using System.Text.RegularExpressions;

namespace Jellyfin.Plugin.Doomsday.Artwork;

/// <summary>Sizes we download, small enough for tiles and portraits.</summary>
public enum TmdbImageSize
{
    /// <summary>Poster, 342px wide.</summary>
    Poster,

    /// <summary>Headshot, 185px wide.</summary>
    Profile,

    /// <summary>Background, 1280px wide.</summary>
    Backdrop,
}

/// <summary>Helpers for TMDB image URLs.</summary>
public static partial class TmdbImages
{
    /// <summary>
    /// TMDB providers return "original" size URLs (often 2000px+). Swap in a small size so the
    /// cache stays light: https://image.tmdb.org/t/p/original/x.jpg becomes /t/p/w342/x.jpg.
    /// Non-TMDB URLs are returned unchanged.
    /// </summary>
    /// <param name="url">Image URL.</param>
    /// <param name="size">Target size.</param>
    /// <returns>Resized URL.</returns>
    public static string Resize(string url, TmdbImageSize size)
    {
        ArgumentNullException.ThrowIfNull(url);
        return SizeSegment().Replace(url, $"image.tmdb.org/t/p/{Width(size)}/", 1);
    }

    /// <summary>The URL of a TMDB image file at a given size.</summary>
    /// <param name="file">Bare file name, e.g. "abc.jpg".</param>
    /// <param name="size">Target size.</param>
    /// <returns>Image URL.</returns>
    public static string FileUrl(string file, TmdbImageSize size) => $"https://image.tmdb.org/t/p/{Width(size)}/{file}";

    private static string Width(TmdbImageSize size) => size switch
    {
        TmdbImageSize.Poster => "w342",
        TmdbImageSize.Profile => "w185",
        _ => "w1280",
    };

    [GeneratedRegex(@"image\.tmdb\.org/t/p/[^/]+/")]
    private static partial Regex SizeSegment();
}
