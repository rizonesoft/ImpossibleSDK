using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Linq;
using System.Text.Json;
using System.Threading.Tasks;
using Microsoft.UI.Xaml;
using Microsoft.UI.Xaml.Automation.Peers;
using Microsoft.UI.Xaml.Controls;
using Microsoft.UI.Xaml.Input;
using Microsoft.UI.Xaml.Media;
using Windows.System;
using WinRT.Interop;

namespace Reference;

/// <summary>What a real CalendarView does with a wheel, a finger, its arrows, its header and the keys: where its months stand in every
/// frame, and after each step the header, the focus, the chosen days and the items that are seen. ui/controls/calendar_view.c is held to it.
/// A day is a count from 1970-01-01.</summary>
public static class CalendarTrace
{
    private static readonly string[] Views = { "Month", "Year", "Decade" };

    private static DateTimeOffset Date(int year, int month, int day) => new(new DateTime(year, month, day, 12, 0, 0, DateTimeKind.Local));
    private static int Day(DateTimeOffset date) => (date.LocalDateTime.Date - new DateTime(1970, 1, 1)).Days;

    /// <summary>One view, and what is done with it.</summary>
    private sealed class Run
    {
        public readonly CalendarView View;
        public readonly List<object> Steps = new();
        public string Name = "";
        private readonly Window _window;
        private readonly Stopwatch _clock = Stopwatch.StartNew();
        private readonly List<object> _told = new();
        private readonly Dictionary<string, FrameworkElement> _parts = new();
        private Dictionary<string, List<object[]>>? _frames;
        private double _start, _moved;
        private List<double> _inputs = new();

        public Run(Window window, CalendarView view)
        {
            _window = window;
            View = view;
            view.SelectedDatesChanged += (_, e) => _told.Add(new { added = e.AddedDates.Select(Day).ToArray(), removed = e.RemovedDates.Select(Day).ToArray() });
        }

        public FrameworkElement Part(string name)
        {
            if (!_parts.TryGetValue(name, out var found)) _parts[name] = found = Find(View, name) ?? throw new InvalidOperationException("The view has no " + name);
            return found;
        }

        private string Mode => View.DisplayMode.ToString();

        private void Frame(object? sender, object? arguments)
        {
            if (_frames == null) return;
            double at = Math.Round(_clock.Elapsed.TotalMilliseconds - _start, 1);
            void Say(string what, object value)
            {
                if (!_frames.TryGetValue(what, out var list)) _frames[what] = list = new();
                if (list.Count > 0 && Equals(list[^1][1], value)) return;
                if (list.Count > 0) _moved = _clock.Elapsed.TotalMilliseconds;
                list.Add(new[] { at, value });
            }
            Say("header", ((Button)Part("HeaderButton")).Content?.ToString() ?? "");
            Say("header opacity", Math.Round(Part("HeaderButton").Opacity, 3));
            foreach (string view in Views)
            {
                Say(view + " offset", Math.Round(((ScrollViewer)Part(view + "ViewScrollViewer")).VerticalOffset, 2));
                var zoomed = Part(view == "Month" ? "MonthView" : view + "ViewScrollViewer"); // the names of the days go along with the days
                Say(view + " opacity", Math.Round(zoomed.Opacity, 3));
                Say(view + " seen", zoomed.Visibility == Visibility.Visible ? 1 : 0);
                if (zoomed.RenderTransform is ScaleTransform scale) Say(view + " scale", Math.Round(scale.ScaleX, 4));
            }
            Say("background opacity", Math.Round(Part("BackgroundLayer").Opacity, 3));
        }

        public void Input() => _inputs.Add(Math.Round(_clock.Elapsed.TotalMilliseconds - _start, 1));

        /// <summary>Does it, waits until nothing has moved for 350 ms and keeps what is then there.</summary>
        public async Task Step(string act, Func<Task> what, bool items = false)
        {
            _told.Clear();
            _inputs = new();
            _frames = new();
            _start = _moved = _clock.Elapsed.TotalMilliseconds;
            Frame(null, null);
            CompositionTarget.Rendering += Frame;
            string error = "";
            try { await what(); } catch (Exception wrong) when (act.StartsWith("set ")) { error = wrong.GetType().Name; }
            double began = _clock.Elapsed.TotalMilliseconds;
            _moved = Math.Max(_moved, began);
            while (_clock.Elapsed.TotalMilliseconds - began < 4000 && _clock.Elapsed.TotalMilliseconds - _moved < 350) await Task.Delay(40);
            CompositionTarget.Rendering -= Frame;
            var frames = _frames.Where(one => one.Value.Count > 1).ToDictionary(one => one.Key, one => one.Value);
            _frames = null;
            Steps.Add(new { act, inputs = _inputs, error, frames, told = _told.ToArray(), state = State(items) });
        }

        private object State(bool items)
        {
            View.UpdateLayout();
            var scroll = (ScrollViewer)Part(Mode + "ViewScrollViewer");
            var focused = FocusManager.GetFocusedElement(View.XamlRoot) as FrameworkElement;
            var seen = Seen();
            return new
            {
                mode = Mode, header = ((Button)Part("HeaderButton")).Content?.ToString(), up = ((Button)Part("HeaderButton")).IsEnabled,
                previous = ((Button)Part("PreviousButton")).IsEnabled, next = ((Button)Part("NextButton")).IsEnabled,
                offset = Math.Round(scroll.VerticalOffset, 2), viewport = Math.Round(scroll.ViewportHeight, 2), extent = Math.Round(scroll.ExtentHeight, 1),
                focus = focused == null ? "" : focused is CalendarViewDayItem day ? Day(day.Date).ToString() : focused.Name != "" ? focused.Name : Called(focused),
                chosen = View.SelectedDates.Select(Day).ToArray(), first = seen.Count > 0 ? Label(seen[0]) : null, last = seen.Count > 0 ? Label(seen[^1]) : null,
                items = items ? seen.Select(one => (object)new { name = Label(one), at = Place(one) }).ToArray() : null,
                size = items ? new[] { View.ActualWidth, View.ActualHeight, View.DesiredSize.Width, View.DesiredSize.Height } : null,
                parts = items ? new[] { "HeaderButton", "PreviousButton", "NextButton", "WeekDayNames", Mode + "ViewScrollViewer" }.ToDictionary(name => name, name => Place(Part(name))) : null,
                days = items ? Enumerable.Range(1, 7).Select(i => Find(View, "WeekDay" + i) is TextBlock text ? text.Text : "").ToArray() : null,
            };
        }

        private static string Called(FrameworkElement one) => FrameworkElementAutomationPeer.CreatePeerForElement(one)?.GetName() ?? "";
        private static string Label(FrameworkElement one) => one is CalendarViewDayItem day ? Day(day.Date).ToString() : Called(one);

        private double[] Place(FrameworkElement one)
        {
            var at = one.TransformToVisual(View).TransformBounds(new Windows.Foundation.Rect(0, 0, one.ActualWidth, one.ActualHeight));
            return new[] { Math.Round(at.X, 2), Math.Round(at.Y, 2), Math.Round(at.Width, 2), Math.Round(at.Height, 2) };
        }

        /// <summary>The items of which at least a pixel is in the view, in the order of reading.</summary>
        public List<FrameworkElement> Seen()
        {
            var window = Place(Part(Mode + "ViewScrollViewer"));
            var panel = Part(Mode + "ViewPanel");
            var found = new List<(double[] At, FrameworkElement One)>();
            for (int i = 0; i < VisualTreeHelper.GetChildrenCount(panel); i++)
                if (VisualTreeHelper.GetChild(panel, i) is FrameworkElement one && one.ActualWidth > 0)
                {
                    var at = Place(one);
                    if (at[1] + at[3] > window[1] + 1 && at[1] < window[1] + window[3] - 1) found.Add((at, one));
                }
            bool mirrored = View.FlowDirection == FlowDirection.RightToLeft;
            return found.OrderBy(one => Math.Round(one.At[1])).ThenBy(one => mirrored ? -one.At[0] : one.At[0]).Select(one => one.One).ToList();
        }

        public FrameworkElement Item(string label) => Seen().FirstOrDefault(one => Label(one) == label) ?? throw new InvalidOperationException($"{Name}: no {label} is seen");

        public Task Press(FrameworkElement on) => Press(on, on.ActualWidth / 2, on.ActualHeight / 2);

        public async Task Press(FrameworkElement on, double x, double y)
        {
            Script.MouseButton(_window, on, x, y, true);
            await Task.Delay(40);
            Input();
            Script.MouseButton(_window, on, x, y, false);
        }

        public Task Key(VirtualKey key, bool ctrl = false, bool shift = false)
        {
            Input();
            Script.SendKeyChord(WindowNative.GetWindowHandle(_window), (ushort)key, ctrl, "calendar_key", shift);
            return Task.CompletedTask;
        }

        public async Task Wheel(int count, int delta, int apart = 60)
        {
            var scroll = Part(Mode + "ViewScrollViewer");
            Script.MoveMouse(_window, scroll, 100, 100);
            await Task.Delay(150);
            for (int i = 0; i < count; i++)
            {
                Input();
                Script.SendWheel(_window, scroll, delta, false);
                if (i + 1 < count) await Task.Delay(apart);
            }
        }

        public async Task Drag(double dy, int steps)
        {
            var scroll = Part(Mode + "ViewScrollViewer");
            double x = scroll.ActualWidth / 2, y = scroll.ActualHeight / 2 - dy * steps / 2;
            Input();
            Script.Contact(_window, scroll, x, y, Script.Finger.Down, false);
            for (int i = 0; i < steps; i++)
            {
                await Task.Delay(10);
                y += dy;
                Input();
                Script.Contact(_window, scroll, x, y, Script.Finger.Move, false);
            }
            Input();
            Script.Contact(_window, scroll, x, y, Script.Finger.Up, false);
        }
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

    public static async Task RunAsync(Window window, Grid canvas, string folder, int part)
    {
        var runs = new List<object>();
        double scale = canvas.XamlRoot.RasterizationScale;
        void Save() => File.WriteAllText(Path.Combine(folder, "calendar-trace.json"), JsonSerializer.Serialize(new { scale, runs }));

        async Task With(string name, Action<CalendarView> set, DateTimeOffset shown, Func<Run, Task> script)
        {
            var view = new CalendarView
            {
                Language = "en-US", MinDate = Date(2000, 1, 1), MaxDate = Date(2030, 12, 31), IsTodayHighlighted = false, FirstDayOfWeek = Windows.Globalization.DayOfWeek.Sunday,
                HorizontalAlignment = HorizontalAlignment.Left, VerticalAlignment = VerticalAlignment.Top, Margin = new Thickness(40),
            };
            set(view);
            canvas.Children.Add(view);
            await Task.Delay(350);
            view.SetDisplayDate(shown);
            await Task.Delay(250);
            var run = new Run(window, view) { Name = name };
            try
            {
                await run.Step("shown", () => Task.CompletedTask, true);
                await script(run);
            }
            finally
            {
                runs.Add(new
                {
                    name, language = view.Language, calendar = view.CalendarIdentifier, weeks = view.NumberOfWeeksInView, first_day = (int)view.FirstDayOfWeek, least = Day(view.MinDate), most = Day(view.MaxDate),
                    shown = Day(shown), selection = view.SelectionMode.ToString(), mirrored = view.FlowDirection == FlowDirection.RightToLeft, width = view.Width is double.NaN ? 0 : view.Width, height = view.Height is double.NaN ? 0 : view.Height, steps = run.Steps,
                });
                Save();
                canvas.Children.Remove(view);
                Script.MoveMouse(window, canvas, 8, 8);
                await Task.Delay(100);
            }
        }

        async Task Enter(Run run, string mode)
        {
            if (mode == "Month") return;
            run.View.DisplayMode = mode == "Year" ? CalendarViewDisplayMode.Year : CalendarViewDisplayMode.Decade;
            await Task.Delay(900);
        }

        if (part == 1) // scrolling in each zoom, in the middle and at both ends
        {
            foreach (string mode in Views)
                await With("scroll " + mode, _ => { }, Date(2016, 5, 20), async run =>
                {
                    await Enter(run, mode);
                    await run.Step("entered", () => Task.CompletedTask, true);
                    await run.Step("next", () => run.Press(run.Part("NextButton")), true);
                    await run.Step("next", () => run.Press(run.Part("NextButton")));
                    await run.Step("next next", async () => { await run.Press(run.Part("NextButton")); await Task.Delay(100); await run.Press(run.Part("NextButton")); });
                    await run.Step("previous", () => run.Press(run.Part("PreviousButton")));
                    await run.Step("wheel -120", () => run.Wheel(1, -120), true);
                    await run.Step("next", () => run.Press(run.Part("NextButton")));
                    await run.Step("wheel 120", () => run.Wheel(1, 120));
                    await run.Step("previous", () => run.Press(run.Part("PreviousButton")));
                    await run.Step("wheel -30", () => run.Wheel(1, -30), true);
                    await run.Step("wheel -120 x3", () => run.Wheel(3, -120));
                    await run.Step("drag -4 x20", () => run.Drag(-4, 20), true);
                    await run.Step("drag 3 x10", () => run.Drag(3, 10));
                    await run.Step("drag -10 x12", () => run.Drag(-10, 12));
                    await run.Step("drag 10 x12", () => run.Drag(10, 12));
                });
            foreach (string mode in Views)
                await With("ends " + mode, view => { view.MinDate = Date(2009, 11, 10); view.MaxDate = Date(2030, 3, 20); }, Date(2009, 12, 1), async run =>
                {
                    await Enter(run, mode);
                    await run.Step("entered", () => Task.CompletedTask, true);
                    foreach (string arrow in new[] { "PreviousButton", "NextButton" })
                        for (int i = 0; i < 3 && ((Button)run.Part(arrow)).IsEnabled; i++)
                            await run.Step(arrow == "NextButton" ? "next" : "previous", () => run.Press(run.Part(arrow)), true);
                    await run.Step("set shown 2030-02-10", () => { run.View.SetDisplayDate(Date(2030, 2, 10)); return Task.CompletedTask; }, true);
                    for (int i = 0; i < 3 && ((Button)run.Part("NextButton")).IsEnabled; i++) await run.Step("next", () => run.Press(run.Part("NextButton")), true);
                });
            foreach (int weeks in new[] { 2, 4, 5, 8 })
                await With("weeks " + weeks, view => view.NumberOfWeeksInView = weeks, Date(2016, 5, 20), async run =>
                {
                    await run.Step("next", () => run.Press(run.Part("NextButton")), true);
                    await run.Step("previous", () => run.Press(run.Part("PreviousButton")), true);
                    await run.Step("previous", () => run.Press(run.Part("PreviousButton")));
                    await run.Step("wheel -120", () => run.Wheel(1, -120), true);
                    await run.Step("next", () => run.Press(run.Part("NextButton")), true);
                });
        }
        else if (part == 2) // the zooms, by the clock
        {
            await With("zoom", _ => { }, Date(2016, 5, 20), async run =>
            {
                await run.Step("header", () => run.Press(run.Part("HeaderButton")), true);
                await run.Step("header", () => run.Press(run.Part("HeaderButton")), true);
                await run.Step("choose 2023", () => run.Press(run.Item("2023")), true);
                await run.Step("choose February", () => run.Press(run.Item("February")), true);
                await run.Step("next", () => run.Press(run.Part("NextButton")));
                await run.Step("header", () => run.Press(run.Part("HeaderButton")), true);
                await run.Step("next", () => run.Press(run.Part("NextButton")), true);
                await run.Step("header", () => run.Press(run.Part("HeaderButton")), true);
                await run.Step("choose 2020", () => run.Press(run.Item("2020")), true);
                await run.Step("choose December", () => run.Press(run.Item("December")), true);
            });
            foreach (var (name, year, month, day) in new[] { ("31 January", 2023, 1, 31), ("29 February", 2024, 2, 29), ("31 December", 2029, 12, 31), ("1 January", 2000, 1, 1) })
                await With("keys from " + name, _ => { }, Date(year, month, day), async run =>
                {
                    await run.Step("set focus", () => { ((Control)run.Item(Day(Date(year, month, day)).ToString())).Focus(FocusState.Keyboard); return Task.CompletedTask; });
                    foreach (var (act, key, ctrl) in new[] { ("Ctrl-Up", VirtualKey.Up, true), ("Right", VirtualKey.Right, false), ("Ctrl-Down", VirtualKey.Down, true), ("Ctrl-Up", VirtualKey.Up, true), ("Ctrl-Up", VirtualKey.Up, true),
                                                             ("Ctrl-Up", VirtualKey.Up, true), ("Right", VirtualKey.Right, false), ("Enter", VirtualKey.Enter, false), ("Left", VirtualKey.Left, false), ("Space", VirtualKey.Space, false), ("Ctrl-Down", VirtualKey.Down, true) })
                        await run.Step(act, () => run.Key(key, ctrl));
                });
            await With("zoom between limits", view => { view.MinDate = Date(2009, 11, 10); view.MaxDate = Date(2010, 3, 20); }, Date(2010, 1, 15), async run =>
            {
                await run.Step("header", () => run.Press(run.Part("HeaderButton")), true);
                await run.Step("header", () => run.Press(run.Part("HeaderButton")), true);
                await run.Step("choose 2009", () => run.Press(run.Item("2009")), true);
                await run.Step("choose November", () => run.Press(run.Item("November")), true);
            });
        }
        else if (part == 3) // the keys: each goes on from where the one before it stopped
        {
            var plain = new[] { VirtualKey.Right, VirtualKey.Right, VirtualKey.Left, VirtualKey.Left, VirtualKey.Left, VirtualKey.Down, VirtualKey.Down, VirtualKey.Up, VirtualKey.PageDown, VirtualKey.PageDown, VirtualKey.PageUp,
                                VirtualKey.Home, VirtualKey.Left, VirtualKey.End, VirtualKey.Right, VirtualKey.Up, VirtualKey.Up, VirtualKey.Up, VirtualKey.Up, VirtualKey.Up, VirtualKey.End, VirtualKey.Down, VirtualKey.PageUp };
            foreach (bool mirrored in new[] { false, true })
                foreach (string mode in Views)
                    await With($"keys {mode}{(mirrored ? " mirrored" : "")}", view => view.FlowDirection = mirrored ? FlowDirection.RightToLeft : FlowDirection.LeftToRight, Date(2016, 5, 31), async run =>
                    {
                        await run.Step("set focus", () => { ((Control)run.Item(Day(Date(2016, 5, 31)).ToString())).Focus(FocusState.Keyboard); return Task.CompletedTask; }, mirrored);
                        for (int i = 0; i < Array.IndexOf(Views, mode); i++) await run.Step("Ctrl-Up", () => run.Key(VirtualKey.Up, true), true);
                        foreach (var key in plain.Take(mirrored ? 14 : plain.Length)) await run.Step(key.ToString(), () => run.Key(key));
                    });
            await With("keys at the ends", view => { view.MinDate = Date(2009, 11, 10); view.MaxDate = Date(2010, 3, 20); }, Date(2009, 11, 12), async run =>
            {
                await run.Step("set focus", () => { ((Control)run.Item(Day(Date(2009, 11, 12)).ToString())).Focus(FocusState.Keyboard); return Task.CompletedTask; });
                foreach (var key in new[] { VirtualKey.Up, VirtualKey.PageUp, VirtualKey.Left, VirtualKey.PageUp, VirtualKey.PageDown, VirtualKey.PageDown, VirtualKey.PageDown, VirtualKey.PageDown, VirtualKey.PageDown, VirtualKey.Down, VirtualKey.Right, VirtualKey.End, VirtualKey.Home })
                    await run.Step(key.ToString(), () => run.Key(key));
            });
            await With("tab", _ => { }, Date(2016, 5, 20), async run =>
            {
                await run.Step("set focus", () => { ((Control)run.Part("HeaderButton")).Focus(FocusState.Keyboard); return Task.CompletedTask; });
                for (int i = 0; i < 3; i++) await run.Step("Tab", () => run.Key(VirtualKey.Tab));
                await run.Step("Shift-Tab", () => run.Key(VirtualKey.Tab, false, true));
            });
        }
        else if (part == 5) // throws of a finger: how far each speed goes, how near a month has to be to draw one, and beyond the ends
        {
            foreach (string mode in Views.Take(2))
                await With("throws " + mode, _ => { }, Date(2016, 5, 20), async run =>
                {
                    await Enter(run, mode);
                    foreach (int speed in new[] { 5, 6, 7, 8, 9, 12, 15, 20 })
                        foreach (int way in new[] { 1, -1 })
                            await run.Step($"drag {way * speed} x10", () => run.Drag(way * speed, 10));
                    for (int steps = 6; steps < 16; steps++) await run.Step($"drag 8 x{steps}", () => run.Drag(8, steps));
                    for (int steps = 6; steps < 16; steps++) await run.Step($"drag -8 x{steps}", () => run.Drag(-8, steps));
                });
            await With("beyond the ends", view => { view.MinDate = Date(2009, 11, 10); view.MaxDate = Date(2010, 3, 20); }, Date(2009, 11, 12), async run =>
            {
                foreach (int speed in new[] { 4, 10, 20 }) await run.Step($"drag {speed} x12", () => run.Drag(speed, 12), true);
                await run.Step("wheel 120", () => run.Wheel(1, 120));
                await run.Step("wheel -120 x8", () => run.Wheel(8, -120, 30));
                await run.Step("wheel -120 x8", () => run.Wheel(8, -120, 30), true);
                foreach (int speed in new[] { 4, 10, 20 }) await run.Step($"drag {-speed} x12", () => run.Drag(-speed, 12), true);
                await run.Step("wheel 120 x3", () => run.Wheel(3, 120));
                await run.Step("wheel turned", async () => { await run.Wheel(1, 120); await Task.Delay(60); await run.Wheel(1, -120); });
            });
        }
        else // choices, and where everything stands
        {
            string One(int month, int day) => Day(Date(2016, month, day)).ToString();
            foreach (var selection in new[] { CalendarViewSelectionMode.None, CalendarViewSelectionMode.Single, CalendarViewSelectionMode.Multiple })
                await With("choose " + selection, view => view.SelectionMode = selection, Date(2016, 5, 20), async run =>
                {
                    foreach (var (month, day) in new[] { (5, 3), (5, 12), (5, 12), (5, 20), (6, 4), (5, 25) }) await run.Step($"choose {One(month, day)}", () => run.Press(run.Item(One(month, day))));
                    await run.Step("Right", () => run.Key(VirtualKey.Right));
                    await run.Step("Space", () => run.Key(VirtualKey.Space));
                    await run.Step("Enter", () => run.Key(VirtualKey.Enter));
                    await run.Step("Shift-Right", () => run.Key(VirtualKey.Right, false, true));
                    await run.Step("Space", () => run.Key(VirtualKey.Space));
                });
            foreach (var (name, set) in new (string, Action<CalendarView>)[]
            {
                ("weeks 2", view => view.NumberOfWeeksInView = 2), ("weeks 3", view => view.NumberOfWeeksInView = 3), ("weeks 7", view => view.NumberOfWeeksInView = 7), ("weeks 8", view => view.NumberOfWeeksInView = 8),
                ("Monday", view => view.FirstDayOfWeek = Windows.Globalization.DayOfWeek.Monday), ("large", view => { view.Width = 500; view.Height = 520; }), ("small", view => { view.Width = 180; view.Height = 200; }),
                ("wide", view => view.Width = 420), ("labels", view => view.IsGroupLabelVisible = true), ("German", view => view.Language = "de-DE"), ("Arabic", view => { view.Language = "ar-SA"; view.FlowDirection = FlowDirection.RightToLeft; }),
                ("Japanese", view => { view.Language = "ja-JP"; view.CalendarIdentifier = "JapaneseCalendar"; }), ("Hebrew", view => { view.Language = "he-IL"; view.CalendarIdentifier = "HebrewCalendar"; view.FlowDirection = FlowDirection.RightToLeft; }),
                ("Thai", view => { view.Language = "th-TH"; view.CalendarIdentifier = "ThaiCalendar"; }),
            })
                await With("place " + name, set, Date(2016, 5, 20), async run =>
                {
                    foreach (string mode in Views.Skip(1))
                    {
                        await Enter(run, mode);
                        await run.Step("entered " + mode, () => Task.CompletedTask, true);
                    }
                }); // not the Chinese lunar calendar, with which WinUI ends the program, whatever the limits are
            // Limits that are turned round after this end the program itself, in the next layout.
            await With("choose by the program", view => view.SelectionMode = CalendarViewSelectionMode.Multiple, Date(2016, 5, 20), async run =>
            {
                var view = run.View;
                Task Set(string what, Action act) => run.Step("set " + what, () => { act(); return Task.CompletedTask; });
                CalendarViewDayItem Cell(int day) => (CalendarViewDayItem)run.Item(One(5, day));
                foreach (int day in new[] { 9, 4, 17 }) await Set("add " + One(5, day), () => view.SelectedDates.Add(Date(2016, 5, day)));
                await Set("add " + One(5, 4), () => view.SelectedDates.Add(Date(2016, 5, 4)));
                await Set("block " + One(5, 9), () => Cell(9).IsBlackout = true);
                await Set("add " + One(5, 9), () => view.SelectedDates.Add(Date(2016, 5, 9)));
                await run.Step("choose " + One(5, 9), () => run.Press(Cell(9)));
                await run.Step("Right", () => run.Key(VirtualKey.Right));
                await Set("limits " + One(5, 10) + " " + One(8, 1), () => { view.MinDate = Date(2016, 5, 10); view.MaxDate = Date(2016, 8, 1); });
                foreach (int day in new[] { 12, 11, 25 }) await Set("add " + One(5, day), () => view.SelectedDates.Add(Date(2016, 5, day)));
                await Set("selection Single", () => view.SelectionMode = CalendarViewSelectionMode.Single);
                await Set("add " + One(5, 26), () => view.SelectedDates.Add(Date(2016, 5, 26)));
                await Set("selection None", () => view.SelectionMode = CalendarViewSelectionMode.None);
            });
        }
        Save();
    }
}
