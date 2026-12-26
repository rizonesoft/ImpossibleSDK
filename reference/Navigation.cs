using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Runtime.InteropServices.WindowsRuntime;
using System.Text.Json;
using System.Threading.Tasks;
using Microsoft.UI.Xaml;
using Microsoft.UI.Xaml.Controls;
using Microsoft.UI.Xaml.Controls.Primitives;
using Microsoft.UI.Xaml.Media;
using Microsoft.UI.Xaml.Media.Imaging;

namespace Reference;

/// <summary>A NavigationView with the entries of samples/gallery/navigation_view.c, at rest as the property "Navigation" of a case says.</summary>
public partial class App
{
    private const string Plain = "ms-appx:///fonts/selawk.ttf#Selawik", SemiBold = "ms-appx:///fonts/selawksb.ttf#Selawik Semibold";

    private static void SetNavigation(NavigationView nav, JsonElement look)
    {
        var font = new FontFamily(Plain);
        NavigationViewItem Item(string name, string text, string? letter = null, params NavigationViewItem[] children)
        {
            var item = new NavigationViewItem { Name = name, Content = text, FontFamily = font };
            if (letter != null) item.Icon = new FontIcon { Glyph = letter, FontFamily = font };
            foreach (var child in children) item.MenuItems.Add(child);
            return item;
        }
        nav.FontFamily = font;
        nav.IsTitleBarAutoPaddingEnabled = false;
        nav.IsBackButtonVisible = NavigationViewBackButtonVisible.Collapsed;
        nav.PaneDisplayMode = Enum.Parse<NavigationViewPaneDisplayMode>(look.GetProperty("pane").GetString()!);
        var mail = Item("Mail", "Mail", "M", Item("Inbox", "Inbox", "I"), Item("Sent", "Sent", null, Item("Archive", "Archive", "A"), Item("Older", "Older mail")));
        mail.InfoBadge = new InfoBadge { Value = 5 };
        var off = Item("Off", "Not now", "N");
        off.IsEnabled = false;
        foreach (object one in new object[] { Item("Home", "Home", "H"), new NavigationViewItemHeader { Name = "Group", Content = "Places", FontFamily = font }, mail,
                 new NavigationViewItemSeparator { Name = "Line" }, off, Item("Plain", "Without a picture") }) nav.MenuItems.Add(one);
        nav.FooterMenuItems.Add(Item("Help", "Help", "?"));
        if (!look.TryGetProperty("full", out var full) || !full.GetBoolean()) return;
        nav.Header = new TextBlock { Text = "Page title", Opacity = 0 };  // the program's own: here it only takes its place
        nav.PaneTitle = "Files";
        nav.IsBackButtonVisible = NavigationViewBackButtonVisible.Visible;
        nav.IsBackEnabled = !look.TryGetProperty("back", out var back) || back.GetBoolean();
        // The search box of a program stands in this place. It is another control, so its place stays empty here.
        nav.AutoSuggestBox = new AutoSuggestBox { Name = "Search", FontFamily = font, Opacity = 0 };
        nav.PaneCustomContent = new Border { Name = "Custom", Width = 60, Height = 24 };
        nav.PaneFooter = new Border { Name = "Foot", Width = 80, Height = 30 };
    }

    private static IEnumerable<DependencyObject> AllOf(DependencyObject root)
    {
        for (int i = 0; i < VisualTreeHelper.GetChildrenCount(root); i++)
        {
            var child = VisualTreeHelper.GetChild(root, i);
            yield return child;
            foreach (var one in AllOf(child)) yield return one;
        }
    }

    /// <summary>Every text in the fixture font of its weight, and larger by so many percent, as the text size of the user makes it. A sign stays as it is.</summary>
    private static void SetNavigationTexts(DependencyObject root, double percent)
    {
        foreach (var text in AllOf(root).OfType<TextBlock>().Where(one => one.Text.Length > 0 && one.Tag == null))
        {
            text.Tag = "seen";
            bool sign = text.Text[0] is >= '\ue000' and <= '\uf8ff', letter = VisualTreeHelper.GetParent(text) is Grid { Parent: null } within && VisualTreeHelper.GetParent(within) is FontIcon;
            if (!sign) text.FontFamily = new FontFamily(text.FontWeight.Weight >= 600 ? SemiBold : Plain);
            if (sign || letter) continue;
            text.FontSize = text.FontSize * percent / 100;
        }
    }

    /// <summary>Puts the view, which is loaded, into the state of the case. The open list of a compact pane or of an entry at the top is the answer.</summary>
    private static async Task<OpenList?> ShowNavigation(Window window, CaseSpec spec, NavigationView nav, FrameworkElement frame)
    {
        string caseId = spec.Id;
        var look = spec.Properties!["Navigation"];
        double percent = look.TryGetProperty("text", out var larger) ? larger.GetDouble() : 100;
        string? Text(string name) => look.TryGetProperty(name, out var value) ? value.GetString() : null;
        static IEnumerable<NavigationViewItem> Within(IEnumerable<object> items) => items.OfType<NavigationViewItem>().SelectMany(one => Within(one.MenuItems).Prepend(one));
        NavigationViewItem Get(string name) => Within(nav.MenuItems.Concat(nav.FooterMenuItems)).First(one => one.Name == name);
        // An entry comes into the tree when its parent opens, and only one in the tree gets the mark. An open pane over the page closes when one is chosen.
        async Task Open(string name, bool on)
        {
            foreach (var one in look.TryGetProperty(name, out var names) ? names.EnumerateArray().Select(n => n.GetString()!).ToArray() : [])
            {
                Get(one).IsExpanded = on;
                await Task.Delay(100);
            }
        }
        bool inList = look.TryGetProperty("list", out var listed) && listed.GetBoolean();
        nav.IsPaneOpen = nav.PaneDisplayMode == NavigationViewPaneDisplayMode.Left && look.TryGetProperty("open", out _);
        await Task.Delay(100);
        if (!inList) await Open("expanded", true);
        if (Text("chosen") is { } chosen && look.GetProperty("pane").GetString() is { } pane && !(inList && pane != "Top")) nav.SelectedItem = Get(chosen);
        await Task.Delay(100);
        await Open("closed", false);
        nav.IsPaneOpen = look.TryGetProperty("open", out _);
        SetNavigationTexts(nav, percent);
        await Task.Delay(100);
        FrameworkElement? list = null;
        if (look.TryGetProperty("list", out _) || look.TryGetProperty("more", out _)) await Script.KeepFrontAsync(window, caseId);  // the list of another window closes at once
        FrameworkElement? List() => VisualTreeHelper.GetOpenPopupsForXamlRoot(nav.XamlRoot).Select(one => one.Child).OfType<FlyoutPresenter>().FirstOrDefault();
        if (inList) await Open("expanded", true);
        bool more = look.TryGetProperty("more", out var rest) && rest.GetBoolean();
        if (more)
        {
            var button = (Button)NamedPart(nav, "TopNavOverflowButton")!;
            button.Flyout.ShowAt(button);
        }
        if (more || inList)
        {
            for (int tries = 0; (list = List()) == null; tries++)
            {
                if (tries == 50) throw new InvalidOperationException($"{caseId}: no list opened");
                await Task.Delay(60);
            }
            await Task.Delay(400);  // it comes in, and then its entries go to the states that they have
            if (inList && Text("chosen") is { } inside) nav.SelectedItem = Get(inside);
            SetNavigationTexts(list, percent);
        }
        foreach (var one in AllOf(nav).Concat(list == null ? [] : AllOf(list)).OfType<Control>()) one.UseSystemFocusVisuals = false;  // the pane takes the focus when it opens; the films of the trace hold its ring
        if (Text("part") is { } part)
        {
            string state = Text("state")!;
            var at = AllOf(nav).Concat(list == null ? [] : AllOf(list)).OfType<Control>().First(one => one.Name == part);
            if (at is NavigationViewItem item)
            {
                var row = AllOf(item).OfType<NavigationViewItemPresenter>().First();
                string pointer = state.Replace("Selected", ""), sign = item.MenuItems.Count == 0 || look.TryGetProperty("compact", out _) ? "ChevronHidden" : item.IsExpanded ? "ChevronVisibleOpen" : "ChevronVisibleClosed";
                VisualStateManager.GoToState(row, pointer + sign, false);  // only a presenter in a pane at the left has these
                at = row;
            }
            if (!VisualStateManager.GoToState(at, state, false)) throw new InvalidOperationException($"{caseId}: {part} has no state '{state}'");
        }
        nav.UpdateLayout();
        await Task.Delay(100);
        return list == null ? null : await TakeList(caseId, list, frame, spec.Scale);
    }

    private sealed record OpenList(byte[] Pixels, int Left, int Top, int Width, int Height, RectDto At, LayoutNode Layout);

    /// <summary>The picture of an open list. It is a window of its own, which RenderTargetBitmap leaves out of that of the view, with its shadow.</summary>
    private static async Task<OpenList> TakeList(string caseId, FrameworkElement list, FrameworkElement frame, double scale)
    {
        var at = list.TransformToVisual(null).TransformPoint(default);
        var from = frame.TransformToVisual(null).TransformPoint(default);
        double x = at.X - from.X, y = at.Y - from.Y;
        int w = (int)Math.Round(list.ActualWidth * scale), h = (int)Math.Round(list.ActualHeight * scale), left = (int)Math.Round(x * scale), top = (int)Math.Round(y * scale);
        var (own, gotW, gotH) = await CaptureSettledAsync((FrameworkElement)VisualTreeHelper.GetChild(list, 0), caseId, w, h);  // of the presenter itself there is an empty picture
        if (w == 0 || gotW != w || gotH != h) throw new InvalidOperationException($"{caseId}: the list is {gotW} by {gotH} and not {w} by {h}, loaded {list.IsLoaded}, {VisualTreeHelper.GetOpenPopupsForXamlRoot(frame.XamlRoot).Count} open, {Script.InFront()} in front");
        return new OpenList(own, left, top, w, h, new RectDto { X = x, Y = y, Width = list.ActualWidth, Height = list.ActualHeight }, Dump.DumpLayout(list));
    }

    /// <summary>Lays it over the picture of the view, at its place there.</summary>
    private static void LayList(string caseId, OpenList list, byte[] pixels, int width, int height)
    {
        if (list.Left < 0 || list.Top < 0 || list.Left + list.Width > width || list.Top + list.Height > height)
            throw new InvalidOperationException($"{caseId}: the list of {list.Width} by {list.Height} at {list.Left},{list.Top} does not fit into {width} by {height}");
        for (int row = 0; row < list.Height; row++)
            for (int col = 0; col < list.Width; col++)
            {
                int to = 4 * ((list.Top + row) * width + list.Left + col), of = 4 * (row * list.Width + col);
                for (int k = 0; k < 4; k++) pixels[to + k] = (byte)Math.Min(255, list.Pixels[of + k] + (pixels[to + k] * (255 - list.Pixels[of + 3]) + 127) / 255);
            }
    }
}
