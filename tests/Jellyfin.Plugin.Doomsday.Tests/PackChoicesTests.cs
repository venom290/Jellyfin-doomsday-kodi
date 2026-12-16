using Jellyfin.Plugin.Doomsday.Paths;
using Microsoft.Extensions.Logging.Abstractions;

namespace Jellyfin.Plugin.Doomsday.Tests;

public sealed class PackChoicesTests : IDisposable
{
    private readonly string _dir = Path.Combine(Path.GetTempPath(), "doomsday-choices-" + Guid.NewGuid().ToString("N"));

    private string File => Path.Combine(_dir, "franchises.json");

    [Fact]
    public void UnknownUserHasNoChoice() =>
        Assert.Null(new PackChoices(NullLogger<PackChoices>.Instance, File).Get(Guid.NewGuid()));

    [Fact]
    public void ChoicesSurviveARestart()
    {
        var user = Guid.NewGuid();
        new PackChoices(NullLogger<PackChoices>.Instance, File).Set(user, ["mcu", "starwars", "mcu"]);

        var reloaded = new PackChoices(NullLogger<PackChoices>.Instance, File);
        Assert.Equal(["mcu", "starwars"], reloaded.Get(user));
    }

    [Fact]
    public void ACorruptFileMeansNobodyHasChosen()
    {
        Directory.CreateDirectory(_dir);
        System.IO.File.WriteAllText(File, "{not json");
        Assert.Null(new PackChoices(NullLogger<PackChoices>.Instance, File).Get(Guid.NewGuid()));
    }

    public void Dispose()
    {
        if (Directory.Exists(_dir))
        {
            Directory.Delete(_dir, recursive: true);
        }
    }
}
