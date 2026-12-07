using System.Text.RegularExpressions;

namespace Jellyfin.Plugin.Doomsday.Paths;

/// <summary>A character debut with where to get the portrait.</summary>
/// <param name="Name">The name fans know, e.g. "Iron Man".</param>
/// <param name="Actor">Who plays them.</param>
/// <param name="PersonId">The actor's person item when the library has their photo; otherwise the
/// client uses /Doomsday/api/art/person/{ActorSlug}.</param>
/// <param name="ActorSlug">URL-safe actor key for the artwork endpoint.</param>
public sealed record CharacterState(string Name, string Actor, Guid? PersonId, string ActorSlug)
{
    /// <summary>Gets a curated TMDB image (served by /Doomsday/api/art/tmdb/{Image}) that replaces the
    /// actor's headshot, e.g. Doctor Doom in his mask.</summary>
    public string? Image { get; init; }
}

/// <summary>Helpers for actor keys.</summary>
public static partial class Actors
{
    /// <summary>"Zoe Saldaña" becomes "zoe-saldana"; stable and URL-safe.</summary>
    /// <param name="actor">Actor name.</param>
    /// <returns>Slug.</returns>
    public static string Slug(string actor)
    {
        ArgumentNullException.ThrowIfNull(actor);
        var plain = new string(actor.Normalize(System.Text.NormalizationForm.FormD)
            .Where(c => System.Globalization.CharUnicodeInfo.GetUnicodeCategory(c) != System.Globalization.UnicodeCategory.NonSpacingMark)
            .ToArray());
        return NonAlnum().Replace(plain.ToLowerInvariant(), "-").Trim('-');
    }

    [GeneratedRegex("[^a-z0-9]+")]
    private static partial Regex NonAlnum();
}
