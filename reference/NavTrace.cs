using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Runtime.InteropServices;
using System.Text.Json;
using System.Threading.Tasks;
using Microsoft.UI.Xaml;
using Microsoft.UI.Xaml.Automation.Peers;
using Microsoft.UI.Xaml.Automation.Provider;
using Microsoft.UI.Xaml.Controls;
using Microsoft.UI.Xaml.Input;
using Microsoft.UI.Xaml.Media;
using Microsoft.UI.Xaml.Shapes;
using Windows.System;
using WinRT.Interop;

namespace Reference;

/// <summary>Where each part of a NavigationView stands and what it tells after each input: its modes by width, its panes, its lists, keys,
/// a mouse and a finger, the items that do not fit at the top, and how its marks and panes move. A step holds what changed since the one
/// before it.</summary>
public static class NavTrace
{
    private static readonly FontFamily Selawik = new("ms-appx:///fonts/selawk.ttf#Selawik");

    // The parts of the template that a place is written of.
    private static readonly HashSet<string> Named =
    [
        "NavigationViewBackButton", "NavigationViewCloseButton", "TogglePaneButton", "PaneTitleTextBlock", "PaneTitleHolder", "TopNavArea", "TopNavGrid",
        "TopNavMenuItemsHost", "TopNavOverflowButton", "TopFooterMenuItemsHost", "TopNavContentOverlayAreaGrid", "PaneRoot", "PaneContentGrid", "PaneHeaderContentBorder", "AutoSuggestArea",
        "PaneAutoSuggestBoxPresenter", "PaneAutoSuggestButton", "TopPaneAutoSuggestBoxPresenter", "PaneCustomContentBorder", "PaneCustomContentOnTopPane", "ItemsContainerGrid", "MenuItemsScrollViewer",
        "FooterItemsScrollViewer", "FooterContentBorder", "PaneFooterOnTopPane", "ContentGrid", "HeaderContent", "ContentRoot", "LightDismissLayer", "FlyoutRootGrid", "FlyoutContentGrid", "Page", "ShadowCaster",
    ];

    private static IEnumerable<DependencyObject> All(DependencyObject from)
    {
        for (int n = 0; n < VisualTreeHelper.GetChildrenCount(from); n++)
        {
            var child = VisualTreeHelper.GetChild(from, n);
            yield return child;
            foreach (var deeper in All(child)) yield return deeper;
        }
    }

    [DllImport("user32.dll")] private static extern IntPtr GetDC(IntPtr hwnd);
    [DllImport("user32.dll")] private static extern int ReleaseDC(IntPtr hwnd, IntPtr dc);
    [DllImport("user32.dll")] private static extern bool ClientToScreen(IntPtr hwnd, ref ScreenPoint at);
    [DllImport("gdi32.dll")] private static extern bool BitBlt(IntPtr target, int x, int y, int width, int height, IntPtr source, int sx, int sy, uint mode);
    [DllImport("gdi32.dll")] private static extern IntPtr CreateCompatibleDC(IntPtr dc);
    [DllImport("gdi32.dll")] private static extern bool DeleteDC(IntPtr dc);
    [DllImport("gdi32.dll")] private static extern IntPtr CreateDIBSection(IntPtr dc, ref Header info, uint usage, out IntPtr bits, IntPtr section, uint offset);
    [DllImport("gdi32.dll")] private static extern IntPtr SelectObject(IntPtr dc, IntPtr obj);
    [DllImport("gdi32.dll")] private static extern bool DeleteObject(IntPtr obj);
    [DllImport("gdi32.dll")] private static extern bool GdiFlush();
    [StructLayout(LayoutKind.Sequential)] private struct ScreenPoint { public int X, Y; }
    [StructLayout(LayoutKind.Sequential)] private struct Header { public uint size; public int width, height; public ushort planes, bits; public uint compression, image; public int xppm, yppm; public uint used, important; }

    /// <summary>One line of the screen, one pixel wide or high, over and over for so many milliseconds: each picture that differs from the
    /// one before it, with its time, in runs of one color.</summary>
    private static List<object> Film(int x, int y, int width, int height, int milliseconds, System.Threading.ManualResetEventSlim begun)
    {
        var frames = new List<object>();
        var info = new Header { size = (uint)Marshal.SizeOf<Header>(), width = width, height = -height, planes = 1, bits = 32 };
        var dc = CreateCompatibleDC(IntPtr.Zero);
        var bitmap = CreateDIBSection(dc, ref info, 0, out var bits, IntPtr.Zero, 0);
        var old = SelectObject(dc, bitmap);
        int[] now = new int[width * height], last = new int[width * height];
        var clock = System.Diagnostics.Stopwatch.StartNew();
        begun.Set();
        while (clock.ElapsedMilliseconds < milliseconds)
        {
            var screen = GetDC(IntPtr.Zero);
            BitBlt(dc, 0, 0, width, height, screen, x, y, 0xCC0020);
            GdiFlush();
            ReleaseDC(IntPtr.Zero, screen);
            double at = Math.Round(clock.Elapsed.TotalMilliseconds, 1);
            Marshal.Copy(bits, now, 0, now.Length);
            if (frames.Count == 0 || !now.AsSpan().SequenceEqual(last))
            {
                var runs = new List<object>();
                for (int n = 0; n < now.Length;)
                {
                    int to = n;
                    while (to < now.Length && now[to] == now[n]) to++;
                    runs.Add(new object[] { to - n, (now[n] & 0xffffff).ToString("x6") });
                    n = to;
                }
                frames.Add(new { ms = at, runs });
                (now, last) = (last, now);
            }
            System.Threading.Thread.Sleep(1);
        }
        SelectObject(dc, old); DeleteObject(bitmap); DeleteDC(dc);
        return frames;
    }

    public static async Task RunAsync(Window window, Grid canvas, string folder, int part)
    {
        if (Environment.GetEnvironmentVariable("IMPOSSIBLE_DISPLAY") != "vm" && Environment.GetEnvironmentVariable("GITHUB_ACTIONS") != "true")
            throw new InvalidOperationException("the navigation trace takes the keyboard and runs only in a machine of its own");
        var hwnd = WindowNative.GetWindowHandle(window);
        var cases = new List<object>();
        var failed = new List<string>();
        var steps = new List<object>();
        var events = new List<string>();
        var before = new Dictionary<string, string>();
        NavigationView nav = null!;
        Button other = null!;
        int group = 1;
        void Save() => File.WriteAllText(System.IO.Path.Combine(folder, "nav-trace.json"), JsonSerializer.Serialize(new { cases, failed }));

        static string R(double v) => Math.Round(v, 2).ToString("0.##", CultureInfo.InvariantCulture);
        string Place(FrameworkElement one)
        {
            var box = one.TransformToVisual(nav).TransformBounds(new Windows.Foundation.Rect(0, 0, one.ActualWidth, one.ActualHeight));
            return $"{R(box.X)} {R(box.Y)} {R(box.Width)} {R(box.Height)}";
        }
        static bool Seen(DependencyObject one)
        {
            for (DependencyObject? at = one; at != null; at = VisualTreeHelper.GetParent(at)) if (at is UIElement { Visibility: Visibility.Collapsed }) return false;
            return true;
        }
        static string Id(object? item) => item switch { null => "none", FrameworkElement { Name.Length: > 0 } one => one.Name, ContentControl { Content: string text } => text, _ => item.ToString() ?? "?" };
        IEnumerable<DependencyObject> Everything() => All(nav).Concat(VisualTreeHelper.GetOpenPopupsForXamlRoot(nav.XamlRoot).Where(p => p.Child != null).SelectMany(p => All(p.Child).Prepend(p.Child)));
        string Focused()
        {
            if (FocusManager.GetFocusedElement(nav.XamlRoot) is not FrameworkElement at) return "none";
            return at.Name.Length > 0 ? at.Name : at.GetType().Name;
        }
        Dictionary<string, string> Look()
        {
            var look = new Dictionary<string, string>
            {
                ["mode"] = nav.DisplayMode.ToString(), ["open"] = nav.IsPaneOpen ? "yes" : "no", ["selected"] = Id(nav.SelectedItem), ["focus"] = Focused(), ["size"] = $"{R(nav.ActualWidth)} {R(nav.ActualHeight)}",
            };
            foreach (var one in Everything().OfType<FrameworkElement>())
            {
                if (one is NavigationViewItemBase item)
                {
                    string id = Id(item);
                    if (!Seen(item) || item.ActualHeight == 0) { look.TryAdd(id, "away"); continue; }
                    var text = new List<string> { Place(item) };
                    if (item is NavigationViewItem full)
                    {
                        if (full.IsSelected) text.Add("selected");
                        if (full.IsChildSelected) text.Add("child-selected");
                        if (full.IsExpanded) text.Add("expanded");
                    }
                    look[id] = string.Join(" ", text);
                    var presenter = All(item).OfType<Microsoft.UI.Xaml.Controls.Primitives.NavigationViewItemPresenter>().FirstOrDefault();
                    foreach (var inner in All((DependencyObject?)presenter ?? item).OfType<FrameworkElement>())
                    {
                        if (inner.Name is not ("LayoutRoot" or "IconBox" or "ContentPresenter" or "InfoBadgePresenter" or "ExpandCollapseChevron" or "ExpandCollapseChevronIcon" or "SelectionIndicator" or "HeaderText" or "SeparatorLine")) continue;
                        if (!Seen(inner) || inner.ActualWidth * inner.ActualHeight == 0) continue;
                        look[$"{id}.{inner.Name}"] = Place(inner) + (inner.Opacity == 1 ? "" : $" opacity {R(inner.Opacity)}");
                    }
                }
                else if (Named.Contains(one.Name) && Seen(one) && one.ActualWidth > 0 && one.ActualHeight > 0) look.TryAdd(one.Name, Place(one) + (one.Opacity == 1 ? "" : $" opacity {R(one.Opacity)}"));  // an item in a flyout has a ContentGrid too
            }
            return look;
        }
        void Note(string what, object? more = null)
        {
            var now = Look();
            var changed = now.Where(p => !before.TryGetValue(p.Key, out var was) || was != p.Value).ToDictionary(p => p.Key, p => (string?)p.Value);
            foreach (string gone in before.Keys.Where(k => !now.ContainsKey(k))) changed[gone] = null;
            before = now;
            steps.Add(new { what, events = events.ToArray(), changed, more });
            events.Clear();
        }
        async Task Do(string what, Action act, int wait = 750) { act(); await Task.Delay(wait); Note(what); }
        async Task Press(VirtualKey key, bool ctrl = false, bool shift = false, bool alt = false, int wait = 450)
        {
            Script.SendKeyChord(hwnd, (ushort)key, ctrl, "navigation", shift, false, alt);
            await Task.Delay(wait);
            Note($"{(ctrl ? "Ctrl+" : "")}{(shift ? "Shift+" : "")}{(alt ? "Alt+" : "")}{key}");
        }
        T Part<T>(string name) where T : FrameworkElement => Everything().OfType<T>().First(one => one.Name == name && Seen(one) && one.ActualHeight > 0);
        async Task Click(string name, double x = 20, double y = 18, int wait = 750)
        {
            var on = Part<FrameworkElement>(name);
            Script.MoveMouse(window, on, x, y); await Task.Delay(80);
            Script.MouseButton(window, on, x, y, true); await Task.Delay(60); Script.MouseButton(window, on, x, y, false);
            await Task.Delay(wait);
            Note($"click {name} {R(x)} {R(y)}");
        }
        async Task Touch(string name, double x = 20, double y = 18)
        {
            var on = Part<FrameworkElement>(name);
            Script.Contact(window, on, x, y, Script.Finger.Down, false); await Task.Delay(80); Script.Contact(window, on, x, y, Script.Finger.Up, false);
            await Task.Delay(750);
            Note($"touch {name} {R(x)} {R(y)}");
        }
        NavigationViewItem Item(string name, string text, string? glyph = null, params NavigationViewItem[] children)
        {
            var item = new NavigationViewItem { Name = name, Content = text, FontFamily = Selawik };
            if (glyph != null) item.Icon = new FontIcon { Glyph = glyph, FontFamily = Selawik };
            foreach (var child in children) item.MenuItems.Add(child);
            return item;
        }
        static IEnumerable<NavigationViewItem> Within(IEnumerable<object> items) => items.OfType<NavigationViewItem>().SelectMany(one => Within(one.MenuItems).Prepend(one));
        NavigationViewItem Get(string name) => Within(nav.MenuItems.Concat(nav.FooterMenuItems)).First(one => one.Name == name);  // also one that is not shown
        void Fill(NavigationView to)
        {
            var home = Item("Home", "Home", "H");
            var mail = Item("Mail", "Mail", "M", Item("Inbox", "Inbox", "I"), Item("Sent", "Sent", null, Item("Archive", "Archive", "A"), Item("Older", "Older mail")));
            mail.InfoBadge = new InfoBadge { Value = 5 };
            var off = Item("Off", "Not now", "N"); off.IsEnabled = false;
            foreach (object one in new object[] { home, new NavigationViewItemHeader { Name = "Group", Content = "Places", FontFamily = Selawik }, mail, new NavigationViewItemSeparator { Name = "Line" }, off, Item("Plain", "Without a picture") }) to.MenuItems.Add(one);
            to.FooterMenuItems.Add(Item("Help", "Help", "?"));
        }
        async Task Case(string name, Action<NavigationView> set, Func<Task> act, double width = 700, double height = 560, bool fill = true)
        {
            if (group != part) return;
            steps = new List<object>();
            before = new Dictionary<string, string>();
            nav = new NavigationView { FontFamily = Selawik, Width = width, Height = height, HorizontalAlignment = HorizontalAlignment.Left, VerticalAlignment = VerticalAlignment.Top, IsTitleBarAutoPaddingEnabled = false,
                Content = new Border { Name = "Page", Child = new Button { Name = "Inside", Content = "Inside", FontFamily = Selawik } } };
            other = new Button { Name = "Other", Content = "Other", HorizontalAlignment = HorizontalAlignment.Left, VerticalAlignment = VerticalAlignment.Bottom };
            object? more = null;
            try
            {
                if (fill) Fill(nav);
                set(nav);
                nav.SelectionChanged += (_, e) => events.Add($"SelectionChanged {(e.IsSettingsSelected ? "settings" : Id(e.SelectedItemContainer))} {(e.RecommendedNavigationTransitionInfo is Microsoft.UI.Xaml.Media.Animation.SlideNavigationTransitionInfo s ? s.Effect.ToString() : e.RecommendedNavigationTransitionInfo?.GetType().Name ?? "none")}");
                nav.ItemInvoked += (_, e) => events.Add($"ItemInvoked {(e.IsSettingsInvoked ? "settings" : Id(e.InvokedItemContainer))} {(e.RecommendedNavigationTransitionInfo is Microsoft.UI.Xaml.Media.Animation.SlideNavigationTransitionInfo s ? s.Effect.ToString() : e.RecommendedNavigationTransitionInfo?.GetType().Name ?? "none")}");
                nav.Expanding += (_, e) => events.Add($"Expanding {Id(e.ExpandingItemContainer)}");
                nav.Collapsed += (_, e) => events.Add($"Collapsed {Id(e.CollapsedItemContainer)}");
                nav.PaneOpening += (_, _) => events.Add("PaneOpening");
                nav.PaneOpened += (_, _) => events.Add("PaneOpened");
                nav.PaneClosing += (_, _) => events.Add("PaneClosing");
                nav.PaneClosed += (_, _) => events.Add("PaneClosed");
                nav.DisplayModeChanged += (_, e) => events.Add($"DisplayModeChanged {e.DisplayMode}");
                nav.BackRequested += (_, _) => events.Add("BackRequested");
                canvas.Children.Add(nav); canvas.Children.Add(other);
                await Task.Delay(700);
                foreach (var button in Everything().OfType<Button>()) button.FontFamily = button.Name is "Inside" or "Other" ? Selawik : button.FontFamily;
                Note("start");
                await act();
            }
            catch (Exception wrong) { failed.Add($"{name}: {wrong.GetType().Name}: {wrong.Message}"); }
            cases.Add(new { name, steps, more });
            canvas.Children.Remove(nav); canvas.Children.Remove(other);
            Save();
            await Task.Delay(150);
        }
        void Rich(NavigationView n)
        {
            n.Header = "Page title"; n.PaneTitle = "Files"; n.IsBackButtonVisible = NavigationViewBackButtonVisible.Visible; n.IsBackEnabled = true;
            n.AutoSuggestBox = new AutoSuggestBox { Name = "Search", PlaceholderText = "Search", QueryIcon = new SymbolIcon(Symbol.Find), FontFamily = Selawik };
            n.PaneCustomContent = new Border { Name = "Custom", Width = 60, Height = 24 }; n.PaneFooter = new Border { Name = "Foot", Width = 80, Height = 30 };
        }

        // 1. Where everything stands, in each mode, with the pane open and closed.
        foreach (var mode in new[] { NavigationViewPaneDisplayMode.Left, NavigationViewPaneDisplayMode.LeftCompact, NavigationViewPaneDisplayMode.LeftMinimal, NavigationViewPaneDisplayMode.Top })
            foreach (bool rich in new[] { false, true })
                await Case($"places {mode}{(rich ? " rich" : "")}", n => { n.PaneDisplayMode = mode; if (rich) Rich(n); }, async () =>
                {
                    if (mode != NavigationViewPaneDisplayMode.Top)
                    {
                        await Do("toggle", () => nav.IsPaneOpen = !nav.IsPaneOpen); await Do("toggle", () => nav.IsPaneOpen = !nav.IsPaneOpen);
                        if (!nav.IsPaneOpen) await Do("toggle", () => nav.IsPaneOpen = true);
                    }
                    await Do("select Home", () => nav.SelectedItem = Get("Home"));
                    await Do("expand Mail", () => Get("Mail").IsExpanded = true);
                    if (mode != NavigationViewPaneDisplayMode.Top)
                    {
                        await Do("expand Sent", () => Get("Sent").IsExpanded = true); await Do("select Archive", () => nav.SelectedItem = Get("Archive")); await Do("collapse Sent", () => Get("Sent").IsExpanded = false);
                        await Do("height 330", () => nav.Height = 330); await Do("height 250", () => nav.Height = 250); await Do("height 560", () => nav.Height = 560);
                        await Do("toggle", () => nav.IsPaneOpen = false); await Do("toggle", () => nav.IsPaneOpen = true);
                    }
                    await Do("collapse Mail", () => Get("Mail").IsExpanded = false);
                    await Do("no settings", () => nav.IsSettingsVisible = false); await Do("no toggle button", () => nav.IsPaneToggleButtonVisible = false); await Do("not visible", () => nav.IsPaneVisible = false); await Do("visible", () => nav.IsPaneVisible = true);
                });

        group = 2;
        // 2. The modes by width, and what the pane does with them.
        double[] widths = [1200, 1008, 1007, 800, 641, 640, 500, 300, 640, 641, 1007, 1008, 1200];
        await Case("widths", _ => { }, async () => { foreach (double w in widths) await Do($"width {w}", () => nav.Width = w); }, 1200);
        await Case("widths rich", Rich, async () => { foreach (double w in widths) await Do($"width {w}", () => nav.Width = w); }, 300);
        await Case("widths opened", _ => { }, async () =>
        {
            await Do("open", () => nav.IsPaneOpen = true); await Do("width 700", () => nav.Width = 700); await Do("open", () => nav.IsPaneOpen = true); await Do("width 1100", () => nav.Width = 1100); await Do("close", () => nav.IsPaneOpen = false);
            await Do("width 1200", () => nav.Width = 1200); await Do("width 700", () => nav.Width = 700); await Do("width 1100", () => nav.Width = 1100); await Do("open", () => nav.IsPaneOpen = true); await Do("thresholds", () => { nav.CompactModeThresholdWidth = 1150; nav.ExpandedModeThresholdWidth = 1300; }); await Do("width 1101", () => nav.Width = 1101); await Do("width 1200", () => nav.Width = 1200); await Do("width 1300", () => nav.Width = 1300);
        }, 500);
        await Case("modes", _ => { }, async () =>
        {
            await Do("select Home", () => nav.SelectedItem = Get("Home"));
            foreach (var mode in new[] { NavigationViewPaneDisplayMode.LeftCompact, NavigationViewPaneDisplayMode.Left, NavigationViewPaneDisplayMode.LeftMinimal, NavigationViewPaneDisplayMode.Top, NavigationViewPaneDisplayMode.LeftCompact, NavigationViewPaneDisplayMode.Top, NavigationViewPaneDisplayMode.Left, NavigationViewPaneDisplayMode.Auto }) await Do(mode.ToString(), () => nav.PaneDisplayMode = mode);
            await Do("lengths", () => { nav.OpenPaneLength = 240; nav.CompactPaneLength = 60; }); await Do("open", () => nav.IsPaneOpen = true); await Do("header", () => nav.Header = "Title"); await Do("always", () => nav.AlwaysShowHeader = false); await Do("minimal", () => nav.PaneDisplayMode = NavigationViewPaneDisplayMode.LeftMinimal);
            await Do("back", () => nav.IsBackButtonVisible = NavigationViewBackButtonVisible.Visible); await Do("open", () => nav.IsPaneOpen = true);
        });

        group = 3;
        // 3. The keys.
        foreach (var mode in new[] { NavigationViewPaneDisplayMode.Left, NavigationViewPaneDisplayMode.LeftCompact, NavigationViewPaneDisplayMode.Top })
            await Case($"keys {mode}", n => { n.PaneDisplayMode = mode; Rich(n); }, async () =>
            {
                other.Focus(FocusState.Keyboard); await Task.Delay(80); Note("other");
                for (int n = 0; n < 11; n++) await Press(VirtualKey.Tab, wait: 150);
                for (int n = 0; n < 6; n++) await Press(VirtualKey.Tab, shift: true, wait: 150);
                await Do("select Mail", () => nav.SelectedItem = Get("Mail")); Get("Mail").Focus(FocusState.Keyboard); await Task.Delay(80); Note("Mail");
                foreach (var key in new[] { VirtualKey.Down, VirtualKey.Up, VirtualKey.Right, VirtualKey.Left, VirtualKey.Home, VirtualKey.End, VirtualKey.Up, VirtualKey.Down }) await Press(key);
                Get("Mail").Focus(FocusState.Keyboard); await Task.Delay(80); Note("Mail");
                foreach (var key in new[] { VirtualKey.Enter, VirtualKey.Down, VirtualKey.Down, VirtualKey.Down, VirtualKey.Up, VirtualKey.Space, VirtualKey.Down, VirtualKey.Enter, VirtualKey.End, VirtualKey.Home, VirtualKey.Escape }) await Press(key);
                Get("Home").Focus(FocusState.Keyboard); await Task.Delay(80); Note("Home");
                await Press(VirtualKey.Space, alt: false); await Press(VirtualKey.F6); await Press(VirtualKey.Left, alt: true); await Press(VirtualKey.PageDown); await Press(VirtualKey.GoBack);
            });
        group = 4;
        await Case("keys minimal", n => { n.PaneDisplayMode = NavigationViewPaneDisplayMode.LeftMinimal; Rich(n); }, async () =>
        {
            Part<Button>("TogglePaneButton").Focus(FocusState.Keyboard); await Task.Delay(80); Note("toggle button");
            await Press(VirtualKey.Space); foreach (var key in new[] { VirtualKey.Tab, VirtualKey.Tab, VirtualKey.Tab, VirtualKey.Down, VirtualKey.Down }) await Press(key);
            await Press(VirtualKey.Left, alt: true); await Press(VirtualKey.Enter); await Press(VirtualKey.Escape); await Do("open", () => nav.IsPaneOpen = true); Get("Home").Focus(FocusState.Keyboard); await Task.Delay(80); Note("Home"); await Press(VirtualKey.Enter);
        });
        await Case("keys in a top list", n => { n.PaneDisplayMode = NavigationViewPaneDisplayMode.Top; }, async () =>
        {
            await Do("width 260", () => nav.Width = 260); Part<Button>("TopNavOverflowButton").Focus(FocusState.Keyboard); await Task.Delay(80); Note("overflow");
            foreach (var key in new[] { VirtualKey.Enter, VirtualKey.Down, VirtualKey.Down, VirtualKey.Enter, VirtualKey.Down, VirtualKey.Enter }) await Press(key, wait: 700);
        });
        // 4. The mouse and the finger: what is told, and in which order.
        await Case("mouse Left", n => { n.PaneDisplayMode = NavigationViewPaneDisplayMode.Left; Rich(n); }, async () =>
        {
            await Click("Home"); await Click("Home"); await Click("Mail"); await Click("Mail", 290); await Click("Mail", 290); await Click("Sent", 60); await Click("Archive", 100); await Click("Mail", 290); await Click("Mail", 290); await Click("Off"); await Click("Group"); await Click("Help"); await Click("SettingsItem");
            await Click("NavigationViewBackButton"); await Click("TogglePaneButton"); await Click("TogglePaneButton"); await Touch("Home"); await Touch("Mail", 290);
        });
        group = 5;
        await Case("mouse LeftCompact", n => { n.PaneDisplayMode = NavigationViewPaneDisplayMode.LeftCompact; Rich(n); }, async () =>
        {
            await Click("Home"); await Click("Mail"); await Click("Sent", 60); await Click("Archive", 100); await Click("Mail"); await Click("Page", 300, 200); await Click("TogglePaneButton"); await Click("Mail"); await Click("Inbox", 60); await Click("TogglePaneButton"); await Click("Page", 400, 200); await Click("TogglePaneButton"); await Click("Home"); await Click("PaneAutoSuggestButton");
        });
        await Case("mouse Top", n => { n.PaneDisplayMode = NavigationViewPaneDisplayMode.Top; Rich(n); }, async () =>
        {
            await Click("Home"); await Click("Mail"); await Click("Sent", 60); await Click("Archive", 60); await Click("Mail"); await Click("Page", 300, 200); await Click("Help"); await Click("SettingsItem");
        }, 890);
        await Case("refused", n => n.PaneDisplayMode = NavigationViewPaneDisplayMode.LeftMinimal, async () =>
        {
            bool refuse = true;
            nav.PaneClosing += (_, e) => e.Cancel = refuse;
            await Click("TogglePaneButton"); await Click("Page", 500, 200); await Click("Home"); await Click("TogglePaneButton"); await Do("close", () => nav.IsPaneOpen = false); refuse = false; await Click("Page", 500, 200);
            await Do("open", () => nav.IsPaneOpen = true); Get("Home").SelectsOnInvoked = false; await Click("Plain"); await Do("open", () => nav.IsPaneOpen = true); await Click("Home");
            await Do("select by program", () => nav.SelectedItem = Get("Help")); await Do("none", () => nav.SelectedItem = null); await Do("IsSelected", () => Get("Plain").IsSelected = true); await Do("another IsSelected", () => Get("Mail").IsSelected = true); await Do("not", () => Get("Mail").IsSelected = false);
            await Do("select settings", () => nav.SelectedItem = nav.SettingsItem); await Do("remove", () => nav.MenuItems.RemoveAt(0)); nav.SelectedItem = Get("Plain"); await Task.Delay(700); Note("Plain"); await Do("remove the selected", () => nav.MenuItems.Remove(Get("Plain"))); await Do("insert", () => nav.MenuItems.Insert(0, Item("New", "New one", "N")));
        });
        // 5. More at the top than fits.
        group = 6;
        foreach (string chosen in new[] { "none", "Item6" })
            await Case($"overflow {chosen}", n => { n.PaneDisplayMode = NavigationViewPaneDisplayMode.Top; foreach (int k in Enumerable.Range(1, 8)) n.MenuItems.Add(Item($"Item{k}", $"Entry {new string('n', k)}", k % 2 == 0 ? "X" : null)); }, async () =>
            {
                if (chosen != "none") await Do($"select {chosen}", () => nav.SelectedItem = Get(chosen));
                foreach (double w in new double[] { 1000, 940, 900, 860, 800, 700, 600, 500, 400, 300, 200, 120, 200, 300, 400, 500, 600, 700, 800, 860, 900, 940, 1000, 1100 }) await Do($"width {w}", () => nav.Width = w, 420);
                await Do("width 500", () => nav.Width = 500); await Click("TopNavOverflowButton"); await Click("Item7", 60); await Click("TopNavOverflowButton"); await Click("Item8", 60); await Do("select Item1", () => nav.SelectedItem = Get("Item1"));
                await Do("longer", () => Get("Item1").Content = "A much longer entry than before"); await Do("remove", () => nav.MenuItems.RemoveAt(1)); await Do("width 1100", () => nav.Width = 1100);
            }, 1100, 300, false);

        // 6. How the mark and the pane move, read from the screen.
        group = 7;
        async Task Move(string what, Action act, FrameworkElement from, FrameworkElement to, bool across, int milliseconds = 800)
        {
            double scale = nav.XamlRoot.RasterizationScale;
            var a = from.TransformToVisual(null).TransformBounds(new Windows.Foundation.Rect(0, 0, from.ActualWidth, from.ActualHeight));
            var b = to.TransformToVisual(null).TransformBounds(new Windows.Foundation.Rect(0, 0, to.ActualWidth, to.ActualHeight));
            var origin = new ScreenPoint(); ClientToScreen(hwnd, ref origin);
            int x, y, w, h;
            if (across) { x = (int)(Math.Min(a.Left, b.Left) * scale); w = (int)(Math.Max(a.Right, b.Right) * scale) - x; y = (int)((a.Top + a.Height / 2) * scale); h = 1; }
            else { y = (int)(Math.Min(a.Top, b.Top) * scale); h = (int)(Math.Max(a.Bottom, b.Bottom) * scale) - y; x = (int)((a.Left + a.Width / 2) * scale); w = 1; }
            using var begun = new System.Threading.ManualResetEventSlim();
            var film = Task.Run(() => Film(origin.X + x, origin.Y + y, w, h, milliseconds, begun));
            await Task.Run(begun.Wait); await Task.Delay(30);
            act();
            var frames = await film;
            Note(what, new { scale, x, y, width = w, height = h, frames });
        }
        FrameworkElement Mark(string item) => All(Get(item)).OfType<Rectangle>().First(r => r.Name == "SelectionIndicator");
        await Case("moves Left", n => { n.PaneDisplayMode = NavigationViewPaneDisplayMode.Left; }, async () =>
        {
            await Do("expand Mail", () => Get("Mail").IsExpanded = true); await Do("Home", () => nav.SelectedItem = Get("Home"));
            foreach (var (from, to) in new[] { ("Home", "Mail"), ("Mail", "Home"), ("Home", "Plain"), ("Plain", "Home"), ("Home", "Help"), ("Help", "Home") }) await Move($"{from} to {to}", () => nav.SelectedItem = Get(to), Mark(from), Mark(to), false);
            await Do("Mail", () => nav.SelectedItem = Get("Mail"));
            await Move("Mail to Inbox, seen at Mail", () => nav.SelectedItem = Get("Inbox"), Get("Mail"), Get("Mail"), false); await Do("Mail", () => nav.SelectedItem = Get("Mail"));
            await Move("Mail to Inbox, seen across Inbox", () => nav.SelectedItem = Get("Inbox"), Get("Inbox"), Get("Inbox"), true);
            var foot = Mark("Inbox"); await Move("Inbox to Mail, seen at Inbox", () => nav.SelectedItem = Get("Mail"), Get("Inbox"), Get("Inbox"), false);
        });
        await Case("moves the pane", n => { n.PaneDisplayMode = NavigationViewPaneDisplayMode.LeftCompact; }, async () =>
        {
            var row = Get("Plain");
            await Move("compact opens", () => nav.IsPaneOpen = true, nav, nav, true, 700); await Move("compact closes", () => nav.IsPaneOpen = false, nav, nav, true, 500);
            await Do("Left", () => nav.PaneDisplayMode = NavigationViewPaneDisplayMode.Left); await Move("left closes", () => nav.IsPaneOpen = false, nav, nav, true, 500); await Move("left opens", () => nav.IsPaneOpen = true, nav, nav, true, 500);
            await Do("Minimal", () => nav.PaneDisplayMode = NavigationViewPaneDisplayMode.LeftMinimal); await Move("minimal opens", () => nav.IsPaneOpen = true, nav, nav, true, 700); await Move("minimal closes", () => nav.IsPaneOpen = false, nav, nav, true, 500);
        });
        await Case("moves Top", n => { n.PaneDisplayMode = NavigationViewPaneDisplayMode.Top; }, async () =>
        {
            await Do("Home", () => nav.SelectedItem = Get("Home"));
            foreach (var (from, to) in new[] { ("Home", "Mail"), ("Mail", "Home"), ("Home", "Plain"), ("Plain", "Home"), ("Home", "Help"), ("Help", "Home") })
            {
                // An entry that comes out of the list of the rest has no place yet, and one that goes back loses it: all of the row then.
                bool rest = from == "Plain" || to == "Plain";
                await Move($"{from} to {to}", () => nav.SelectedItem = Get(to), rest ? Mark("Home") : Mark(from), rest ? nav : Mark(to), true);
            }
        });
        await Case("moves out of the rest at the Top", n => { n.PaneDisplayMode = NavigationViewPaneDisplayMode.Top; }, async () =>
        {
            Action Clicks(string name) => async () =>
            {
                var on = Part<FrameworkElement>(name);
                Script.MoveMouse(window, on, 20, 18); await Task.Delay(80);
                Script.MouseButton(window, on, 20, 18, true); await Task.Delay(60); Script.MouseButton(window, on, 20, 18, false);
            };
            await Do("Home", () => nav.SelectedItem = Get("Home")); await Click("TopNavOverflowButton");
            await Move("click Plain 20 18", Clicks("Plain"), Mark("Home"), nav, true, 1100); await Move("click Home 20 18", Clicks("Home"), Mark("Home"), nav, true, 1100);
        });
        await Case("moves the items", n => { n.PaneDisplayMode = NavigationViewPaneDisplayMode.Left; }, async () =>
        {
            await Move("Mail expands", () => Get("Mail").IsExpanded = true, Get("Home"), Part<FrameworkElement>("SettingsItem"), false); await Move("Mail collapses", () => Get("Mail").IsExpanded = false, Get("Home"), Part<FrameworkElement>("SettingsItem"), false);
        });
        // 7. What a screen reader is told.
        group = 8;
        foreach (var mode in new[] { NavigationViewPaneDisplayMode.Left, NavigationViewPaneDisplayMode.LeftCompact, NavigationViewPaneDisplayMode.Top })
            await Case($"told {mode}", n => { n.PaneDisplayMode = mode; Rich(n); }, async () =>
            {
                object Tell(AutomationPeer peer, int deep)
                {
                    var patterns = Enum.GetValues<PatternInterface>().Where(p => { try { return peer.GetPattern(p) != null; } catch { return false; } }).Select(p => p.ToString()).ToArray();
                    var item = peer.GetPattern(PatternInterface.SelectionItem) as ISelectionItemProvider;
                    var expand = peer.GetPattern(PatternInterface.ExpandCollapse) as IExpandCollapseProvider;
                    var scroll = peer.GetPattern(PatternInterface.Scroll) as IScrollProvider;
                    return new { type = peer.GetAutomationControlType().ToString(), name = peer.GetName(), id = peer.GetAutomationId(), cls = peer.GetClassName(), enabled = peer.IsEnabled(), focusable = peer.IsKeyboardFocusable(), off = peer.IsOffscreen(), content = peer.IsContentElement(), control = peer.IsControlElement(),
                        at = peer.GetPositionInSet(), of = peer.GetSizeOfSet(), level = peer.GetLevel(), landmark = peer.GetLandmarkType().ToString(), heading = peer.GetHeadingLevel().ToString(), selected = item?.IsSelected, expand = expand?.ExpandCollapseState.ToString(), scroll = scroll?.VerticallyScrollable, patterns,
                        children = deep == 0 ? null : (peer.GetChildren() ?? []).Select(c => Tell(c, deep - 1)).ToArray() };
                }
                object Tree() => Tell(FrameworkElementAutomationPeer.CreatePeerForElement(nav), 7);
                AutomationPeer Peer(string name) => FrameworkElementAutomationPeer.CreatePeerForElement(Get(name));
                void Told(string what) => Note(what, Tree());
                Told("start"); nav.SelectedItem = Get("Home"); await Task.Delay(700); Told("Home");
                ((IExpandCollapseProvider)Peer("Mail").GetPattern(PatternInterface.ExpandCollapse)).Expand(); await Task.Delay(700); Told("Mail expanded");
                ((ISelectionItemProvider)Peer("Inbox").GetPattern(PatternInterface.SelectionItem)).Select(); await Task.Delay(700); Told("Inbox selected");
                ((ISelectionItemProvider)Peer("Mail").GetPattern(PatternInterface.SelectionItem)).Select(); await Task.Delay(700); Told("Mail selected");
                ((ISelectionItemProvider)Peer("Mail").GetPattern(PatternInterface.SelectionItem)).RemoveFromSelection(); await Task.Delay(700); Told("Mail removed");
                if (mode != NavigationViewPaneDisplayMode.Top) { nav.IsPaneOpen = !nav.IsPaneOpen; await Task.Delay(700); Told("pane"); }
            }, 890);

        // 9. Lists that are longer than the pane, a mode that the program chose while the width changes, right to left, and a press that ends elsewhere.
        group = 9;
        void Long(NavigationView n)
        {
            foreach (int k in Enumerable.Range(1, 30)) { var one = Item($"M{k}", $"Entry {k}", "X"); if (k is 3 or 28) one.InfoBadge = new InfoBadge { Value = k }; n.MenuItems.Add(one); }
            foreach (int k in Enumerable.Range(1, 14)) n.FooterMenuItems.Add(Item($"F{k}", $"Foot {k}", "Y"));
        }
        async Task Wheel(string name, int notches)
        {
            Script.MoveMouse(window, Part<FrameworkElement>(name), 30, 18); await Task.Delay(80);
            foreach (int _ in Enumerable.Range(0, Math.Abs(notches))) { Script.SendWheel(window, Part<FrameworkElement>(name), Math.Sign(notches) * 120, false); await Task.Delay(60); }
            await Task.Delay(700); Note($"wheel {name} {notches}");
        }
        foreach (bool open in new[] { true, false })
            await Case($"long {(open ? "open" : "closed")}", n => { n.PaneDisplayMode = NavigationViewPaneDisplayMode.LeftCompact; n.IsSettingsVisible = false; n.IsPaneOpen = open; Long(n); }, async () =>
            {
                await Do("pane", () => nav.IsPaneOpen = open);
                await Wheel("MenuItemsScrollViewer", -3); await Wheel("FooterItemsScrollViewer", -2); await Wheel("FooterItemsScrollViewer", 9); await Wheel("MenuItemsScrollViewer", -40); await Wheel("MenuItemsScrollViewer", 40);
                Get("M1").Focus(FocusState.Keyboard); await Task.Delay(300); Note("M1");
                foreach (var key in new[] { VirtualKey.End, VirtualKey.Home, VirtualKey.Down, VirtualKey.Down, VirtualKey.End, VirtualKey.Tab, VirtualKey.End, VirtualKey.Home }) await Press(key, wait: 700);
                await Do("select M20", () => nav.SelectedItem = Get("M20")); await Do("select F14", () => nav.SelectedItem = Get("F14"));
                await Do("height 300", () => nav.Height = 300); await Do("height 900", () => nav.Height = 900); await Do("fewer", () => { while (nav.FooterMenuItems.Count > 2) nav.FooterMenuItems.RemoveAt(2); });
            }, 700, 500, false);
        foreach (var mode in new[] { NavigationViewPaneDisplayMode.Left, NavigationViewPaneDisplayMode.LeftCompact, NavigationViewPaneDisplayMode.LeftMinimal, NavigationViewPaneDisplayMode.Top })
            await Case($"widths {mode}", n => n.PaneDisplayMode = mode, async () => { foreach (double w in new double[] { 1200, 800, 500, 200, 640, 1008 }) await Do($"width {w}", () => nav.Width = w, 500); }, 700);
        group = 10;
        foreach (var mode in new[] { NavigationViewPaneDisplayMode.Left, NavigationViewPaneDisplayMode.LeftCompact, NavigationViewPaneDisplayMode.LeftMinimal, NavigationViewPaneDisplayMode.Top })
            await Case($"right to left {mode}", n => { n.PaneDisplayMode = mode; n.FlowDirection = FlowDirection.RightToLeft; Rich(n); }, async () =>
            {
                await Do("open", () => nav.IsPaneOpen = true); await Do("select Mail", () => nav.SelectedItem = Get("Mail")); Get("Mail").Focus(FocusState.Keyboard); await Task.Delay(80); Note("Mail");
                foreach (var key in new[] { VirtualKey.Right, VirtualKey.Left, VirtualKey.Left, VirtualKey.Enter, VirtualKey.Down, VirtualKey.Left, VirtualKey.Right, VirtualKey.Escape }) await Press(key);
            }, 890);
        await Case("ends elsewhere", n => n.PaneDisplayMode = NavigationViewPaneDisplayMode.Left, async () =>
        {
            async Task Slide(string from, double x, string to, double tx)
            {
                var a = Part<FrameworkElement>(from); var b = Part<FrameworkElement>(to);
                Script.MoveMouse(window, a, x, 18); await Task.Delay(80); Script.MouseButton(window, a, x, 18, true); await Task.Delay(80);
                Script.MoveMouse(window, b, tx, 18); await Task.Delay(80); Script.MouseButton(window, b, tx, 18, false); await Task.Delay(700); Note($"press {from} {R(x)}, release {to} {R(tx)}");
            }
            await Slide("Home", 20, "Mail", 20); await Slide("Mail", 290, "Mail", 100); await Slide("Mail", 100, "Mail", 290); await Slide("Mail", 290, "Home", 100); await Slide("Home", 20, "Home", 200);
        });
        Save();
    }
}
