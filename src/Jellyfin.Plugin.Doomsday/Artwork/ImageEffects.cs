using System.Runtime.CompilerServices;
using SkiaSharp;

namespace Jellyfin.Plugin.Doomsday.Artwork;

/// <summary>
/// Re-encodes artwork with SkiaSharp, the imaging library the Jellyfin server ships for its own
/// image encoder. Nothing else in the plugin touches SkiaSharp types, so a server without a usable
/// SkiaSharp only fails these calls (callers catch that and serve the original image).
/// </summary>
internal static class ImageEffects
{
    /// <summary>JPEG quality for re-encoded images, as Jellyfin's own image endpoints use.</summary>
    public const int Quality = 85;

    // Rec. 709 luma, as CSS grayscale(1) uses: every colour channel becomes the same weighted sum of
    // R, G and B, and alpha is kept.
    private static readonly float[] Luma =
    [
        0.2126f, 0.7152f, 0.0722f, 0, 0,
        0.2126f, 0.7152f, 0.0722f, 0, 0,
        0.2126f, 0.7152f, 0.0722f, 0, 0,
        0, 0, 0, 1, 0,
    ];

    /// <summary>
    /// Decodes an image, scales it down to a width if it's wider, optionally makes it greyscale,
    /// and encodes it as a JPEG. Transparent areas become black.
    /// </summary>
    /// <param name="image">Encoded image (JPEG, PNG, WebP, ...).</param>
    /// <param name="maxWidth">Scale down to this width; null keeps the size.</param>
    /// <param name="gray">Whether to make it greyscale.</param>
    /// <returns>JPEG bytes.</returns>
    /// <exception cref="InvalidDataException">The bytes aren't an image SkiaSharp can decode.</exception>
    [MethodImpl(MethodImplOptions.NoInlining)] // Keeps SkiaSharp loading failures inside the caller's try.
    public static byte[] ToJpeg(byte[] image, int? maxWidth, bool gray)
    {
        using var source = SKImage.FromEncodedData(image) ?? throw new InvalidDataException("Not an image SkiaSharp can decode.");
        var scale = maxWidth is int w && w > 0 && w < source.Width ? (double)w / source.Width : 1d;
        var info = new SKImageInfo(
            Math.Max(1, (int)Math.Round(source.Width * scale)),
            Math.Max(1, (int)Math.Round(source.Height * scale)),
            SKColorType.Rgba8888,
            SKAlphaType.Premul);

        using var surface = SKSurface.Create(info) ?? throw new InvalidOperationException("SkiaSharp couldn't create a surface.");
        var canvas = surface.Canvas;
        canvas.Clear(SKColors.Black);
        using var filter = gray ? SKColorFilter.CreateColorMatrix(Luma) : null;
        using var paint = new SKPaint { ColorFilter = filter };
        canvas.DrawImage(source, new SKRect(0, 0, info.Width, info.Height), new SKSamplingOptions(SKCubicResampler.Mitchell), paint);
        canvas.Flush();

        using var result = surface.Snapshot();
        using var data = result.Encode(SKEncodedImageFormat.Jpeg, Quality) ?? throw new InvalidOperationException("SkiaSharp couldn't encode a JPEG.");
        return data.ToArray();
    }

    /// <summary>Round-trips a tiny image, to find out whether SkiaSharp (and its native library) works here.</summary>
    /// <exception cref="Exception">Whatever SkiaSharp throws when it can't load or run.</exception>
    [MethodImpl(MethodImplOptions.NoInlining)]
    public static void SelfTest()
    {
        using var bitmap = new SKBitmap(2, 2);
        bitmap.Erase(SKColors.Red);
        using var png = bitmap.Encode(SKEncodedImageFormat.Png, 100) ?? throw new InvalidOperationException("SkiaSharp couldn't encode a PNG.");
        ToJpeg(png.ToArray(), 1, true);
    }
}
