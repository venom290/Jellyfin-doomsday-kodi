namespace Jellyfin.Plugin.Doomsday.Api;

/// <summary>The signed-in user.</summary>
/// <param name="UserId">Jellyfin user id.</param>
/// <param name="Name">Jellyfin username.</param>
/// <param name="CanManageCollections">Whether they may create and edit collections.</param>
public sealed record MeResponse(Guid UserId, string Name, bool CanManageCollections)
{
    /// <summary>Gets a value indicating whether missing titles can be requested through Seerr.</summary>
    public bool CanRequest { get; init; }
}
