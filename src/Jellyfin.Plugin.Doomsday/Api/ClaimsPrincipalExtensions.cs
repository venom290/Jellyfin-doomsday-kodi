using System.Security.Claims;

namespace Jellyfin.Plugin.Doomsday.Api;

/// <summary>
/// Reads Jellyfin's auth claims. Jellyfin.Api (which has its own helper) is not on NuGet,
/// so the claim name is mirrored here from Jellyfin.Api/Constants/InternalClaimTypes.cs.
/// </summary>
internal static class ClaimsPrincipalExtensions
{
    internal const string UserIdClaim = "Jellyfin-UserId";

    /// <summary>Gets the authenticated user's id, or null for API-key or anonymous requests.</summary>
    internal static Guid? GetJellyfinUserId(this ClaimsPrincipal principal)
    {
        var value = principal.FindFirst(UserIdClaim)?.Value;
        return Guid.TryParse(value, out var id) && id != Guid.Empty ? id : null;
    }
}
