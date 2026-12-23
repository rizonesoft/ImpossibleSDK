using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Linq;
using System.Text.Json;
using System.Threading.Tasks;
using Microsoft.UI;
using Microsoft.UI.Xaml;
using Microsoft.UI.Xaml.Controls;
using Microsoft.UI.Xaml.Media;
using Windows.System;
using WinRT.Interop;

namespace Reference;

/// <summary>Where a ScrollView stands after each input, by the clock: the numbers that no source of WinUI holds, because
/// Windows itself moves the view (its InteractionTracker). ui/scroller.c is held to them.</summary>
public static class ScrollTrace
{
    private const double Width = 400, Height = 300, ContentWidth = 3000, ContentHeight = 6000;

    public static async Task RunAsync(Window window, Grid canvas, string folder)
    {
        var view = new ScrollView
        {
            Width = Width, Height = Height, HorizontalAlignment = HorizontalAlignment.Left, VerticalAlignment = VerticalAlignment.Top,
            Margin = new Thickness(40), ContentOrientation = ScrollingContentOrientation.None, ZoomMode = ScrollingZoomMode.Enabled,
            Content = new Border { Width = ContentWidth, Height = ContentHeight, Background = new SolidColorBrush(Colors.SteelBlue) },
        };
        canvas.Children.Add(view);
        await Task.Delay(800);
        var hwnd = WindowNative.GetWindowHandle(window);
        double scale = view.XamlRoot.RasterizationScale;
        var clock = Stopwatch.StartNew();
        var runs = new List<object>();
        List<double[]>? frames = null;
        void Look() => frames?.Add(new[] { clock.Elapsed.TotalMilliseconds, view.HorizontalOffset, view.VerticalOffset, view.ZoomFactor });
        view.ViewChanged += (_, _) => Look();
        CompositionTarget.Rendering += (_, _) => Look();

        async Task Rest(double x, double y)
        {
            view.ZoomTo(1, new System.Numerics.Vector2(0, 0), new ScrollingZoomOptions(ScrollingAnimationMode.Disabled));
            await Task.Delay(150);
            view.ScrollTo(x, y, new ScrollingScrollOptions(ScrollingAnimationMode.Disabled, ScrollingSnapPointsMode.Ignore));
            await Task.Delay(250);
        }
        async Task Measure(string name, double x, double y, Func<List<double>, Task> act, int milliseconds)
        {
            await Rest(x, y);
            var inputs = new List<double>();
            var seen = frames = new List<double[]>();
            Look();
            await act(inputs);
            await Task.Delay(milliseconds);
            Look();
            frames = null;
            double start = inputs.Count > 0 ? inputs[0] : seen[0][0];
            var moved = new List<double[]>();
            foreach (var one in seen)
            {
                var now = new[] { Math.Round(one[0] - start, 2), one[1], one[2], one[3] };
                if (moved.Count == 0 || moved[^1][1] != now[1] || moved[^1][2] != now[2] || moved[^1][3] != now[3]) moved.Add(now);
            }
            runs.Add(new { name, inputs = inputs.Select(at => Math.Round(at - start, 2)).ToArray(), frames = moved });
        }
        double At() => clock.Elapsed.TotalMilliseconds;
        Func<List<double>, Task> Wheel(int count, int delta, int apart, bool sideways = false, VirtualKey held = VirtualKey.None) => async inputs =>
        {
            for (int i = 0; i < count; i++)
            {
                inputs.Add(At());
                Script.SendWheel(window, view, delta, sideways, held);
                if (i + 1 < count) await Task.Delay(apart);
            }
        };
        await Measure("wheel_down", 500, 1000, Wheel(1, -120, 0), 1500);
        await Measure("wheel_up", 500, 1000, Wheel(1, 120, 0), 1500);
        await Measure("wheel_half", 500, 1000, Wheel(1, -60, 0), 1500);
        await Measure("wheel_small", 500, 1000, Wheel(1, -15, 0), 1500);
        await Measure("wheel_three", 500, 1000, Wheel(3, -120, 60), 1500);
        await Measure("wheel_eight", 500, 1000, Wheel(8, -120, 30), 2000);
        await Measure("wheel_turns", 500, 1000, async inputs => { await Wheel(1, -120, 0)(inputs); await Task.Delay(60); await Wheel(1, 120, 0)(inputs); }, 1500);
        await Measure("wheel_edge", 500, 20, Wheel(1, 120, 0), 1500);
        await Measure("wheel_sideways", 500, 1000, Wheel(1, 120, 0, true), 1500);
        await Measure("wheel_shift", 500, 1000, Wheel(1, -120, 0, false, VirtualKey.Shift), 1500);
        await Measure("wheel_zoom_in", 500, 1000, Wheel(1, 120, 0, false, VirtualKey.Control), 1500);
        await Measure("wheel_zoom_out", 500, 1000, Wheel(1, -120, 0, false, VirtualKey.Control), 1500);
        await Measure("wheel_zoom_three", 500, 1000, Wheel(3, 120, 60, false, VirtualKey.Control), 1500);

        foreach (var (name, key, times) in new[] { ("key_down", VirtualKey.Down, 1), ("key_down_three", VirtualKey.Down, 3), ("key_page", VirtualKey.PageDown, 1), ("key_right", VirtualKey.Right, 1), ("key_end", VirtualKey.End, 1) })
            await Measure(name, 500, 1000, async inputs =>
            {
                view.Focus(FocusState.Keyboard);
                await Task.Delay(100);
                for (int i = 0; i < times; i++)
                {
                    inputs.Add(At());
                    Script.SendKeyChord(hwnd, (ushort)key, false, name);
                    if (i + 1 < times) await Task.Delay(60);
                }
            }, 2000);

        foreach (var way in new[] { 60, 400, 1900 })
            await Measure($"scroll_{way}", 500, 1000, inputs =>
            {
                inputs.Add(At());
                view.ScrollTo(500, 1000 + way, new ScrollingScrollOptions(ScrollingAnimationMode.Enabled, ScrollingSnapPointsMode.Ignore));
                return Task.CompletedTask;
            }, 2000);
        await Measure("zoom_2", 500, 1000, inputs =>
        {
            inputs.Add(At());
            view.ZoomTo(2, new System.Numerics.Vector2(100, 50), new ScrollingZoomOptions(ScrollingAnimationMode.Enabled));
            return Task.CompletedTask;
        }, 2000);
        await Measure("velocity_1000", 500, 1000, inputs =>
        {
            inputs.Add(At());
            view.AddScrollVelocity(new System.Numerics.Vector2(0, 1000), null);
            return Task.CompletedTask;
        }, 3000);

        // A finger: so many steps of so many pixels, 10 ms apart. Then it goes up.
        foreach (var (name, dx, dy, steps) in new[] { ("touch_slow", 0, -2, 40), ("touch_fast", 0, -8, 20), ("touch_faster", 0, -14, 15), ("touch_rail_10", -1, -6, 20), ("touch_rail_20", -2, -6, 20),
                                                      ("touch_rail_30", -3, -5, 20), ("touch_free_45", -4, -4, 20), ("touch_side", -6, -1, 20) })
            await Measure(name, 500, 1000, async inputs =>
            {
                double x = Width * .75, y = Height * .85;
                inputs.Add(At());
                Script.Touch(window, view, x, y, Script.Finger.Down);
                for (int i = 0; i < steps; i++)
                {
                    await Task.Delay(10);
                    x += dx / scale; y += dy / scale;
                    inputs.Add(At());
                    Script.Touch(window, view, x, y, Script.Finger.Move);
                }
                inputs.Add(At());
                Script.Touch(window, view, x, y, Script.Finger.Up);
            }, 3000);

        File.WriteAllText(Path.Combine(folder, "scroll-trace.json"), JsonSerializer.Serialize(new { scale, width = Width, height = Height, content_width = ContentWidth, content_height = ContentHeight, runs }));
    }
}
