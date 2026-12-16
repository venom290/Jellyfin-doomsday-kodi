using System.Text.Json;
using System.Text.Json.Serialization;

namespace Jellyfin.Plugin.Doomsday;

/// <summary>Writes and reads an enum as its camelCase name ("inProgress", "tv").</summary>
/// <remarks>
/// Stands in for JsonStringEnumMemberName, which .NET 8 (Jellyfin 10.10) doesn't have. Jellyfin's API
/// serializer brings its own enum converter, which wins over one named on the type, so API models also
/// name this one on each enum property.
/// </remarks>
/// <typeparam name="TEnum">The enum type.</typeparam>
public sealed class CamelCaseEnumConverter<TEnum> : JsonStringEnumConverter<TEnum>
    where TEnum : struct, Enum
{
    /// <summary>Initializes a new instance of the <see cref="CamelCaseEnumConverter{TEnum}"/> class.</summary>
    public CamelCaseEnumConverter()
        : base(JsonNamingPolicy.CamelCase)
    {
    }
}
