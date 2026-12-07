namespace Jellyfin.Plugin.Doomsday.Api;

/// <summary>The signed-in user.</summary>
/// <param name="UserId">Jellyfin user id.</param>
/// <param name="Name">Jellyfin username.</param>
public sealed record MeResponse(Guid UserId, string Name);
