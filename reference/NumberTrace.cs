using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Text.Json;
using System.Threading.Tasks;
using Microsoft.UI.Xaml;
using Microsoft.UI.Xaml.Automation;
using Microsoft.UI.Xaml.Automation.Peers;
using Microsoft.UI.Xaml.Automation.Provider;
using Microsoft.UI.Xaml.Controls;
using Microsoft.UI.Xaml.Controls.Primitives;
using Microsoft.UI.Xaml.Media;
using Windows.Globalization.NumberFormatting;
using Windows.System;
using WinRT.Interop;

namespace Reference;

/// <summary>What a NumberBox holds after each text, key, wheel and press of its buttons. How a number is read and written is the
/// business of Windows and not of WinUI, so no source holds it.</summary>
public static class NumberTrace
{
    private static readonly FontFamily Selawik = new("ms-appx:///fonts/selawk.ttf#Selawik");

    private static string? Num(double value) => double.IsNaN(value) ? null : value.ToString("R", CultureInfo.InvariantCulture);

    private static IEnumerable<DependencyObject> All(DependencyObject from)
    {
        for (int n = 0; n < VisualTreeHelper.GetChildrenCount(from); n++)
        {
            var child = VisualTreeHelper.GetChild(from, n);
            yield return child;
            foreach (var deeper in All(child)) yield return deeper;
        }
    }

    private static DecimalFormatter Format(string language, string region, bool grouped = false, int whole = 1, int part = 0, double step = 0)
    {
        var format = new DecimalFormatter(new[] { language }, region) { IsGrouped = grouped, IntegerDigits = whole, FractionDigits = part };
        if (step > 0) format.NumberRounder = new IncrementNumberRounder { Increment = step };
        return format;
    }

    public static async Task RunAsync(Window window, Grid canvas, string folder, int part)
    {
        if (Environment.GetEnvironmentVariable("IMPOSSIBLE_DISPLAY") != "vm" && Environment.GetEnvironmentVariable("GITHUB_ACTIONS") != "true")
            throw new InvalidOperationException("the number trace takes the keyboard and runs only in a machine of its own");
        var hwnd = WindowNative.GetWindowHandle(window);
        var cases = new List<object>();
        var failed = new List<string>();
        var steps = new List<object>();
        var events = new List<object>();
        var clock = System.Diagnostics.Stopwatch.StartNew();
        double since = 0;
        NumberBox box = null!;
        TextBox inner = null!;
        int group = 1;
        void Save() => File.WriteAllText(Path.Combine(folder, "number-trace.json"), JsonSerializer.Serialize(new { cases, failed }));

        T Part<T>(string name) where T : FrameworkElement => All(box).OfType<T>().First(one => one.Name == name);
        Popup Popup() => Part<Popup>("UpDownPopup");
        RepeatButton Button(string name) => name.StartsWith("Popup") ? All(Popup().Child).Append(Popup().Child).OfType<RepeatButton>().First(one => one.Name == name) : Part<RepeatButton>(name);
        void Note(string what, object? more = null)
        {
            steps.Add(new { what, value = Num(box.Value), text = inner.Text, own = box.Text, at = inner.SelectionStart, length = inner.SelectionLength,
                up = Button("UpSpinButton").IsEnabled, down = Button("DownSpinButton").IsEnabled, open = Popup().IsOpen, events = events.ToArray(), more });
            events.Clear();
        }
        async Task Press(VirtualKey key, bool ctrl = false, bool shift = false, object? typed = null) { Script.SendKeyChord(hwnd, (ushort)key, ctrl, "number", shift, false, false); await Task.Delay(60); Note($"{(ctrl ? "Ctrl+" : "")}{(shift ? "Shift+" : "")}{key}", typed); }
        async Task Enter(string text) { inner.Text = text; inner.Select(text.Length, 0); await Press(VirtualKey.Enter, typed: new { typed = text }); }
        void Is(double? value) { box.Value = value ?? double.NaN; Note($"value {(value is { } v ? Num(v) : "none")}"); }
        async Task Case(string name, Action<NumberBox> set, Func<Task> act)
        {
            if (group != part) return;
            steps = new List<object>();
            box = new NumberBox { FontFamily = Selawik, Width = 220, HorizontalAlignment = HorizontalAlignment.Left, VerticalAlignment = VerticalAlignment.Top, Margin = new Thickness(80) };
            var other = new Button { Content = "Other", HorizontalAlignment = HorizontalAlignment.Left, VerticalAlignment = VerticalAlignment.Bottom };
            try
            {
                box.NumberFormatter = Format("en-US", "US");
                set(box);
                events.Clear();
                canvas.Children.Add(box); canvas.Children.Add(other);
                await Task.Delay(150);
                inner = Part<TextBox>("InputBox");
                box.ValueChanged += (_, e) => events.Add(new { from = Num(e.OldValue), to = Num(e.NewValue), ms = Math.Round(clock.Elapsed.TotalMilliseconds - since, 1) });
                Note("start");
                inner.Focus(FocusState.Keyboard);
                await Task.Delay(80);
                Note("focus");
                await act();
            }
            catch (Exception wrong) { failed.Add($"{name}: {wrong.GetType().Name}: {wrong.Message}"); }
            cases.Add(new { name, rules = new { min = Num(box.Minimum), max = Num(box.Maximum), small = Num(box.SmallChange), large = Num(box.LargeChange), wrap = box.IsWrapEnabled, sums = box.AcceptsExpression,
                keep = box.ValidationMode == NumberBoxValidationMode.InvalidInputOverwritten, buttons = (int)box.SpinButtonPlacementMode }, steps });
            canvas.Children.Remove(box); canvas.Children.Remove(other);
            Save();
            await Task.Delay(120);
        }

        // 1. What is a number, and how it is written.
        string[] texts =
        [
            "0", "7", "-7", "+7", "007", "1.5", ".5", "5.", "-.5", "1,000", "1,0,0", "10,00.5", "1.2.3", "1 000", " 12 ", "\t12", "1e3", "1E3", "1e-3", "0x10", "\u22127", "- 7", "--7", "7-", "(7)", "$7", "7%", "abc", "7abc", "", " ",
            "\u0661\u0662", "\u0967\u0968", "\uff11\uff12", "1\u00a0000", "1'000", "1/2", "NaN", "Infinity", "\u221e", "999999999999999", "9999999999999999", "123456789012345678901234567890", "0.1234567890123456789", "0.00000000001", "1.005", "-0", "-0.0", "0.30000000000000004",
            "12345678901", "1234567890.5", "1234567890.12345", "2.50", "1.0", "00.10", "12;", "1_000", "\u0665\u066b\u0665", "\u200e7", "7\u200f",
        ];
        await Case("reads", _ => { }, async () => { foreach (string text in texts) { Is(42); await Enter(text); } });
        string[] sums =
        [
            "2+3*4", "2+3", "2 + 3", "7-2", "7 - -2", "7--2", "-2-3", "2*-3", "2*(3+4)", "((2))", "(2+3", "2+3)", "2+", "+2", "2 3", "1/2", "1/3", "1/3*3", "2/3", "10/4/5", "2^3", "2^3^2", "2^-1", "2^0.5", "-2^2", "(-2)^2", "0^0", "1/0", "0/0", "5/0+1",
            "100-99.9", "0.1+0.2", "1.5*1.5", "2 x 3", "2\u00d73", "6\u00f72", "3%", "50%*2", "2+3=", "=2+3", "1,000+1", "(1", ")", "()", "(", "1e3+1", "-(2)", "-(2+3)", "3-(2)", "(2)(3)", "2(3)", "9999999*9999999", "99999999999*99999999999", "12\t+1", "1+\u00a02", "7 / 7 / 7", "2.5^2", "10^15", "10^400", "4-5+6", "2*3+4*5", "2^2*3", "8/2*(2+2)",
        ];
        await Case("sums", b => b.AcceptsExpression = true, async () => { foreach (string text in sums) { Is(42); await Enter(text); } });
        await Case("sums_off", _ => { }, async () => { foreach (string text in new[] { "2+3", "2 + 3", "7-2", "(2)", "1/2" }) { Is(42); await Enter(text); } });

        group = 2;
        double[] values = [0, 1, -1, 0.5, -0.5, 1234.5, -1234567.891, 1234567890, 12345678901, 0.1 + 0.2, 1.0 / 3, 2.0 / 3, 1e10, 1e15, 1e16, 1e21, 1e-5, 1e-10, 1.23456789012345, 99999999995, 0.125, 0.375, 2.5, -2.5, 1.005];
        var formats = new (string name, DecimalFormatter format)[]
        {
            ("en-US", Format("en-US", "US")), ("en-US grouped", Format("en-US", "US", true)), ("en-US 2", Format("en-US", "US", true, 1, 2)), ("en-US 3 whole", Format("en-US", "US", false, 3, 1)), ("en-US 0.25", Format("en-US", "US", false, 1, 2, 0.25)), ("en-US 5", Format("en-US", "US", false, 1, 0, 5)),
            ("de-DE", Format("de-DE", "DE", true, 1, 2)), ("fr-FR", Format("fr-FR", "FR", true)), ("sv-SE", Format("sv-SE", "SE", true)), ("de-CH", Format("de-CH", "CH", true)), ("hi-IN", Format("hi-IN", "IN", true)), ("ar-EG", Format("ar-EG", "EG", true)), ("fa-IR", Format("fa-IR", "IR", true)), ("en-ZA", Format("en-ZA", "ZA", true)),
        };
        foreach (var (name, format) in formats)
            await Case("writes " + name, b => b.NumberFormatter = format, async () =>
            {
                foreach (double value in values) Is(value);
                foreach (string text in new[] { "1.5", "1,5", "1.234,5", "1,234.5", "1 234,5", "1\u00a0234,5", "1\u202f234,5", "1'234.5", "1\u2019234.5", "\u22125", "-5", "\u0661\u066b\u0665", "\u06f1\u066b\u06f5", "12,34,567" }) { Is(42); await Enter(text); }
            });

        group = 3;
        // 2. Keys, focus, the wheel and what the limits do.
        await Case("keys", b => { b.Value = 5; b.SmallChange = 2; b.LargeChange = 25; b.Minimum = -10; b.Maximum = 40; }, async () =>
        {
            foreach (var key in new[] { VirtualKey.Up, VirtualKey.Down, VirtualKey.PageUp, VirtualKey.PageUp, VirtualKey.Up, VirtualKey.PageDown, VirtualKey.PageDown, VirtualKey.PageDown, VirtualKey.Down, VirtualKey.Up }) await Press(key);
            foreach (var key in new[] { VirtualKey.Up, VirtualKey.Down }) { await Press(key, true); await Press(key, false, true); }
            inner.Text = "7"; Note("typed 7"); await Press(VirtualKey.Up); inner.Text = "abc"; Note("typed abc"); await Press(VirtualKey.Up); inner.Text = "99"; Note("typed 99"); await Press(VirtualKey.Down);
            inner.Text = "8"; Note("typed 8"); await Press(VirtualKey.Escape); inner.Text = "8"; Note("typed 8"); await Press(VirtualKey.Enter); inner.Text = "9"; inner.Select(0, 0); Note("typed 9"); await Press(VirtualKey.Tab); await Task.Delay(100); Note("gone");
            inner.Focus(FocusState.Keyboard); await Task.Delay(80); Note("back"); await Enter(""); await Press(VirtualKey.Up); await Press(VirtualKey.Down); await Enter("3"); await Press(VirtualKey.A); await Press(VirtualKey.Left);
            await Press(VirtualKey.Home); await Press(VirtualKey.Up);
        });
        await Case("wraps", b => { b.Value = 9; b.SmallChange = 2; b.LargeChange = 25; b.Minimum = 0; b.Maximum = 10; b.IsWrapEnabled = true; }, async () =>
        {
            foreach (var key in new[] { VirtualKey.Up, VirtualKey.Up, VirtualKey.Down, VirtualKey.Down, VirtualKey.Down, VirtualKey.PageUp, VirtualKey.PageUp, VirtualKey.PageDown, VirtualKey.PageDown }) await Press(key);
            await Enter("11"); await Press(VirtualKey.Up); await Enter("-1"); Is(null); await Press(VirtualKey.Up);
        });
        await Case("keeps_what_is_wrong", b => { b.Value = 5; b.Minimum = 0; b.Maximum = 10; b.ValidationMode = NumberBoxValidationMode.Disabled; }, async () =>
        {
            await Enter("20"); await Press(VirtualKey.Up); await Press(VirtualKey.Down); await Enter("abc"); await Press(VirtualKey.Up); await Press(VirtualKey.Tab); await Task.Delay(80); Note("gone"); inner.Focus(FocusState.Keyboard); await Task.Delay(80); await Press(VirtualKey.Escape); await Enter("-5");
            box.ValidationMode = NumberBoxValidationMode.InvalidInputOverwritten; Note("overwrites"); await Press(VirtualKey.Up);
        });
        await Case("limits_change", b => { b.Value = 5; b.Minimum = 0; b.Maximum = 10; }, async () =>
        {
            box.Maximum = 3; Note("max 3"); box.Minimum = 8; Note("min 8"); box.Maximum = 2; Note("max 2"); Is(50); Is(-50); Is(null); box.Minimum = -5; Note("min -5"); Is(2); box.Text = "1"; Note("Text = 1"); box.Text = "x"; Note("Text = x"); box.Text = "77"; Note("Text = 77"); box.SmallChange = 0.1; Is(0); for (int n = 0; n < 12; n++) await Press(VirtualKey.Up);
        });
        await Case("wheel", b => { b.Value = 5; b.SmallChange = 2; b.Minimum = 0; b.Maximum = 10; }, async () =>
        {
            async Task Turn(int delta) { Script.MoveMouse(window, box, 40, 16); await Task.Delay(40); Script.SendWheel(window, box, delta, false, VirtualKey.None); await Task.Delay(100); Note($"wheel {delta}"); }
            foreach (int delta in new[] { 120, 120, 120, 120, -120, 30, -30, 240, -240 }) await Turn(delta);
            await Press(VirtualKey.Tab); await Task.Delay(80); Note("gone"); await Turn(-120);
        });

        group = 4;
        // 3. Its buttons, beside the text and in the pop-up, pressed once and held.
        async Task Hold(string name, int milliseconds)
        {
            var button = Button(name);
            Script.MoveMouse(window, button, 10, 10); await Task.Delay(60);
            since = clock.Elapsed.TotalMilliseconds;
            Script.MouseButton(window, button, 10, 10, true); await Task.Delay(milliseconds); Script.MouseButton(window, button, 10, 10, false); await Task.Delay(120);
            Note($"{name} {milliseconds}", new { focused = inner.FocusState != FocusState.Unfocused });
        }
        foreach (bool compact in new[] { false, true })
        {
            string kind = compact ? "Popup" : "";
            await Case(compact ? "buttons_compact" : "buttons_inline", b => { b.Value = 5; b.Minimum = 0; b.Maximum = 60; b.SpinButtonPlacementMode = compact ? NumberBoxSpinButtonPlacementMode.Compact : NumberBoxSpinButtonPlacementMode.Inline; }, async () =>
            {
                await Task.Delay(300); Note("shown"); await Hold(kind + "UpSpinButton", 40); await Hold(kind + "UpSpinButton", 40); await Hold(kind + "DownSpinButton", 40); await Hold(kind + "UpSpinButton", 2000); await Hold(kind + "DownSpinButton", 3000);
                inner.Text = "7"; Note("typed 7"); await Hold(kind + "UpSpinButton", 40); inner.Text = "abc"; Note("typed abc"); await Hold(kind + "DownSpinButton", 40); await Enter("0"); await Hold(kind + "DownSpinButton", 40); await Hold(kind + "UpSpinButton", 40);
                await Press(VirtualKey.Tab); await Task.Delay(200); Note("gone"); if (!compact) await Hold("UpSpinButton", 40);
                box.IsEnabled = false; Note("off"); box.IsEnabled = true; box.IsWrapEnabled = true; Note("wraps"); Is(null);
            });
        }
        // What a click into its text selects: the first one brings the focus, the second does not.
        await Case("clicks", b => { b.Value = 1234; b.SpinButtonPlacementMode = NumberBoxSpinButtonPlacementMode.Compact; }, async () =>
        {
            await Press(VirtualKey.Tab); await Task.Delay(120); Note("gone");
            foreach (double x in new[] { 100.0, 100, 13 })
            {
                Script.MoveMouse(window, box, x, 16); await Task.Delay(60);
                Script.MouseButton(window, box, x, 16, true); await Task.Delay(80); Note($"press {x}");
                Script.MouseButton(window, box, x, 16, false); await Task.Delay(700); Note($"click {x}");
            }
        });
        // 4. What a screen reader is told.
        await Case("told", b => { b.Value = 5; b.Minimum = 0; b.Maximum = 10; b.SmallChange = 2; b.LargeChange = 4; b.Header = "Width"; b.PlaceholderText = "Empty"; b.SpinButtonPlacementMode = NumberBoxSpinButtonPlacementMode.Inline; }, async () =>
        {
            object Tell(UIElement one)
            {
                var peer = FrameworkElementAutomationPeer.CreatePeerForElement(one);
                var range = peer.GetPattern(PatternInterface.RangeValue) as IRangeValueProvider;
                return new { name = peer.GetName(), type = peer.GetAutomationControlType().ToString(), cls = peer.GetClassName(), focusable = peer.IsKeyboardFocusable(), enabled = peer.IsEnabled(), content = peer.IsContentElement(), control = peer.IsControlElement(),
                    range = range == null ? null : new { value = Num(range.Value), min = Num(range.Minimum), max = Num(range.Maximum), small = Num(range.SmallChange), large = Num(range.LargeChange), read_only = range.IsReadOnly },
                    patterns = Enum.GetValues<PatternInterface>().Where(p => { try { return peer.GetPattern(p) != null; } catch { return false; } }).Select(p => p.ToString()).ToArray(),
                    children = (peer.GetChildren() ?? []).Select(c => $"{c.GetAutomationControlType()} {c.GetName()}").ToArray() };
            }
            void All3(string what) => Note(what, new { box = Tell(box), text = Tell(inner), up = Tell(Button("UpSpinButton")), down = Tell(Button("DownSpinButton")) });
            var provider = (IRangeValueProvider)FrameworkElementAutomationPeer.CreatePeerForElement(box).GetPattern(PatternInterface.RangeValue);
            void Set(double value) { string? why = null; try { provider.SetValue(value); } catch (Exception wrong) { why = wrong.GetType().Name; } Note($"set {Num(value) ?? "none"}", new { why }); }
            All3("5"); Set(7); Set(50); Set(-50); Set(double.NaN); All3("none"); Is(3); box.IsEnabled = false; All3("off"); Set(4); box.IsEnabled = true;
            box.Header = null; AutomationProperties.SetName(box, "Named"); box.ClearValue(NumberBox.MinimumProperty); box.ClearValue(NumberBox.MaximumProperty); All3("named, no limits");
            await Task.Delay(20);
        });
        Save();
    }
}
