using System.Runtime.Loader;
using System.Text.Json;

namespace Jellyfin.Plugin.Doomsday.Integrations;

/// <summary>
/// Calls into optional community plugins (Plugin Pages, File Transformation). They have no NuGet
/// packages and live in their own load contexts, so they're found and invoked by reflection, the
/// way their own docs describe.
/// </summary>
internal static class OptionalPlugins
{
    /// <summary>Finds a type in a loaded plugin assembly.</summary>
    /// <param name="assemblyName">Assembly simple name, e.g. "Jellyfin.Plugin.PluginPages".</param>
    /// <param name="typeName">Full type name.</param>
    /// <returns>The type, or null if that plugin isn't installed.</returns>
    internal static Type? FindType(string assemblyName, string typeName) =>
        AssemblyLoadContext.All
            .SelectMany(c => c.Assemblies)
            .FirstOrDefault(a => a.GetName().Name == assemblyName)
            ?.GetType(typeName);

    /// <summary>
    /// Invokes a static method whose single parameter is a Newtonsoft JObject, building it with the
    /// parameter type's own Parse so this plugin doesn't depend on Newtonsoft.
    /// </summary>
    /// <param name="api">The plugin's interface type.</param>
    /// <param name="method">Method name.</param>
    /// <param name="payload">Object serialized as the JSON payload.</param>
    internal static void InvokeWithJson(Type api, string method, object payload)
    {
        var target = api.GetMethod(method) ?? throw new MissingMethodException(api.FullName, method);
        var parse = target.GetParameters()[0].ParameterType.GetMethod("Parse", [typeof(string)])
            ?? throw new MissingMethodException("JObject", "Parse");
        target.Invoke(null, [parse.Invoke(null, [JsonSerializer.Serialize(payload)])]);
    }
}
