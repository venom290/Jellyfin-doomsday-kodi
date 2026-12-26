using System.Globalization;
using System.Text;
using Jellyfin.Plugin.Doomsday.Packs;
using MediaBrowser.Model.Entities;

namespace Jellyfin.Plugin.Doomsday.Paths;

/// <summary>
/// Decides which pack title a library item is. Ids win: TMDB, then IMDb, then TVDB, so a library
/// identified with any of the three providers works. An item with none of those ids (unidentified,
/// or from a provider we don't know) falls back to its title and year, which also covers a
/// localized library whose original title is the English one.
/// </summary>
public sealed class LibraryMatcher
{
    private static readonly string TmdbKey = MetadataProvider.Tmdb.ToString();
    private static readonly string ImdbKey = MetadataProvider.Imdb.ToString();
    private static readonly string TvdbKey = MetadataProvider.Tvdb.ToString();

    private readonly Dictionary<(NodeType, string Provider, string Id), int> _byId = [];
    private readonly Dictionary<(NodeType, string Title), List<(int Year, int Tmdb)>> _byTitle = [];

    /// <summary>Initializes a new instance of the <see cref="LibraryMatcher"/> class.</summary>
    /// <param name="nodes">The titles to match against.</param>
    public LibraryMatcher(IEnumerable<PathNode> nodes)
    {
        ArgumentNullException.ThrowIfNull(nodes);

        // Seasons of one show share a TMDB id; a series is as old as its first season.
        foreach (var show in nodes.GroupBy(n => (n.Type, n.Tmdb)))
        {
            var (type, tmdb) = show.Key;
            var first = show.MinBy(n => n.Year)!;
            _byId.TryAdd((type, TmdbKey, tmdb.ToString(CultureInfo.InvariantCulture)), tmdb);
            if (first.Imdb is { } imdb)
            {
                _byId.TryAdd((type, ImdbKey, imdb), tmdb);
            }

            if (first.Tvdb is { } tvdb)
            {
                _byId.TryAdd((type, TvdbKey, tvdb.ToString(CultureInfo.InvariantCulture)), tmdb);
            }

            var title = Normalize(first.Title);
            if (title.Length > 0)
            {
                if (!_byTitle.TryGetValue((type, title), out var list))
                {
                    _byTitle[(type, title)] = list = [];
                }

                list.Add((first.Year, tmdb));
            }
        }
    }

    /// <summary>Gets the provider-id filter that finds every candidate item in one query.</summary>
    public Dictionary<string, string[]> ProviderIdFilter => _byId.Keys
        .GroupBy(k => k.Provider)
        .ToDictionary(g => g.Key, g => g.Select(k => k.Id).Distinct().ToArray());

    /// <summary>Gets the release years worth searching when falling back to titles (a year either side).</summary>
    public int[] TitleYears => _byTitle.Values
        .SelectMany(l => l)
        .SelectMany(t => new[] { t.Year - 1, t.Year, t.Year + 1 })
        .Distinct()
        .Order()
        .ToArray();

    /// <summary>Returns the TMDB id of the pack title an item is, or null if it isn't one.</summary>
    /// <param name="type">Movie or series.</param>
    /// <param name="providerIds">The item's provider ids.</param>
    /// <param name="name">The item's (possibly localized) name.</param>
    /// <param name="originalTitle">The item's original title, if known.</param>
    /// <param name="year">The item's production year.</param>
    /// <returns>The matched title's TMDB id.</returns>
    public int? Match(NodeType type, IReadOnlyDictionary<string, string>? providerIds, string? name, string? originalTitle, int? year)
    {
        var hasKnownId = false;
        foreach (var provider in new[] { TmdbKey, ImdbKey, TvdbKey })
        {
            var id = Get(providerIds, provider);
            if (string.IsNullOrWhiteSpace(id))
            {
                continue;
            }

            hasKnownId = true;
            if (_byId.TryGetValue((type, provider, id.Trim()), out var tmdb))
            {
                return tmdb;
            }
        }

        // An identified item that matched no id is some other title, whatever it's called.
        if (hasKnownId || year is null)
        {
            return null;
        }

        foreach (var candidate in new[] { originalTitle, name })
        {
            if (candidate is not null
                && _byTitle.TryGetValue((type, Normalize(candidate)), out var titles)
                && titles.Where(t => Math.Abs(t.Year - year.Value) <= 1).ToList() is [var only])
            {
                return only.Tmdb;
            }
        }

        return null;
    }

    /// <summary>Folds a title for comparison: case, accents, punctuation and a leading "the" don't count.</summary>
    /// <param name="title">Title.</param>
    /// <returns>The folded title.</returns>
    public static string Normalize(string title)
    {
        ArgumentNullException.ThrowIfNull(title);
        var sb = new StringBuilder(title.Length);
        foreach (var c in title.Normalize(NormalizationForm.FormD))
        {
            if (char.IsLetterOrDigit(c))
            {
                sb.Append(char.ToLowerInvariant(c));
            }
            else if (CharUnicodeInfo.GetUnicodeCategory(c) != UnicodeCategory.NonSpacingMark && sb.Length > 0 && sb[^1] != ' ')
            {
                sb.Append(' ');
            }
        }

        var folded = sb.ToString().Trim();
        if (folded.StartsWith("the ", StringComparison.Ordinal))
        {
            folded = folded[4..];
        }

        return folded.Replace(" ", string.Empty, StringComparison.Ordinal);
    }

    private static string? Get(IReadOnlyDictionary<string, string>? ids, string key)
    {
        if (ids is null)
        {
            return null;
        }

        if (ids.TryGetValue(key, out var value))
        {
            return value;
        }

        // Provider keys aren't guaranteed to be cased the same everywhere.
        return ids.FirstOrDefault(kv => string.Equals(kv.Key, key, StringComparison.OrdinalIgnoreCase)).Value;
    }
}
