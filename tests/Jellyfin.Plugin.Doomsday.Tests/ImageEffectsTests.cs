using Jellyfin.Plugin.Doomsday.Artwork;
using SkiaSharp;

namespace Jellyfin.Plugin.Doomsday.Tests;

public class ImageEffectsTests
{
    [Fact]
    public void GrayUsesLuminance()
    {
        using var result = Decode(ImageEffects.ToJpeg(TwoColours(64, 32, SKColors.Red, SKColors.Blue), null, gray: true));
        var red = result.GetPixel(8, 16);
        var blue = result.GetPixel(56, 16);
        AssertGray(red, 54); // 0.2126 * 255
        AssertGray(blue, 18); // 0.0722 * 255
    }

    [Fact]
    public void KeepsColourWithoutGray()
    {
        using var result = Decode(ImageEffects.ToJpeg(TwoColours(64, 32, SKColors.Red, SKColors.Blue), null, gray: false));
        var red = result.GetPixel(8, 16);
        Assert.True(red.Red > 200 && red.Green < 50 && red.Blue < 50, red.ToString());
    }

    [Theory]
    [InlineData(400, 600, 100, 100, 150)]
    [InlineData(400, 600, null, 400, 600)]
    [InlineData(50, 80, 240, 50, 80)] // never scaled up
    public void ScalesDownToWidth(int width, int height, int? maxWidth, int expectedWidth, int expectedHeight)
    {
        using var result = Decode(ImageEffects.ToJpeg(TwoColours(width, height, SKColors.Green, SKColors.Yellow), maxWidth, gray: true));
        Assert.Equal(expectedWidth, result.Width);
        Assert.Equal(expectedHeight, result.Height);
    }

    [Fact]
    public void RejectsWhatIsNotAnImage() =>
        Assert.Throws<InvalidDataException>(() => ImageEffects.ToJpeg("<html>not found</html>"u8.ToArray(), null, gray: true));

    [Fact]
    public void SelfTestPassesWhereSkiaSharpWorks() => ImageEffects.SelfTest();

    /// <summary>A PNG, left half one colour and right half another.</summary>
    internal static byte[] TwoColours(int width, int height, SKColor left, SKColor right)
    {
        using var bitmap = new SKBitmap(width, height);
        using (var canvas = new SKCanvas(bitmap))
        {
            using var paint = new SKPaint { Color = left };
            canvas.DrawRect(0, 0, width / 2f, height, paint);
            paint.Color = right;
            canvas.DrawRect(width / 2f, 0, width / 2f, height, paint);
        }

        using var data = bitmap.Encode(SKEncodedImageFormat.Png, 100);
        return data.ToArray();
    }

    internal static SKBitmap Decode(byte[] image) => SKBitmap.Decode(image) ?? throw new InvalidDataException("not an image");

    internal static void AssertGray(SKColor pixel, int expected, int tolerance = 6)
    {
        Assert.InRange(Math.Abs(pixel.Red - pixel.Green), 0, 2);
        Assert.InRange(Math.Abs(pixel.Green - pixel.Blue), 0, 2);
        Assert.InRange((int)pixel.Red, expected - tolerance, expected + tolerance);
    }
}
