using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Linq;
using System.Text.Json;
using System.Threading.Tasks;
using Microsoft.UI.Xaml;
using Microsoft.UI.Xaml.Controls;
using Microsoft.UI.Xaml.Controls.Primitives;
using Microsoft.UI.Xaml.Media;

namespace Reference;

/// <summary>What a real ScrollBar does with a held button and with its thumb, by the clock, and where its thumb then stands.
/// ui/controls/scroll_bar.c is held to it.</summary>
public static class BarTrace
{
    private const double Width = 12, Height = 200;

    public static async Task RunAsync(Window window, Grid canvas, string folder)
    {
        List<object> runs = new(), repeats = new();
        var clock = Stopwatch.StartNew();
        double scale = canvas.XamlRoot.RasterizationScale;
        // name, value to begin with, largest value and the visible part; then the moves: milliseconds to wait, what, x, y
        async Task Run(string name, double value, double most, double viewport, params (int Wait, string What, double X, double Y)[] steps)
        {
            var bar = new ScrollBar
            {
                Orientation = Orientation.Vertical, Width = Width, Height = Height, Minimum = 0, Maximum = most, ViewportSize = viewport,
                SmallChange = 10, LargeChange = 100, Value = value, IndicatorMode = ScrollingIndicatorMode.MouseIndicator,
                HorizontalAlignment = HorizontalAlignment.Left, VerticalAlignment = VerticalAlignment.Top, Margin = new Thickness(200, 200, 0, 0),
            };
            canvas.Children.Add(bar);
            await Task.Delay(500);
            var thumb = Find(bar, "VerticalThumb") ?? throw new InvalidOperationException("The bar has no VerticalThumb");
            var told = new List<double[]>();
            bar.Scroll += (_, e) => told.Add(new[] { clock.Elapsed.TotalMilliseconds, e.NewValue, (double)e.ScrollEventType });
            double[] Place()
            {
                bar.UpdateLayout();
                var at = thumb.TransformToVisual(bar).TransformPoint(new Windows.Foundation.Point(0, 0));
                return new[] { Math.Round(at.Y, 3), Math.Round(thumb.ActualHeight, 3) };
            }
            Script.MoveMouse(window, bar, Width / 2, Height / 2);
            await Task.Delay(700); // it has grown
            var acts = new List<object>();
            double[] first = Place();
            double start = clock.Elapsed.TotalMilliseconds;
            foreach (var (wait, what, x, y) in steps)
            {
                double at = clock.Elapsed.TotalMilliseconds - start;
                if (what == "move") Script.MoveMouse(window, bar, x, y);
                else Script.MouseButton(window, bar, x, y, what == "down");
                await Task.Delay(wait);
                acts.Add(new { at = Math.Round(at, 1), what, x, y, wait, value = bar.Value, thumb = Place() });
            }
            runs.Add(new { name, value, most, viewport, thumb = first, acts, told = told.Select(one => new[] { Math.Round(one[0] - start, 1), one[1], one[2] }).ToArray() });
            canvas.Children.Remove(bar);
            Script.MoveMouse(window, canvas, 8, 8);
            await Task.Delay(200);
        }
        const double middle = Width / 2;
        // An arrow that is held, one that the pointer leaves and comes back to, and one click.
        await Run("arrow_held", 0, 300, 100, (1500, "down", middle, 194), (200, "up", middle, 194));
        await Run("arrow_left", 0, 300, 100, (800, "down", middle, 194), (400, "move", middle - 80, 194), (900, "move", middle, 194), (200, "up", middle, 194));
        foreach (int away in new[] { 30, 150, 250, 600, 900, 1400 })
            await Run($"arrow_away_{away}", 0, 300, 100, (800, "down", middle, 194), (away, "move", middle - 80, 194), (900, "move", middle, 194), (200, "up", middle, 194));
        await Run("arrow_left_early", 0, 300, 100, (200, "down", middle, 194), (150, "move", middle - 80, 194), (900, "move", middle, 194), (200, "up", middle, 194));
        await Run("arrow_left_early_long", 0, 300, 100, (200, "down", middle, 194), (700, "move", middle - 80, 194), (900, "move", middle, 194), (200, "up", middle, 194));
        await Run("arrow_click", 100, 300, 100, (60, "down", middle, 6), (900, "up", middle, 6));
        // A second press, soon and late, after one that repeated and one that did not.
        foreach (var (held, rest) in new[] { (200, 100), (200, 900), (800, 100), (800, 900) })
            await Run($"arrow_twice_{held}_{rest}", 0, 300, 100, (held, "down", middle, 194), (rest, "up", middle, 194), (900, "down", middle, 194), (200, "up", middle, 194));
        // The track, until the thumb is under the pointer.
        await Run("track_held", 0, 1000, 100, (1800, "down", middle, 110), (200, "up", middle, 110));
        // The same with a hand that is not quite still.
        await Run("track_moving", 0, 1000, 100, (650, "down", middle, 110), (150, "move", middle, 111), (150, "move", middle, 110), (150, "move", middle, 111), (150, "move", middle, 110),
                  (150, "move", middle, 111), (150, "move", middle, 110), (400, "move", middle, 111), (200, "up", middle, 111));
        // The thumb: along, to the side, beyond the end and back, and let go.
        await Run("thumb", 0, 300, 100, (150, "down", middle, 30), (150, "move", middle, 74), (150, "move", middle + 400, 74), (150, "move", middle - 190, 74),
                  (150, "move", middle, 450), (150, "move", middle, 41), (150, "move", middle, 0), (150, "move", middle, 52), (150, "up", middle, 52), (150, "move", middle, 90));
        // A RepeatButton of its own, with the delay and the interval that it comes with: 60 x 32 units, and the same moves.
        async Task Repeat(string name, ClickMode mode, params (int Wait, string What, double X, double Y)[] steps)
        {
            var button = new RepeatButton { Width = 60, Height = 32, ClickMode = mode, HorizontalAlignment = HorizontalAlignment.Left, VerticalAlignment = VerticalAlignment.Top, Margin = new Thickness(200, 200, 0, 0) };
            canvas.Children.Add(button);
            await Task.Delay(500);
            var told = new List<double>();
            double start = clock.Elapsed.TotalMilliseconds;
            button.Click += (_, _) => told.Add(Math.Round(clock.Elapsed.TotalMilliseconds - start, 1));
            var acts = new List<object>();
            foreach (var (wait, what, x, y) in steps)
            {
                double at = clock.Elapsed.TotalMilliseconds - start;
                if (what == "move") Script.MoveMouse(window, button, x, y);
                else Script.MouseButton(window, button, x, y, what == "down");
                await Task.Delay(wait);
                acts.Add(new { at = Math.Round(at, 1), what, x, y, wait });
            }
            repeats.Add(new { name, mode = mode.ToString(), delay = button.Delay, interval = button.Interval, acts, told });
            canvas.Children.Remove(button);
            Script.MoveMouse(window, canvas, 8, 8);
            await Task.Delay(200);
        }
        await Repeat("held", ClickMode.Press, (1100, "down", 30, 16), (300, "up", 30, 16));
        foreach (int away in new[] { 30, 250, 900 })
            await Repeat($"away_{away}", ClickMode.Press, (800, "down", 30, 16), (away, "move", 30, 90), (700, "move", 30, 16), (200, "up", 30, 16));
        await Repeat("left_early", ClickMode.Press, (200, "down", 30, 16), (700, "move", 30, 90), (700, "move", 30, 16), (200, "up", 30, 16));
        foreach (var (held, rest) in new[] { (200, 900), (800, 100), (800, 900) })
            await Repeat($"twice_{held}_{rest}", ClickMode.Press, (held, "down", 30, 16), (rest, "up", 30, 16), (900, "down", 30, 16), (200, "up", 30, 16));
        await Repeat("hover", ClickMode.Hover, (900, "move", 30, 16), (300, "move", 30, 90), (900, "move", 30, 16), (200, "move", 30, 90));
        // Where the thumb stands: short and long ranges.
        foreach (var (value, most, viewport) in new[] { (0.0, 300.0, 100.0), (50, 300, 100), (150, 300, 100), (299, 300, 100), (300, 300, 100), (3333, 10000, 10), (7, 13, 200), (1, 3, 0), (500, 1000, 1), (62, 100, 37) })
            await Run($"place_{value}_{most}_{viewport}", value, most, viewport);
        File.WriteAllText(Path.Combine(folder, "bar-trace.json"), JsonSerializer.Serialize(new { scale, width = Width, height = Height, small = 10, large = 100, runs, repeats }));
    }

    private static FrameworkElement? Find(DependencyObject root, string name)
    {
        for (int i = 0; i < VisualTreeHelper.GetChildrenCount(root); i++)
        {
            var child = VisualTreeHelper.GetChild(root, i);
            if (child is FrameworkElement element && element.Name == name) return element;
            if (Find(child, name) is { } found) return found;
        }
        return null;
    }
}
