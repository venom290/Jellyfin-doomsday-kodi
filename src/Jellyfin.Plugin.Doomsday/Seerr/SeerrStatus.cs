using System.Text.Json.Serialization;

namespace Jellyfin.Plugin.Doomsday.Seerr;

/// <summary>Where a missing title stands in Seerr for the person asking.</summary>
[JsonConverter(typeof(JsonStringEnumConverter<SeerrState>))]
public enum SeerrState
{
    /// <summary>Seerr isn't set up, or requests are turned off.</summary>
    Off,

    /// <summary>The person isn't a Seerr user yet (their admin has to import them).</summary>
    NoAccount,

    /// <summary>Seerr doesn't know the title.</summary>
    Unknown,

    /// <summary>Nobody has asked for it.</summary>
    None,

    /// <summary>Asked for, waiting on approval.</summary>
    Pending,

    /// <summary>Approved and on its way.</summary>
    Processing,

    /// <summary>Some of it is available.</summary>
    Partial,

    /// <summary>Available; Jellyfin hasn't picked it up yet.</summary>
    Available,

    /// <summary>On Seerr's blocklist.</summary>
    Blocked,

    /// <summary>Seerr said no (quota, permissions); see the message.</summary>
    Refused,

    /// <summary>Seerr couldn't be reached or is misconfigured; see the message.</summary>
    Error,
}

/// <summary>A title's Seerr state, with a message to show when there is one.</summary>
/// <param name="State">The state.</param>
/// <param name="Message">What to tell the person, if anything.</param>
public sealed record SeerrStatus(SeerrState State, string? Message = null);

/// <summary>A Seerr problem worth showing to the person, such as Seerr being down.</summary>
public sealed class SeerrException : Exception
{
    public SeerrException()
    {
    }

    public SeerrException(string message)
        : base(message)
    {
    }

    public SeerrException(string message, Exception inner)
        : base(message, inner)
    {
    }
}
