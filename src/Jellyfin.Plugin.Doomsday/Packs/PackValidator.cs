namespace Jellyfin.Plugin.Doomsday.Packs;

/// <summary>Checks the rules JSON Schema can't express: unique keys and routes that only use known keys.</summary>
public static class PackValidator
{
    /// <summary>Returns every problem found; empty means the pack is valid.</summary>
    /// <param name="pack">The pack to check.</param>
    /// <returns>Human-readable errors.</returns>
    public static IReadOnlyList<string> Validate(PathPack pack)
    {
        ArgumentNullException.ThrowIfNull(pack);
        var errors = new List<string>();
        var keys = new HashSet<string>(StringComparer.Ordinal);

        foreach (var node in pack.Nodes)
        {
            if (!keys.Add(node.Key))
            {
                errors.Add($"duplicate node key '{node.Key}'");
            }

            if (node.Tmdb <= 0)
            {
                errors.Add($"node '{node.Key}' has no TMDB id");
            }

            if (node.Seasons is not null && node.Type != NodeType.Tv)
            {
                errors.Add($"node '{node.Key}' lists seasons but is not tv");
            }
        }

        // The same TMDB title may appear twice only as different seasons of a show.
        foreach (var dup in pack.Nodes.GroupBy(n => (n.Type, n.Tmdb)).Where(g => g.Count() > 1))
        {
            var seasons = dup.SelectMany(n => n.Seasons ?? []).ToList();
            if (dup.Key.Type != NodeType.Tv || dup.Any(n => n.Seasons is null) || seasons.Count != seasons.Distinct().Count())
            {
                errors.Add($"TMDB {dup.Key.Type} {dup.Key.Tmdb} appears more than once without distinct seasons");
            }
        }

        // A character debuts once; listing them twice means one entry is wrong.
        var debuts = pack.Nodes.SelectMany(n => (n.Introduces ?? []).Select(c => (c, where: n.Key)))
            .Concat((pack.Finale?.Introduces ?? []).Select(c => (c, where: "finale")));
        foreach (var dup in debuts.GroupBy(d => d.c.Name.Trim(), StringComparer.OrdinalIgnoreCase).Where(g => g.Count() > 1))
        {
            errors.Add($"character '{dup.Key}' is introduced more than once ({string.Join(", ", dup.Select(d => d.where))})");
        }

        foreach (var (c, where) in debuts)
        {
            if (string.IsNullOrWhiteSpace(c.Name) || string.IsNullOrWhiteSpace(c.Actor))
            {
                errors.Add($"node '{where}' has a character without a name or actor");
            }
        }

        // Curated artwork is a bare TMDB file name; anything else would make the art endpoint a proxy.
        var images = debuts.Select(d => (file: d.c.Image, d.where)).Append((file: pack.Finale?.Backdrop, where: "finale"));
        foreach (var (file, where) in images)
        {
            if (file is not null && !TmdbImageFile.IsValid(file))
            {
                errors.Add($"node '{where}' has an invalid TMDB image '{file}' (expected a file name like abc123.jpg)");
            }
        }

        if (pack.Routes.Count == 0)
        {
            errors.Add("pack has no routes");
        }

        foreach (var (routeId, route) in pack.Routes)
        {
            var seen = new HashSet<string>(StringComparer.Ordinal);
            foreach (var key in route.Keys)
            {
                if (!keys.Contains(key))
                {
                    errors.Add($"route '{routeId}' uses unknown key '{key}'");
                }

                if (!seen.Add(key))
                {
                    errors.Add($"route '{routeId}' lists '{key}' twice");
                }
            }
        }

        return errors;
    }
}
