using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Linq;
using System.Text.Json;
using System.Threading.Tasks;
using Microsoft.UI;
using Microsoft.UI.Xaml;
using Microsoft.UI.Xaml.Automation;
using Microsoft.UI.Xaml.Automation.Peers;
using Microsoft.UI.Xaml.Automation.Provider;
using Microsoft.UI.Xaml.Controls;
using Microsoft.UI.Xaml.Controls.Primitives;
using Microsoft.UI.Input;
using Microsoft.UI.Xaml.Input;
using Microsoft.UI.Xaml.Media;
using Windows.System;
using WinRT.Interop;

namespace Reference;

/// <summary>Where a ScrollView stands after each input, by the clock: the numbers that no source of WinUI holds, because
/// Windows itself moves the view (its InteractionTracker). ui/scroller.c is held to them.</summary>
public static class ScrollTrace
{
    private const double Width = 400, Height = 300, ContentWidth = 3000, ContentHeight = 6000;

    public static async Task RunAsync(Window window, Grid canvas, string folder, int part)
    {
        // A view takes no focus of its own; its keys come from what has the focus in it.
        var button = new Button { Content = "Inside", HorizontalAlignment = HorizontalAlignment.Left, VerticalAlignment = VerticalAlignment.Top, Margin = new Thickness(560, 1040, 0, 0) };
        var board = new Grid { Width = ContentWidth, Height = ContentHeight, Background = new SolidColorBrush(Colors.SteelBlue) };
        board.Children.Add(button);
        var view = new ScrollView
        {
            Width = Width, Height = Height, HorizontalAlignment = HorizontalAlignment.Left, VerticalAlignment = VerticalAlignment.Top,
            Margin = new Thickness(40), ContentOrientation = ScrollingContentOrientation.None, ZoomMode = ScrollingZoomMode.Enabled,
            Content = board,
        };
        AutomationProperties.SetName(view, "Board");
        canvas.Children.Add(view);
        await Task.Delay(800);
        var hwnd = WindowNative.GetWindowHandle(window);
        double scale = view.XamlRoot.RasterizationScale;
        var clock = Stopwatch.StartNew();
        var runs = new List<object>();
        var provider = new List<object>();
        var states = new List<object>();
        void Save() => File.WriteAllText(Path.Combine(folder, "scroll-trace.json"), JsonSerializer.Serialize(new { scale, width = Width, height = Height, content_width = ContentWidth, content_height = ContentHeight, runs, provider, states }));
        List<double[]>? frames = null;
        ScrollView? second = null;
        void Look() => frames?.Add(second == null ? new[] { clock.Elapsed.TotalMilliseconds, view.HorizontalOffset, view.VerticalOffset, view.ZoomFactor }
                                                  : new[] { clock.Elapsed.TotalMilliseconds, view.HorizontalOffset, view.VerticalOffset, view.ZoomFactor, second.VerticalOffset });
        view.ViewChanged += (_, _) => Look();
        CompositionTarget.Rendering += (_, _) => Look();

        async Task Rest(double x, double y)
        {
            view.ZoomTo(1, new System.Numerics.Vector2(0, 0), new ScrollingZoomOptions(ScrollingAnimationMode.Disabled));
            await Task.Delay(150);
            view.ScrollTo(x, y, new ScrollingScrollOptions(ScrollingAnimationMode.Disabled, ScrollingSnapPointsMode.Ignore));
            second?.ScrollTo(0, 300, new ScrollingScrollOptions(ScrollingAnimationMode.Disabled, ScrollingSnapPointsMode.Ignore));
            await Task.Delay(250);
        }
        int now = 1; // the machine is on for some minutes, so one start records one part: 1 is the view, 2 snap points, bars, screen readers and a view in a view, 3 a wheel at the edges, 4 the rest of the keys
        async Task Measure(string name, double x, double y, Func<List<double>, Task> act, int milliseconds)
        {
            // A computer that is held up tells a frame late: a long wait, and then two at once. Such a run is done again.
            for (int again = 0; now == part && await Held(name, x, y, act, milliseconds, again == 3); again++) { }
        }
        async Task<bool> Held(string name, double x, double y, Func<List<double>, Task> act, int milliseconds, bool last)
        {
            await Rest(x, y);
            var inputs = new List<double>();
            var seen = frames = new List<double[]>();
            Look();
            await act(inputs);
            // It has come to rest when nothing moved for 400 ms, and milliseconds is the longest that this may take.
            int known = 0;
            double since = clock.Elapsed.TotalMilliseconds, began = since;
            while (clock.Elapsed.TotalMilliseconds - began < milliseconds && clock.Elapsed.TotalMilliseconds - since < 400)
            {
                await Task.Delay(50);
                int count = seen.Count;
                if (Enumerable.Range(Math.Max(1, known), Math.Max(0, count - Math.Max(1, known))).Any(i => !seen[i].Skip(1).SequenceEqual(seen[i - 1].Skip(1)))) since = clock.Elapsed.TotalMilliseconds;
                known = count;
            }
            Look();
            frames = null;
            double start = inputs.Count > 0 ? inputs[0] : seen[0][0];
            var moved = new List<double[]>();
            foreach (var one in seen)
            {
                var stood = one.ToArray();
                stood[0] = Math.Round(one[0] - start, 2);
                if (moved.Count == 0 || !moved[^1].Skip(1).SequenceEqual(stood.Skip(1))) moved.Add(stood);
            }
            bool held = Enumerable.Range(3, Math.Max(0, moved.Count - 3)).Any(i => moved[i - 1][0] - moved[i - 2][0] > 24 && moved[i][0] - moved[i - 1][0] < 8);
            if (held && !last) return true;
            runs.Add(new { name, inputs = inputs.Select(at => Math.Round(at - start, 2)).ToArray(), frames = moved });
            return false;
        }
        double At() => clock.Elapsed.TotalMilliseconds;
        Func<List<double>, Task> Wheel(int count, int delta, int apart, bool sideways = false, VirtualKey held = VirtualKey.None) => async inputs =>
        {
            Script.MoveMouse(window, view, 150, 100); // the first notch after a pen goes nowhere otherwise
            await Task.Delay(200);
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

        Func<List<double>, Task> Key(VirtualKey key, int times, bool ctrl) => async inputs =>
        {
            for (int i = 0; i < times; i++)
            {
                inputs.Add(At());
                Script.SendKeyChord(hwnd, (ushort)key, ctrl, "scroll_key");
                if (i + 1 < times) await Task.Delay(60);
            }
        };
        var keys = new[] { VirtualKey.Down, VirtualKey.Up, VirtualKey.Left, VirtualKey.Right, VirtualKey.PageDown, VirtualKey.PageUp, VirtualKey.Home, VirtualKey.End };
        if (!button.Focus(FocusState.Keyboard)) throw new InvalidOperationException("The button in the view takes no focus");
        await Task.Delay(100);
        foreach (var key in keys) await Measure($"key_{key}", 500, 1000, Key(key, 1, false), 2000);
        foreach (var key in keys) await Measure($"key_ctrl_{key}", 500, 1000, Key(key, 1, true), 2000);
        await Measure("key_Down_three", 500, 1000, Key(VirtualKey.Down, 3, false), 2000);
        var first = new[] { "key_rtl_Left", "key_rtl_Right", "key_sideways_Home", "key_sideways_End", "key_rtl_sideways_Home", "key_rtl_sideways_End" };
        view.FlowDirection = FlowDirection.RightToLeft;
        foreach (var key in new[] { VirtualKey.Left, VirtualKey.Right }) await Measure($"key_rtl_{key}", 500, 1000, Key(key, 1, false), 2000);
        view.VerticalScrollMode = ScrollingScrollMode.Disabled;
        foreach (var key in new[] { VirtualKey.Home, VirtualKey.End }) await Measure($"key_rtl_sideways_{key}", 500, 1000, Key(key, 1, false), 2000);
        view.FlowDirection = FlowDirection.LeftToRight;
        foreach (var key in new[] { VirtualKey.Home, VirtualKey.End }) await Measure($"key_sideways_{key}", 500, 1000, Key(key, 1, false), 2000);
        view.VerticalScrollMode = ScrollingScrollMode.Auto;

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

        await Measure("velocity_edge", 500, ContentHeight - Height - 60, inputs =>
        {
            inputs.Add(At());
            view.AddScrollVelocity(new System.Numerics.Vector2(0, 1000), null);
            return Task.CompletedTask;
        }, 3000);

        // A finger or a pen: so many steps of so many pixels, 10 ms apart. Then it goes up.
        Func<List<double>, Task> Drag(FrameworkElement on, double x, double y, double dx, double dy, int steps, bool pen = false) => async inputs =>
        {
            double atX = x, atY = y; // a run that is done again begins at the same place
            inputs.Add(At());
            Script.Contact(window, on, atX, atY, Script.Finger.Down, pen);
            for (int i = 0; i < steps; i++)
            {
                await Task.Delay(10);
                atX += dx / scale; atY += dy / scale;
                inputs.Add(At());
                Script.Contact(window, on, atX, atY, Script.Finger.Move, pen);
            }
            inputs.Add(At());
            Script.Contact(window, on, atX, atY, Script.Finger.Up, pen);
        };
        const double low = Height * .85, right = Width * .75;
        foreach (var (name, dx, dy, steps) in new[] { ("touch_slow", 0, -2, 40), ("touch_fast", 0, -8, 20), ("touch_faster", 0, -14, 15), ("touch_rail_10", -1, -6, 20), ("touch_rail_20", -2, -6, 20),
                                                      ("touch_rail_30", -3, -5, 20), ("touch_free_45", -4, -4, 20), ("touch_side", -6, -1, 20) })
            await Measure(name, 500, 1000, Drag(view, right, low, dx, dy, steps), 3000);
        await Measure("touch_over_the_top", 500, 20, Drag(view, right, 40, 0, 8, 20), 3000);
        await Measure("touch_to_the_end", 500, ContentHeight - Height - 200, Drag(view, right, low, 0, -14, 15), 3000);
        await Measure("touch_over_and_back", 500, 20, async inputs =>
        {
            inputs.Add(At());
            double y = 40;
            Script.Contact(window, view, right, y, Script.Finger.Down, false);
            for (int i = 0; i < 24; i++)
            {
                await Task.Delay(10);
                y += i < 14 ? 8 : -8;
                inputs.Add(At());
                Script.Contact(window, view, right, y, Script.Finger.Move, false);
            }
            inputs.Add(At());
            Script.Contact(window, view, right, y, Script.Finger.Up, false);
        }, 3000);
        await Measure("pen_drag", 500, 1000, Drag(view, right, low, 0, -8, 20, true), 3000);

        // Rows of 100 units, on one of which the view has to come to rest.
        var rows = new RepeatedScrollSnapPoint(0, 100, 0, ContentHeight - Height, ScrollSnapPointsAlignment.Near);
        view.ScrollPresenter.VerticalSnapPoints.Add(rows);
        await Measure("snap_wheel_two", 500, 1000, Wheel(2, -120, 60), 2000);
        await Measure("snap_touch", 500, 1000, Drag(view, right, low, 0, -8, 20), 3000);
        await Measure("snap_touch_slow", 500, 1000, Drag(view, right, low, 0, -2, 40), 3000);
        foreach (var how in new[] { ScrollingSnapPointsMode.Default, ScrollingSnapPointsMode.Ignore })
            await Measure($"snap_scroll_{how}", 500, 1000, inputs =>
            {
                inputs.Add(At());
                view.ScrollTo(500, 1130, new ScrollingScrollOptions(ScrollingAnimationMode.Enabled, how));
                return Task.CompletedTask;
            }, 2000);
        await Measure("snap_key_page", 500, 1000, async inputs => { button.Focus(FocusState.Keyboard); await Task.Delay(50); await Key(VirtualKey.PageDown, 1, false)(inputs); }, 2000);
        view.ScrollPresenter.VerticalSnapPoints.Remove(rows);

        Save();
        if (part == 1) return;
        now = 3;
        // Less way than a notch wants: which edge, how much there is and whether the view is in another one.
        foreach (int left in new[] { 10, 20, 40 })
        {
            await Measure($"edge_first_{left}", 500, left, Wheel(1, 120, 0), 1500);
            await Measure($"edge_last_{left}", 500, ContentHeight - Height - left, Wheel(1, -120, 0), 1500);
        }
        await Measure("edge_last_two", 500, ContentHeight - Height - 60, Wheel(2, -120, 60), 1500);
        // Every key with and without Ctrl where part 1 has only some: from right to left, and with one direction turned off.
        now = 4;
        if (part == 4 && !button.Focus(FocusState.Keyboard)) throw new InvalidOperationException("The button in the view takes no focus");
        foreach (var (name, flow, across, down) in new[] { ("rtl_", FlowDirection.RightToLeft, true, true), ("sideways_", FlowDirection.LeftToRight, true, false),
                                                           ("rtl_sideways_", FlowDirection.RightToLeft, true, false), ("upright_", FlowDirection.LeftToRight, false, true) })
        {
            view.FlowDirection = flow;
            view.HorizontalScrollMode = across ? ScrollingScrollMode.Auto : ScrollingScrollMode.Disabled;
            view.VerticalScrollMode = down ? ScrollingScrollMode.Auto : ScrollingScrollMode.Disabled;
            foreach (bool ctrl in new[] { false, true })
                foreach (var key in keys)
                {
                    string run = $"key_{name}{(ctrl ? "ctrl_" : "")}{key}";
                    if (!first.Contains(run)) await Measure(run, 500, 1000, Key(key, 1, ctrl), 2000);
                }
        }
        view.FlowDirection = FlowDirection.LeftToRight;
        view.HorizontalScrollMode = view.VerticalScrollMode = ScrollingScrollMode.Auto;
        now = 2;
        // It has to come to a point by itself: only then it knows, for the next notch, that it stands on one (IdleStateEntered).
        view.ScrollPresenter.VerticalSnapPoints.Add(rows);
        await Measure("snap_wheel_after_rest", 500, 1000, async inputs =>
        {
            inputs.Add(At());
            view.ScrollTo(500, 1090, new ScrollingScrollOptions(ScrollingAnimationMode.Enabled, ScrollingSnapPointsMode.Default));
            await Task.Delay(1500);
            await Wheel(1, -120, 0)(inputs);
        }, 4000);
        view.ScrollPresenter.VerticalSnapPoints.Remove(rows);
        if (part == 2)
        {
            states = await StatesAsync(window, view);
            Save();
            provider = await ProviderAsync(view);
            Save();
        }
        canvas.Children.Remove(view);

        // A view in a view: what the inner one has no way left for.
        var inside = new Border { Width = 300, Height = 1000, Background = new SolidColorBrush(Colors.SteelBlue) };
        var inner = new ScrollView { Width = 300, Height = 200, HorizontalAlignment = HorizontalAlignment.Left, VerticalAlignment = VerticalAlignment.Top, Margin = new Thickness(0, 350, 0, 0), Content = inside };
        var rest = new Grid { Width = 380, Height = 2000, Background = new SolidColorBrush(Colors.Olive) };
        rest.Children.Add(inner);
        var outer = new ScrollView { Width = Width, Height = Height, HorizontalAlignment = HorizontalAlignment.Left, VerticalAlignment = VerticalAlignment.Top, Margin = new Thickness(40), Content = rest };
        canvas.Children.Add(outer);
        await Task.Delay(500);
        view = inner;
        second = outer;
        async Task Nested(string name, double y, Func<List<double>, Task> act)
        {
            await Measure(name, 0, y, act, 3000);
        }
        foreach (var mode in new[] { ScrollingChainMode.Auto, ScrollingChainMode.Always, ScrollingChainMode.Never })
        {
            inner.VerticalScrollChainMode = mode;
            await Nested($"nest_{mode}_wheel_at_end", 800, Wheel(1, -120, 0));
            await Nested($"nest_{mode}_wheel_near_end", 780, Wheel(1, -120, 0));
            await Nested($"nest_{mode}_drag_at_end", 800, Drag(outer, 200, 230, 0, -8, 15)); // the inner view moves with the outer one, a finger does not
            await Nested($"nest_{mode}_drag_near_end", 760, Drag(outer, 200, 230, 0, -8, 15));
            await Nested($"nest_{mode}_fling_to_end", 600, Drag(outer, 200, 230, 0, -14, 10));
        }
        inner.VerticalScrollChainMode = ScrollingChainMode.Auto;
        inner.VerticalScrollMode = ScrollingScrollMode.Disabled;
        await Nested("nest_disabled_wheel", 400, Wheel(1, -120, 0));
        await Nested("nest_disabled_drag", 400, Drag(outer, 200, 230, 0, -8, 15));
        inner.VerticalScrollMode = ScrollingScrollMode.Enabled;
        now = 3;
        foreach (int left in new[] { 10, 20, 40 })
        {
            await Nested($"nest_edge_first_{left}", left, Wheel(1, 120, 0));
            await Nested($"nest_edge_last_{left}", 800 - left, Wheel(1, -120, 0));
        }
        now = 4;
        if (part == 4)
        {
            var within = new Button { Content = "Within", VerticalAlignment = VerticalAlignment.Top };
            inside.Child = within;
            await Task.Delay(200);
            if (!within.Focus(FocusState.Keyboard)) throw new InvalidOperationException("The button in the inner view takes no focus");
            await Task.Delay(500);
        }
        foreach (var key in new[] { VirtualKey.Down, VirtualKey.PageDown, VirtualKey.End })
        {
            await Nested($"nest_key_at_end_{key}", 800, Key(key, 1, false));
            await Nested($"nest_key_near_end_{key}", 790, Key(key, 1, false));
        }
        foreach (var key in new[] { VirtualKey.Up, VirtualKey.PageUp, VirtualKey.Home })
        {
            await Nested($"nest_key_at_start_{key}", 0, Key(key, 1, false));
            await Nested($"nest_key_near_start_{key}", 10, Key(key, 1, false));
        }

        Save();
    }

    /// <summary>What a screen reader is told, and what comes of what it asks for.</summary>
    private static async Task<List<object>> ProviderAsync(ScrollView view)
    {
        var said = new List<object>();
        var peer = FrameworkElementAutomationPeer.CreatePeerForElement(view.ScrollPresenter); // ScrollView has no peer of its own
        var scroll = (IScrollProvider)peer.GetPattern(PatternInterface.Scroll);
        async Task Ask(string what, Action act)
        {
            string error = "";
            try { act(); } catch (Exception wrong) { error = wrong.GetType().Name; }
            await Task.Delay(700); // Windows moves the view, and that takes some frames
            said.Add(new
            {
                what, error, name = peer.GetName(), type = peer.GetAutomationControlType().ToString(), across = scroll.HorizontallyScrollable, down = scroll.VerticallyScrollable,
                percent = new[] { scroll.HorizontalScrollPercent, scroll.VerticalScrollPercent }, size = new[] { scroll.HorizontalViewSize, scroll.VerticalViewSize },
                offset = new[] { view.HorizontalOffset, view.VerticalOffset },
            });
        }
        view.ScrollTo(500, 1000, new ScrollingScrollOptions(ScrollingAnimationMode.Disabled, ScrollingSnapPointsMode.Ignore));
        await Ask("read", () => { });
        await Ask("percent 50 25", () => scroll.SetScrollPercent(50, 25));
        await Ask("percent none 75", () => scroll.SetScrollPercent(-1, 75));
        await Ask("percent 101 10", () => scroll.SetScrollPercent(101, 10));
        await Ask("percent -2 10", () => scroll.SetScrollPercent(-2, 10));
        await Ask("scroll small down", () => scroll.Scroll(ScrollAmount.NoAmount, ScrollAmount.SmallIncrement));
        await Ask("scroll large both", () => scroll.Scroll(ScrollAmount.LargeIncrement, ScrollAmount.LargeDecrement));
        view.IsEnabled = false;
        await Ask("disabled percent 10 10", () => scroll.SetScrollPercent(10, 10));
        view.IsEnabled = true;
        view.HorizontalScrollMode = ScrollingScrollMode.Disabled;
        await Ask("across off percent 10 10", () => scroll.SetScrollPercent(10, 10));
        view.HorizontalScrollMode = ScrollingScrollMode.Auto;
        return said;
    }

    /// <summary>The states of the bars and of the square between them, by the clock, as the pointer comes and goes.</summary>
    private static async Task<List<object>> StatesAsync(Window window, ScrollView view)
    {
        var seen = new List<object>();
        var root = (FrameworkElement)VisualTreeHelper.GetChild(view, 0);
        var groups = VisualStateManager.GetVisualStateGroups(root);
        var square = root.FindName("PART_ScrollBarsSeparator") as UIElement;
        var clock = Stopwatch.StartNew();
        string last = "";
        void Look(object? sender, object? arguments)
        {
            string now = string.Join(",", groups.Select(group => $"{group.Name}={group.CurrentState?.Name}")) + $",square={(square == null ? "none" : square.Visibility == Visibility.Visible ? Math.Round(square.Opacity, 2).ToString(System.Globalization.CultureInfo.InvariantCulture) : "gone")}";
            if (now == last) return;
            seen.Add(new { at = Math.Round(clock.Elapsed.TotalMilliseconds, 1), now });
            last = now;
        }
        void Say(string what) => seen.Add(new { at = Math.Round(clock.Elapsed.TotalMilliseconds, 1), what });
        // What WinUI makes of the pointer: it tells again of one that stands still when something below it has changed.
        PointerEventHandler Told(string what) => (_, e) => seen.Add(new { at = Math.Round(clock.Elapsed.TotalMilliseconds, 1), told = what, handled = e.Handled, generated = e.IsGenerated, touch = e.Pointer.PointerDeviceType == PointerDeviceType.Touch });
        view.AddHandler(UIElement.PointerEnteredEvent, Told("entered"), true);
        view.AddHandler(UIElement.PointerMovedEvent, Told("moved"), true);
        view.AddHandler(UIElement.PointerExitedEvent, Told("left"), true);
        foreach (var name in new[] { "PART_HorizontalScrollBar", "PART_VerticalScrollBar" })
            if (root.FindName(name) is UIElement bar)
            {
                bar.AddHandler(UIElement.PointerEnteredEvent, Told("entered " + name), true);
                bar.AddHandler(UIElement.PointerExitedEvent, Told("left " + name), true);
            }
        CompositionTarget.Rendering += Look;
        Say("rest"); await Task.Delay(2500);
        Say("mouse over the content"); Script.MoveMouse(window, view, 100, 100); await Task.Delay(100); Script.MoveMouse(window, view, 110, 100); await Task.Delay(3500);
        Say("mouse over the upright bar"); Script.MoveMouse(window, view, Width - 6, 120); await Task.Delay(2500);
        Say("mouse over the content again"); Script.MoveMouse(window, view, 100, 120); await Task.Delay(8000);
        Say("mouse along the upright bar");
        for (int i = 0; i < 10; i++) { Script.MoveMouse(window, view, Width - 6, 100 + 4 * i); await Task.Delay(50); }
        await Task.Delay(1500);
        Say("mouse out of the view"); Script.MoveMouse(window, view, Width + 60, 120); await Task.Delay(7000);
        Say("mouse along the content");
        for (int i = 0; i < 10; i++) { Script.MoveMouse(window, view, 100 + 4 * i, 120); await Task.Delay(50); }
        await Task.Delay(5000);
        Say("mouse out of the view from the content"); Script.MoveMouse(window, view, Width + 60, 140); await Task.Delay(6000);
        Say("finger drags");
        Script.Contact(window, view, 300, 250, Script.Finger.Down, false);
        for (int i = 1; i <= 15; i++) { await Task.Delay(10); Script.Contact(window, view, 300, 250 - 6 * i, Script.Finger.Move, false); }
        Script.Contact(window, view, 300, 160, Script.Finger.Up, false);
        await Task.Delay(4500);
        Say("off"); view.IsEnabled = false; await Task.Delay(1000);
        Say("on"); view.IsEnabled = true; await Task.Delay(1000);
        CompositionTarget.Rendering -= Look;
        return seen;
    }
}
