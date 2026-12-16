namespace Jellyfin.Plugin.Doomsday.Packs;

/// <summary>
/// The shelves franchises are grouped on in the picker and the admin page, in the order they're
/// shown. A pack without a category goes on the last one.
/// </summary>
public static class PackCategories
{
    /// <summary>The shelf for packs that don't pick one.</summary>
    public const string Other = "other";

    private static readonly (string Id, string Label)[] Shelves =
    [
        ("superheroes", "Superheroes"),
        ("sci-fi", "Sci-fi & space"),
        ("fantasy", "Fantasy & adventure"),
        ("horror", "Horror"),
        (Other, "More franchises"),
    ];

    /// <summary>Gets every category id, in shelf order.</summary>
    public static IReadOnlyList<string> Ids { get; } = Shelves.Select(s => s.Id).ToArray();

    /// <summary>Whether a category id is known.</summary>
    /// <param name="id">Category id.</param>
    /// <returns>True if it's one of <see cref="Ids"/>.</returns>
    public static bool IsKnown(string id) => Array.FindIndex(Shelves, s => s.Id == id) >= 0;

    /// <summary>Where a pack's shelf sits; unknown or missing goes last.</summary>
    /// <param name="id">Category id, or null.</param>
    /// <returns>The shelf's position.</returns>
    public static int Rank(string? id)
    {
        var i = Array.FindIndex(Shelves, s => s.Id == (id ?? Other));
        return i < 0 ? Shelves.Length : i;
    }

    /// <summary>The heading people see for a category.</summary>
    /// <param name="id">Category id, or null.</param>
    /// <returns>The label, e.g. "Superheroes".</returns>
    public static string Label(string? id) => Shelves[Math.Min(Rank(id), Shelves.Length - 1)].Label;
}
