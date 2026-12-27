using System;
using System.Runtime.InteropServices;
using System.Threading.Tasks;
using Microsoft.UI.Xaml;
using Windows.Foundation;

namespace Reference;

/// <summary>Where the caret of the focused text box stands, read from the screen: it is what changes there while nothing else happens.
/// A range of the text has two places where a line wraps or the direction turns, and only the screen tells which of them the caret has.</summary>
internal static class CaretPlace
{
    [DllImport("user32.dll")] private static extern IntPtr GetDC(IntPtr hwnd);
    [DllImport("user32.dll")] private static extern int ReleaseDC(IntPtr hwnd, IntPtr dc);
    [DllImport("user32.dll")] private static extern bool ClientToScreen(IntPtr hwnd, ref Place at);
    [DllImport("gdi32.dll")] private static extern bool BitBlt(IntPtr target, int x, int y, int width, int height, IntPtr source, int sx, int sy, uint mode);
    [DllImport("gdi32.dll")] private static extern IntPtr CreateCompatibleDC(IntPtr dc);
    [DllImport("gdi32.dll")] private static extern bool DeleteDC(IntPtr dc);
    [DllImport("gdi32.dll")] private static extern IntPtr CreateDIBSection(IntPtr dc, ref Header info, uint usage, out IntPtr bits, IntPtr section, uint offset);
    [DllImport("gdi32.dll")] private static extern IntPtr SelectObject(IntPtr dc, IntPtr obj);
    [DllImport("gdi32.dll")] private static extern bool DeleteObject(IntPtr obj);
    [DllImport("gdi32.dll")] private static extern bool GdiFlush();
    [StructLayout(LayoutKind.Sequential)] private struct Place { public int X, Y; }
    [StructLayout(LayoutKind.Sequential)] private struct Header { public uint size; public int width, height; public ushort planes, bits; public uint compression, image; public int xppm, yppm; public uint used, important; }

    private static int[] Shot(int x, int y, int width, int height)
    {
        var info = new Header { size = (uint)Marshal.SizeOf<Header>(), width = width, height = -height, planes = 1, bits = 32 };
        var dc = CreateCompatibleDC(IntPtr.Zero);
        var bitmap = CreateDIBSection(dc, ref info, 0, out var bits, IntPtr.Zero, 0);
        var old = SelectObject(dc, bitmap);
        var screen = GetDC(IntPtr.Zero);
        BitBlt(dc, 0, 0, width, height, screen, x, y, 0xCC0020);
        GdiFlush();
        ReleaseDC(IntPtr.Zero, screen);
        var pixels = new int[width * height];
        Marshal.Copy(bits, pixels, 0, pixels.Length);
        SelectObject(dc, old); DeleteObject(bitmap); DeleteDC(dc);
        return pixels;
    }

    /// <summary>The caret in the window, in pixels: its left, its top and its height.</summary>
    public static async Task<Rect> InAsync(IntPtr hwnd, FrameworkElement box)
    {
        double scale = box.XamlRoot.RasterizationScale;
        var at = box.TransformToVisual(null).TransformPoint(new Point(box.FlowDirection == FlowDirection.RightToLeft ? box.ActualWidth : 0, 0));
        var corner = new Place(); ClientToScreen(hwnd, ref corner);
        int left = (int)Math.Round(at.X * scale), top = (int)Math.Round(at.Y * scale);
        int width = (int)Math.Round(box.ActualWidth * scale), height = (int)Math.Round(box.ActualHeight * scale);
        for (int attempt = 0; attempt < 4; attempt++)
        {
            await Task.Delay(60);
            var first = Shot(corner.X + left, corner.Y + top, width, height);
            for (int wait = 0; wait < 60; wait++)
            {
                await Task.Delay(20);
                var now = Shot(corner.X + left, corner.Y + top, width, height);
                int x0 = width, x1 = -1, y0 = height, y1 = -1;
                for (int n = 0; n < now.Length; n++)
                {
                    if (now[n] == first[n]) continue;
                    x0 = Math.Min(x0, n % width); x1 = Math.Max(x1, n % width);
                    y0 = Math.Min(y0, n / width); y1 = Math.Max(y1, n / width);
                }
                if (x1 < 0) continue;
                if (x1 - x0 > 3) break;   // the box itself was still being drawn
                return new Rect(left + x0, top + y0, x1 - x0 + 1, y1 - y0 + 1);
            }
        }
        throw new InvalidOperationException("the caret was not seen to blink");
    }
}
