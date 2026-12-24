using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Text.Json;
using System.Threading.Tasks;
using Microsoft.UI.Xaml;
using Microsoft.UI.Xaml.Automation.Peers;
using Microsoft.UI.Xaml.Automation.Provider;
using Microsoft.UI.Xaml.Controls;
using Microsoft.UI.Xaml.Controls.Primitives;
using Microsoft.UI.Xaml.Input;
using Microsoft.UI.Xaml.Media;
using Windows.ApplicationModel.DataTransfer;
using Windows.System;
using WinRT.Interop;

namespace Reference;

/// <summary>What a TextBox holds after each key, click and paste: the numbers that no source of WinUI holds, because the text
/// service of Windows edits the text. It uses the clipboard of the machine, so it runs in the guest or on GitHub alone.</summary>
public static class TextTrace
{
    private const string Words = "The quick, brown-fox  jumps_over 3.14 don't (a+b) \u00e9t\u00e9 \u65e5\u672c\u8a9e \U0001F600\U0001F601 end.";
    private const string Lines = "First line here\rSecond, a longer line that has to wrap because the box is narrow\r\rFourth\rFifth line";

    // The font of the SDK's own tests, so that lines wrap and characters stand at the same places there and here.
    private static readonly FontFamily Selawik = new("ms-appx:///fonts/selawk.ttf#Selawik");

    private const string ClientBegin = """
        $ErrorActionPreference = 'Stop'; [Console]::OutputEncoding = New-Object System.Text.UTF8Encoding $false
        Add-Type -AssemblyName UIAutomationClient, UIAutomationTypes
        $of = [System.Windows.Automation.AutomationElement]
        $edit = New-Object System.Windows.Automation.PropertyCondition($of::ControlTypeProperty, [System.Windows.Automation.ControlType]::Edit)
        $box = $of::FromHandle([IntPtr]HWND).FindFirst('Descendants', $edit)
        $value = $box.GetCurrentPattern([System.Windows.Automation.ValuePattern]::Pattern)
        $text = $box.GetCurrentPattern([System.Windows.Automation.TextPattern]::Pattern)
        $answer = & {

        """;
    private const string ClientEnd = """

        }
        [Console]::Out.Write((ConvertTo-Json -InputObject $answer -Depth 6 -Compress))
        """;

    private static ScrollViewer? Inside(DependencyObject from)
    {
        for (int n = 0; n < VisualTreeHelper.GetChildrenCount(from); n++)
        {
            var child = VisualTreeHelper.GetChild(from, n);
            if ((child as ScrollViewer ?? Inside(child)) is { } found) return found;
        }
        return null;
    }

    /// <summary>Where each character stands in the box: left, top, width and height.</summary>
    private static double[][] Places(TextBox box) => Enumerable.Range(0, box.Text.Length).Select(n => box.GetRectFromCharacterIndex(n, false))
        .Select(r => new[] { Math.Round(r.X, 2), Math.Round(r.Y, 2), Math.Round(r.Width, 2), Math.Round(r.Height, 2) }).ToArray();

    public static async Task RunAsync(Window window, Grid canvas, string folder, int part)
    {
        if (Environment.GetEnvironmentVariable("IMPOSSIBLE_DISPLAY") != "vm" && Environment.GetEnvironmentVariable("GITHUB_ACTIONS") != "true")
            throw new InvalidOperationException("the text trace uses the clipboard and runs only in a machine of its own");
        var hwnd = WindowNative.GetWindowHandle(window);
        var cases = new List<object>();
        var failed = new List<string>();
        TextBox box = null!;
        var steps = new List<object>();
        var events = new List<string>(); // since the step before
        string error = "";
        int group = 1; // the guest turns itself off after some minutes, so one start records one part
        void Save() => File.WriteAllText(Path.Combine(folder, "text-trace.json"), JsonSerializer.Serialize(new { words = Words, lines = Lines, cases, failed }));

        void Note(string what, object? more = null)
        {
            var view = Inside(box);
            steps.Add(new { what, text = box.Text, at = box.SelectionStart, length = box.SelectionLength, undo = box.CanUndo, redo = box.CanRedo,
                off = view == null ? null : new[] { Math.Round(view.HorizontalOffset, 2), Math.Round(view.VerticalOffset, 2) }, error, events = events.ToArray(), more });
            events.Clear();
            error = "";
        }
        async Task Key(VirtualKey key, bool ctrl = false, bool shift = false, bool alt = false, int wait = 45)
        {
            Script.SendKeyChord(hwnd, (ushort)key, ctrl, "text", shift, false, alt);
            await Task.Delay(wait);
        }
        async Task Press(VirtualKey key, bool ctrl = false, bool shift = false, bool alt = false)
        {
            await Key(key, ctrl, shift, alt);
            Note($"{(ctrl ? "Ctrl+" : "")}{(shift ? "Shift+" : "")}{(alt ? "Alt+" : "")}{key}");
        }
        async Task Type(string text)
        {
            foreach (char c in text)
                await Key(c == ' ' ? VirtualKey.Space : c == '\r' ? VirtualKey.Enter : (VirtualKey)char.ToUpperInvariant(c), false, char.IsUpper(c), false, 25);
            await Task.Delay(40);
            Note("type " + text);
        }
        async Task Clip(string? text)
        {
            for (int n = 0; ; n++)
            {
                try
                {
                    if (text == null) Clipboard.Clear();
                    else { var data = new DataPackage(); data.SetText(text); Clipboard.SetContent(data); Clipboard.Flush(); }
                    break;
                }
                catch (Exception) when (n < 10) { await Task.Delay(100); }
            }
            await Task.Delay(60);
        }
        async Task Paste(string text) { await Clip(text); await Key(VirtualKey.V, true, false, false, 90); Note("paste " + text); }
        async Task Click(double x, double y, int times, bool right = false)
        {
            Script.MoveMouse(window, box, x, y);
            for (int n = 0; n < times; n++) { Script.MouseButton(window, box, x, y, true, right); await Task.Delay(20); Script.MouseButton(window, box, x, y, false, right); await Task.Delay(40); }
        }
        async Task Case(string name, Action<TextBox> set, Func<Task> act)
        {
            if (group != part) return;
            steps = new List<object>();
            double[][] places = [];
            double[] size = [];
            box = new TextBox { FontFamily = Selawik, Width = 420, HorizontalAlignment = HorizontalAlignment.Left, VerticalAlignment = VerticalAlignment.Top, Margin = new Thickness(40), IsSpellCheckEnabled = false, IsTextPredictionEnabled = false };
            try
            {
                set(box);
                events.Clear();
                box.BeforeTextChanging += (_, e) => events.Add(e.Cancel ? "refused" : "before");
                box.TextChanging += (_, _) => events.Add("changing");
                box.TextChanged += (_, _) => events.Add("text");
                box.SelectionChanged += (_, _) => events.Add("selection");
                canvas.Children.Add(box);
                await Task.Delay(120);
                box.Focus(FocusState.Keyboard);
                await Task.Delay(80);
                places = Places(box);
                size = [box.ActualWidth, box.ActualHeight];
                Note("start");
                await act();
            }
            catch (Exception wrong) { failed.Add($"{name}: {wrong.GetType().Name}: {wrong.Message}"); }
            var rules = new { most = box.MaxLength, casing = (int)box.CharacterCasing, many = box.AcceptsReturn, wrap = box.TextWrapping == TextWrapping.Wrap, rtl = box.FlowDirection == FlowDirection.RightToLeft };
            cases.Add(new { name, rules, size, places, steps });
            canvas.Children.Remove(box);
            Save();
            await Task.Delay(620); // past a double click
        }
        void At(int start, int length) { box.Select(start, length); Note($"select {start} {length}"); }
        async Task Undo(int times) { for (int n = 0; n < times; n++) await Press(VirtualKey.Z, true); }
        async Task Redo(int times) { for (int n = 0; n < times; n++) await Press(VirtualKey.Y, true); }

        // 1. The steps of undo.
        await Case("undo_words", _ => { }, async () => { await Type("one two three"); await Undo(4); await Redo(4); });
        await Case("undo_erased", _ => { }, async () => { await Type("abcdef"); for (int n = 0; n < 3; n++) await Press(VirtualKey.Back); await Type("xy"); await Undo(5); await Redo(5); });
        await Case("undo_moved", _ => { }, async () => { await Type("abc"); await Press(VirtualKey.Left); await Type("de"); await Undo(4); await Redo(4); });
        await Case("undo_waited", _ => { }, async () => { await Type("abc"); await Task.Delay(3500); await Type("def"); await Undo(3); });
        await Case("undo_replaced", b => b.Text = "alpha beta", async () => { At(0, 5); await Type("xyz"); await Undo(3); await Redo(3); });
        await Case("undo_pasted", _ => { }, async () => { await Type("ab"); await Paste("PASTE"); await Type("cd"); await Paste("MORE"); await Undo(6); await Redo(6); });
        await Case("undo_cut", b => b.Text = "alpha beta gamma", async () => { At(6, 5); await Press(VirtualKey.X, true); await Press(VirtualKey.Back, true); await Press(VirtualKey.Delete, true); await Undo(5); });
        await Case("undo_deleted", b => b.Text = "abcdefgh", async () => { for (int n = 0; n < 3; n++) await Press(VirtualKey.Delete); await Undo(4); });
        await Case("undo_then_type", _ => { }, async () => { await Type("abc"); await Paste("12"); await Undo(1); await Type("z"); await Redo(1); await Undo(4); });
        await Case("undo_lines", b => b.AcceptsReturn = true, async () => { await Type("ab\rcd\ref"); await Undo(6); await Redo(6); });
        await Case("undo_after_text_is_set", _ => { }, async () => { await Type("abc"); box.Text = "set"; Note("Text = set"); await Undo(1); await Redo(1); box.SelectAll(); Note("SelectAll"); box.SelectedText = "part"; Note("SelectedText = part"); await Undo(2); });
        await Case("undo_cleared", _ => { }, async () => { await Type("abc"); box.ClearUndoRedoHistory(); Note("ClearUndoRedoHistory"); await Undo(1); });

        // 2. What gets in.
        foreach (int most in new[] { 5, 4 })
        {
            await Case($"most_{most}", b => b.MaxLength = most, async () => { await Type("abcdefg"); At(1, 2); await Type("xyz"); await Press(VirtualKey.A, true); await Paste("PQRSTUVW"); At(2, 0); await Paste("mn"); At(1, 2); await Paste("ijkl"); });
            await Case($"most_{most}_pairs", b => b.MaxLength = most, async () => { await Paste("\U0001F600\U0001F601\U0001F602\U0001F603"); await Press(VirtualKey.A, true); await Paste("a\U0001F600\U0001F601\U0001F602"); });
            await Case($"most_{most}_lines", b => { b.MaxLength = most; b.AcceptsReturn = true; }, async () => { await Type("ab\rcd\re"); await Press(VirtualKey.A, true); await Paste("a\r\nb\r\nc\r\nd"); });
            await Case($"most_{most}_set", b => { b.Text = "longer than that"; b.MaxLength = most; }, async () => { await Press(VirtualKey.End); await Type("x"); await Press(VirtualKey.Back); await Type("x"); box.Text = "again longer"; Note("Text = again longer"); });
        }
        foreach (var casing in new[] { CharacterCasing.Upper, CharacterCasing.Lower })
            await Case($"case_{casing}", b => { b.CharacterCasing = casing; }, async () =>
            {
                await Type("aBc"); await Paste("xYz \u00e9\u00c9 \u00df \u0131\u0130 \u01c6 \u03c3\u03a3\u03c2"); await Undo(1); box.Text = "sEt \u00df"; Note("Text = sEt \u00df"); box.SelectedText = "pArt"; Note("SelectedText = pArt");
            });
        foreach (bool many in new[] { false, true })
            await Case($"ends_{(many ? "many" : "one")}", b => b.AcceptsReturn = many, async () =>
            {
                foreach (string text in new[] { "a\r\nb", "a\nb", "a\rb", "a\r\n", "\r\nb", "a\u2028b", "a\u2029b", "a\vb", "a\fb", "a\tb", "a\u0085b", "a\0b", "a\n\rb", "a\r\r\nb" })
                {
                    await Press(VirtualKey.A, true); await Press(VirtualKey.Delete); await Paste(text);
                    box.Text = text; Note("Text = " + text);
                }
                box.Text = ""; Note("Text = "); await Type("a\rb"); await Press(VirtualKey.Enter, false, true); await Press(VirtualKey.Enter, true); await Press(VirtualKey.Tab);
            });
        await Case("refused", b => b.BeforeTextChanging += (_, e) => e.Cancel = e.NewText.Any(char.IsAsciiDigit), async () =>
        {
            await Type("ab"); await Type("1"); await Type("c"); At(1, 1); await Type("2"); await Paste("x3y"); await Paste("xy"); await Undo(3); box.Text = "4"; Note("Text = 4");
        });
        await Case("read_only", b => { b.Text = "alpha beta"; b.IsReadOnly = true; }, async () =>
        {
            At(0, 5); await Type("x"); await Press(VirtualKey.Back); await Press(VirtualKey.X, true); await Paste("no"); await Press(VirtualKey.Right); await Press(VirtualKey.Right, true, true); await Press(VirtualKey.End, false, true); await Undo(1);
        });

        group = 2;
        // 3. Where the caret goes.
        await Case("words_right", b => b.Text = Words, async () => { At(0, 0); for (int n = 0; n < 30 && box.SelectionStart < Words.Length; n++) await Press(VirtualKey.Right, true); });
        await Case("words_left", b => b.Text = Words, async () => { At(Words.Length, 0); for (int n = 0; n < 30 && box.SelectionStart > 0; n++) await Press(VirtualKey.Left, true); });
        await Case("steps_right", b => b.Text = Words, async () => { At(40, 0); for (int n = 0; n < 28; n++) await Press(VirtualKey.Right); });
        await Case("erase_words", b => b.Text = Words, async () => { At(Words.Length, 0); for (int n = 0; n < 24 && box.Text.Length > 0; n++) await Press(VirtualKey.Back, true); });
        await Case("delete_words", b => b.Text = Words, async () => { At(0, 0); for (int n = 0; n < 24 && box.Text.Length > 0; n++) await Press(VirtualKey.Delete, true); });
        await Case("collapse", b => b.Text = "alpha beta gamma", async () =>
        {
            foreach (var key in new[] { VirtualKey.Left, VirtualKey.Right, VirtualKey.Up, VirtualKey.Down, VirtualKey.Home, VirtualKey.End }) { At(6, 4); await Press(key); At(6, 4); await Press(key, true); At(6, 4); await Press(key, false, true); At(6, 4); await Press(key, true, true); }
        });
        await Case("lines", b => { b.AcceptsReturn = true; b.Text = Lines; b.TextWrapping = TextWrapping.Wrap; b.Width = 200; b.Height = 90; }, async () =>
        {
            At(4, 0);
            foreach (var key in new[] { VirtualKey.Down, VirtualKey.Down, VirtualKey.Down, VirtualKey.Down, VirtualKey.Down, VirtualKey.Up, VirtualKey.Up, VirtualKey.Up, VirtualKey.End, VirtualKey.Down, VirtualKey.Home, VirtualKey.End, VirtualKey.Right, VirtualKey.Left, VirtualKey.Home, VirtualKey.Left, VirtualKey.PageDown, VirtualKey.PageDown, VirtualKey.PageUp, VirtualKey.PageUp }) await Press(key);
            foreach (var key in new[] { VirtualKey.Down, VirtualKey.Down, VirtualKey.Down, VirtualKey.Up, VirtualKey.PageDown, VirtualKey.PageUp, VirtualKey.End, VirtualKey.Home }) await Press(key, true);
            foreach (var key in new[] { VirtualKey.Down, VirtualKey.Down, VirtualKey.End, VirtualKey.PageDown, VirtualKey.Up, VirtualKey.PageUp, VirtualKey.Home }) await Press(key, false, true);
            At(20, 0);
            foreach (var key in new[] { VirtualKey.Down, VirtualKey.Down, VirtualKey.Up, VirtualKey.End, VirtualKey.Home }) await Press(key, true, true);
        });
        await Case("other_keys", b => { b.Text = "alpha beta"; b.AcceptsReturn = true; }, async () =>
        {
            await Clip("CLIP"); At(5, 0);
            await Type("x"); await Press(VirtualKey.Back, false, false, true); await Press(VirtualKey.Z, true, true); await Press(VirtualKey.Insert, false, true); await Press(VirtualKey.V, true, true);
            await Press(VirtualKey.Insert); await Type("y"); await Press(VirtualKey.Insert);
            At(0, 3); await Press(VirtualKey.Insert, true); await Press(VirtualKey.Delete, false, true); await Press(VirtualKey.Insert, false, true);
            await Press(VirtualKey.Back, false, true); await Press(VirtualKey.Back, true, true); await Press(VirtualKey.Delete, true, true);
            foreach (var key in new[] { VirtualKey.B, VirtualKey.I, VirtualKey.U, VirtualKey.E, VirtualKey.L, VirtualKey.R, VirtualKey.J, VirtualKey.H, VirtualKey.M, VirtualKey.K, VirtualKey.Number1, VirtualKey.Number2, VirtualKey.Space }) { At(0, 3); await Press(key, true); }
            await Press(VirtualKey.Escape);
        });

        group = 3;
        // 4. The mouse. The places are of the text: 11 in, a character about 7 wide.
        await Case("click_words", b => b.Text = Words, async () => { for (double x = 12; x < 410; x += 11) { await Click(x, 16, 2); await Task.Delay(60); Note($"double {x}"); await Task.Delay(560); } });
        await Case("click_places", b => b.Text = Words, async () => { for (double x = 6; x < 416; x += 17) { await Click(x, 16, 1); await Task.Delay(560); Note($"click {x}"); } });
        await Case("click_lines", b => { b.AcceptsReturn = true; b.Text = Lines; b.TextWrapping = TextWrapping.Wrap; b.Width = 200; b.Height = 180; }, async () =>
        {
            foreach (int times in new[] { 2, 3, 4 }) foreach (double y in new[] { 16.0, 36, 56, 76, 96, 116, 136, 160 }) { await Click(60, y, times); await Task.Delay(60); Note($"{times} times {y}"); await Task.Delay(560); }
        });
        // Left of the text, where a click takes lines.
        await Case("click_beside", b => { b.AcceptsReturn = true; b.Text = Lines; b.TextWrapping = TextWrapping.Wrap; b.Width = 200; b.Height = 180; }, async () =>
        {
            foreach (int times in new[] { 1, 2, 3 }) foreach (double y in new[] { 16.0, 36, 56, 116 }) { await Click(6, y, times); await Task.Delay(60); Note($"beside {times} {y}"); await Task.Delay(560); }
            Script.MoveMouse(window, box, 6, 36); await Task.Delay(60);
            Script.MouseButton(window, box, 6, 36, true); await Task.Delay(400); Note("beside press");
            foreach (double y in new[] { 56.0, 116, 36, 16 }) { Script.MoveMouse(window, box, 6, y); await Task.Delay(60); Note($"beside drag {y}"); }
            Script.MouseButton(window, box, 6, 16, false); await Task.Delay(620); Note("beside up");
        });
        await Case("drag", b => b.Text = Words, async () =>
        {
            foreach (int times in new[] { 1, 2, 3 })
                foreach (bool on in new[] { true, false })
                {
                    double from = 150;
                    if (times > 1) await Click(from, 16, times - 1);
                    Script.MoveMouse(window, box, from, 16); await Task.Delay(60);
                    Script.MouseButton(window, box, from, 16, true); await Task.Delay(400); Note($"{times} press {from}");
                    for (int n = 1; n <= 8; n++) { Script.MoveMouse(window, box, from + (on ? 12 : -12) * n, 16); await Task.Delay(40); Note($"{times} drag {(on ? 12 : -12) * n}"); }
                    Script.MouseButton(window, box, from + (on ? 96 : -96), 16, false); await Task.Delay(620); Note("let go");
                }
        });
        await Case("drag_selected", b => b.Text = "alpha beta gamma delta", async () =>
        {
            At(6, 5); Script.MoveMouse(window, box, 62, 16); Script.MouseButton(window, box, 62, 16, true); await Task.Delay(700);
            for (int n = 1; n <= 10; n++) { Script.MoveMouse(window, box, 62 + 9 * n, 16); await Task.Delay(50); Note($"held {9 * n}"); }
            Script.MouseButton(window, box, 152, 16, false); await Task.Delay(300); Note("let go");
        });

        group = 4;
        // 5. Its menu.
        async Task Menu(string what)
        {
            await Key(VirtualKey.F10, false, true, false, 700);
            object? said = null;
            if (box.ContextFlyout is TextCommandBarFlyout flyout)
            {
                List<string> Of(IEnumerable<ICommandBarElement> all) => all.Select(one => one is AppBarButton b ? $"{b.Label}{(b.IsEnabled ? "" : " (off)")}{(b.Visibility == Visibility.Visible ? "" : " (gone)")} [{b.KeyboardAcceleratorTextOverride}]" : one.GetType().Name).ToList();
                said = new { open = flyout.IsOpen, primary = Of(flyout.PrimaryCommands), secondary = Of(flyout.SecondaryCommands) };
                flyout.Hide();
            }
            else said = new { other = box.ContextFlyout?.GetType().Name };
            await Task.Delay(300);
            box.Focus(FocusState.Keyboard);
            Note("menu " + what, said);
        }
        foreach (bool clip in new[] { false, true })
            await Case($"menu_{(clip ? "text" : "nothing")}_on_the_clipboard", _ => { }, async () =>
            {
                await Clip(clip ? "CLIP" : null);
                await Menu("empty"); await Type("abc"); await Menu("typed"); At(0, 2); await Menu("selected"); At(0, 3); await Menu("all selected");
                await Undo(1); await Menu("undone"); await Redo(1); box.IsReadOnly = true; await Menu("read-only"); At(0, 2); await Menu("read-only, selected");
            });

        // Each of its commands, chosen in the open menu.
        await Case("menu_chosen", _ => { }, async () =>
        {
            async Task Choose(string label)
            {
                await Key(VirtualKey.F10, false, true, false, 700);
                var flyout = (TextCommandBarFlyout)box.ContextFlyout;
                var one = flyout.PrimaryCommands.Concat(flyout.SecondaryCommands).OfType<AppBarButton>().FirstOrDefault(b => b.Label == label);
                if (one != null) ((IInvokeProvider)new AppBarButtonAutomationPeer(one).GetPattern(PatternInterface.Invoke)).Invoke();
                await Task.Delay(500);
                bool open = flyout.IsOpen, focused = box.FocusState != FocusState.Unfocused;
                flyout.Hide();
                await Task.Delay(200);
                Note("choose " + label, new { there = one != null, open, focused });
                box.Focus(FocusState.Keyboard);
            }
            await Clip("CLIP");
            await Type("abcdef");
            At(1, 2); await Choose("Copy"); await Choose("Cut"); await Choose("Paste"); await Choose("Undo"); await Choose("Redo"); await Choose("Select All"); await Choose("Paste");
        });
        // Where the right button puts the caret, inside and outside of a selection.
        await Case("click_right", b => b.Text = Words, async () =>
        {
            foreach (double x in new[] { 60.0, 200, 330 })
            {
                At(4, 20); await Click(x, 16, 1, true); await Task.Delay(500);
                bool open = box.ContextFlyout is { IsOpen: true };
                box.ContextFlyout?.Hide(); await Task.Delay(200);
                Note($"right {x}", new { open });
                box.Focus(FocusState.Keyboard);
            }
        });

        // 6. What a screen reader is told. The text service of Windows answers for the text, not WinUI, so nothing in this process
        // sees it: a client of its own asks, as a screen reader would.
        async Task<object?> Client(string ask)
        {
            string script = Path.Combine(folder, "client.ps1");
            File.WriteAllText(script, ClientBegin.Replace("HWND", hwnd.ToString()) + ask + ClientEnd, new System.Text.UTF8Encoding(true));
            var start = new System.Diagnostics.ProcessStartInfo("powershell.exe", $"-NoProfile -NonInteractive -ExecutionPolicy Bypass -File \"{script}\"")
                { RedirectStandardOutput = true, RedirectStandardError = true, UseShellExecute = false, CreateNoWindow = true, StandardOutputEncoding = System.Text.Encoding.UTF8 };
            using var client = System.Diagnostics.Process.Start(start)!;
            var said = client.StandardOutput.ReadToEndAsync();
            var wrong = client.StandardError.ReadToEndAsync();
            using var late = new System.Threading.CancellationTokenSource(30000);
            try { await client.WaitForExitAsync(late.Token); }
            catch (OperationCanceledException) { client.Kill(true); error = "late"; return null; }
            if ((await wrong).Length > 0) error = (await wrong)[..Math.Min(300, (await wrong).Length)];
            try { return JsonSerializer.Deserialize<JsonElement>(await said); } catch (JsonException) { error += " no JSON"; return await said; }
        }
        async Task Ask(string what, string ask) { var got = await Client(ask); Note(what, got); }
        await Case("told", b => { b.AcceptsReturn = true; b.Text = Lines; b.TextWrapping = TextWrapping.Wrap; b.Width = 200; b.Header = "Name"; b.PlaceholderText = "Empty"; b.Description = "Why"; b.MaxLength = 200; }, async () =>
        {
            At(6, 4);
            await Ask("element", "$c = $box.Current; @{ name = $c.Name; type = $c.ControlType.ProgrammaticName; class = $c.ClassName; help = $c.HelpText; focusable = $c.IsKeyboardFocusable; enabled = $c.IsEnabled; patterns = @($box.GetSupportedPatterns() | % ProgrammaticName | sort) }");
            await Ask("value", "@{ value = $value.Current.Value; read_only = $value.Current.IsReadOnly }");
            await Ask("ranges", "@{ all = $text.DocumentRange.GetText(-1); few = $text.DocumentRange.GetText(5); selected = @($text.GetSelection() | % { $_.GetText(-1) }); seen = @($text.GetVisibleRanges() | % { $_.GetText(-1) }); can = \"$($text.SupportedTextSelection)\" }");
            await Ask("units", """
                $all = @{}
                foreach ($unit in 'Character','Format','Word','Line','Paragraph','Page','Document') {
                    $u = [System.Windows.Automation.Text.TextUnit]$unit
                    $one = $text.GetSelection()[0].Clone(); $one.ExpandToEnclosingUnit($u); $around = $one.GetText(-1)
                    $one = $text.DocumentRange.Clone(); $one.ExpandToEnclosingUnit($u); $walk = @()
                    for ($n = 0; $n -lt 40; $n++) { $walk += $one.GetText(-1); if ($one.Move($u, 1) -eq 0) { break } }
                    $one = $text.DocumentRange.Clone(); $moved = $one.MoveEndpointByUnit('End', $u, -2)
                    $all[$unit] = @{ around = $around; walk = @($walk); moved = $moved; left = $one.GetText(-1) }
                }
                $all
                """);
            await Ask("find", """
                $range = $text.DocumentRange; $one = $range.FindText('LINE', $false, $true); $last = $range.FindText('line', $true, $false)
                @{ one = $one.GetText(-1); none = ($range.FindText('LINE', $false, $false) -eq $null); last_after_first = $last.CompareEndpoints('Start', $one, 'Start'); boxes = @($one.GetBoundingRectangles() | % { "$_" }) }
                """);
            await Ask("select a range", "$text.DocumentRange.FindText('longer', $false, $false).Select(); 1");
            await Ask("set", "$value.SetValue(\"one`r`ntwo`nthree\"); $value.Current.Value");
            await Undo(1);
            await Ask("set too long", "$value.SetValue('x' * 250); $value.Current.Value.Length");
            box.IsReadOnly = true;
            await Ask("set read-only", "try { $value.SetValue('no') } catch { $_.Exception.InnerException.GetType().Name }; $value.Current.Value.Length");
            box.IsReadOnly = false; box.IsEnabled = false;
            await Ask("set off", "try { $value.SetValue('no') } catch { $_.Exception.InnerException.GetType().Name }; $value.Current.Value.Length");
        });

        // 7. Two hundred edits, each of them one that a hand can do. The numbers are of a generator that the test repeats.
        foreach (uint seed in new uint[] { 1, 2, 3 })
        {
            group = 4 + (int)seed;
            await Case($"edits_{seed}", b => { b.AcceptsReturn = seed != 1; b.TextWrapping = seed == 3 ? TextWrapping.Wrap : TextWrapping.NoWrap; b.Width = 200; b.Height = seed == 1 ? double.NaN : 120; }, async () =>
            {
                uint random = seed;
                int Pick(int below) { random = random * 1664525u + 1013904223u; return (int)((ulong)random * (ulong)below >> 32); }
                await Clip("clip board");
                for (int n = 0; n < 200; n++)
                {
                    int kind = Pick(20);
                    if (kind < 7) await Type(new[] { "a", "bc", "d e", " ", "fgh", "i ", "Jk" }[Pick(7)]);
                    else if (kind == 7) await Press(VirtualKey.Enter);
                    else if (kind < 10) await Press(VirtualKey.Back, Pick(3) == 0);
                    else if (kind == 10) await Press(VirtualKey.Delete, Pick(3) == 0);
                    else if (kind < 14) await Press(new[] { VirtualKey.Left, VirtualKey.Right, VirtualKey.Home, VirtualKey.End, VirtualKey.Up, VirtualKey.Down }[Pick(6)], Pick(3) == 0, Pick(3) == 0);
                    else if (kind == 14) { await Key(VirtualKey.V, true, false, false, 80); Note("Ctrl+V"); }
                    else if (kind == 15) { int at = Pick(box.Text.Length + 1); At(at, Pick(Math.Min(6, box.Text.Length - at) + 1)); }
                    else if (kind < 19) await Press(VirtualKey.Z, true);
                    else await Press(VirtualKey.Y, true);
                }
            });
        }

        group = 8;
        // 8. Where words begin and end in other scripts, numbers, addresses and signs, and what one step of the caret is.
        string[] kinds =
        [
            "a... b -- c == d ?! ((x)) \"q\" 'r' it's 'tis",
            "a_b __c #tag @me $5 5% \u00a33 1,000 1.5e3 -7 a1b2 C++",
            "x/y/z c:\\dir\\f a@b.co http://x.y/z?q=1&r=2",
            "\u03b1 \u03b2\u03b3 \u0416\u044b \u05e9\u05dc\u05d5\u05dd \u05e2\u05d5\u05dc\u05dd \u0639\u0631\u0628\u064a \u0646\u0635 \u0e44\u0e17\u0e22\u0e04\u0e33 \ud55c\uad6d\uc5b4 \ub9d0",
            "\u30ab\u30bf\u30ab\u30ca \u3072\u3089\u304c\u306a \u6f22\u5b57\u304b\u306a\u4ea4\u3058\u308a\u6587 \uff46\uff55\uff4c\uff4c \uff21\uff11\u3002\u300c\u5f15\u7528\u300d\u3001",
            "a\u00a0b \u00a0 c\u200bd e\u2009f\u3000g h\u0009x  \u0009  y",
            "a\u2014b \u2013 c\u2026 \u201cq\u201d \u2018r\u2019 l\u2019eau x\u00adb \u00ab m \u00bb \u2022 \u00a9 \u20ac5",
        ];
        for (int n = 0; n < kinds.Length; n++)
        {
            int k = n;
            await Case($"words_{k}", b => b.Text = kinds[k], async () => { At(0, 0); for (int turn = 0; turn < 60 && box.SelectionStart < box.Text.Length; turn++) await Press(VirtualKey.Right, true); });
            await Case($"words_back_{k}", b => b.Text = kinds[k], async () => { At(kinds[k].Length, 0); for (int turn = 0; turn < 60 && box.SelectionStart > 0; turn++) await Press(VirtualKey.Left, true); });
        }
        const string Clusters = "e\u0301a \U0001f468\u200d\U0001f469\u200d\U0001f467 \U0001f1ff\U0001f1e6 \U0001f44d\U0001f3fd \u0e01\u0e33 \u1112\u1161\u11ab \u0928\u093f \u2764\ufe0f.";
        foreach (var (key, from) in new[] { (VirtualKey.Right, 0), (VirtualKey.Left, Clusters.Length), (VirtualKey.Delete, 0), (VirtualKey.Back, Clusters.Length) })
            await Case($"clusters_{key}", b => b.Text = Clusters, async () => { At(from, 0); for (int turn = 0; turn < Clusters.Length; turn++) await Press(key); });

        group = 9;
        // 9. Where the text ends, by pages, and how far the box scrolls to show the caret.
        const string Rows = "row 0\rrow 1\rrow 2\rrow 3\rrow 4\rrow 5\rrow 6\rrow 7\rrow 8\rrow 9\rrow 10\rrow 11\rrow 12\rrow 13\rrow 14\rrow 15\rrow 16\rrow 17\rrow 18\rrow 19";
        await Case("ends", b => { b.AcceptsReturn = true; b.Text = Lines; b.TextWrapping = TextWrapping.Wrap; b.Width = 200; b.Height = 180; }, async () =>
        {
            foreach (int from in new[] { 5, Lines.Length - 4 })
                foreach (bool shift in new[] { false, true })
                    foreach (var key in new[] { VirtualKey.Up, VirtualKey.Down, VirtualKey.PageUp, VirtualKey.PageDown }) { At(from, 0); await Press(key, false, shift); await Press(key, false, shift); }
            foreach (int from in new[] { 50, 20, 85 })
                foreach (var key in new[] { VirtualKey.PageUp, VirtualKey.PageDown }) { At(from, 0); await Press(key, true); await Press(key, true); At(from, 0); await Press(key, true, true); }
        });
        await Case("pages", b => { b.AcceptsReturn = true; b.Text = Rows; b.Width = 200; b.Height = 100; }, async () =>
        {
            At(4, 0);
            for (int n = 0; n < 6; n++) await Press(VirtualKey.PageDown);
            for (int n = 0; n < 6; n++) await Press(VirtualKey.PageUp);
            for (int n = 0; n < 8; n++) await Press(VirtualKey.Down);
            for (int n = 0; n < 8; n++) await Press(VirtualKey.Up);
            await Press(VirtualKey.End, true); await Press(VirtualKey.PageUp, true); await Press(VirtualKey.PageUp); await Press(VirtualKey.PageDown, true); await Press(VirtualKey.Home, true);
        });
        await Case("overtype", b => b.Text = "abcdef", async () =>
        {
            At(1, 0); await Press(VirtualKey.Insert); await Type("xyz"); await Undo(4); await Redo(4); At(1, 2); await Type("q"); await Type("r"); At(5, 0); await Type("stu"); await Press(VirtualKey.Back); await Paste("PP"); At(2, 0); await Paste("OO");
            await Press(VirtualKey.Insert); await Type("v"); await Undo(8);
        });
        await Case("overtype_lines", b => { b.AcceptsReturn = true; b.MaxLength = 8; b.Text = "ab\rcd\ref"; }, async () =>
        {
            At(0, 0); await Press(VirtualKey.Insert); await Type("wxyz"); At(3, 0); await Type("g"); await Press(VirtualKey.Enter); await Type("h");
        });
        await Case("reveal", b => { b.Text = Words + " " + Words; b.Width = 200; }, async () =>
        {
            await Press(VirtualKey.End); await Press(VirtualKey.Home);
            for (int n = 0; n < 34; n++) await Press(VirtualKey.Right);
            for (int n = 0; n < 24; n++) await Press(VirtualKey.Left);
            await Press(VirtualKey.End); await Type("abc def"); for (int n = 0; n < 12; n++) await Press(VirtualKey.Back);
            for (int n = 0; n < 8; n++) await Press(VirtualKey.Left, true);
            await Press(VirtualKey.Home, false, true);
        });
        foreach (string text in new[] { "alpha beta gamma", "\u05e9\u05dc\u05d5\u05dd \u05e2\u05d5\u05dc\u05dd abc" })
            await Case($"rtl_{(text[0] == 'a' ? "latin" : "hebrew")}", b => { b.FlowDirection = FlowDirection.RightToLeft; b.TextReadingOrder = TextReadingOrder.UseFlowDirection; b.Text = text; }, async () =>
            {
                At(3, 0);
                foreach (var key in new[] { VirtualKey.Left, VirtualKey.Left, VirtualKey.Right, VirtualKey.Home, VirtualKey.End }) await Press(key);
                foreach (var key in new[] { VirtualKey.Left, VirtualKey.Left, VirtualKey.Right }) await Press(key, true);
                At(6, 2); await Press(VirtualKey.Left); At(6, 2); await Press(VirtualKey.Right); At(6, 0); await Press(VirtualKey.Left, false, true);
                for (double x = 12; x < 160; x += 13) { await Click(x, 16, 1); await Task.Delay(560); Note($"click {x}"); }
            });

        group = 10;
        // 10. A finger.
        async Task Stay(double x, double y, int milliseconds) // Windows takes a finger away of which it hears nothing
        {
            for (; milliseconds > 0; milliseconds -= 40) { await Task.Delay(40); Script.Contact(window, box, x, y, Script.Finger.Move, false); }
        }
        async Task Tap(double x, double y, int times, int held = 60)
        {
            for (int n = 0; n < times; n++)
            {
                Script.Contact(window, box, x, y, Script.Finger.Down, false); if (held > 60) await Stay(x, y, held); else await Task.Delay(held);
                Script.Contact(window, box, x, y, Script.Finger.Up, false); await Task.Delay(70);
            }
        }
        await Case("tap", b => b.Text = Words, async () => { for (double x = 14; x < 400; x += 19) { await Tap(x, 16, 1); await Task.Delay(700); Note($"tap {x}"); } });
        await Case("tap_twice", b => b.Text = Words, async () => { for (double x = 14; x < 400; x += 38) { await Tap(x, 16, 2); await Task.Delay(700); Note($"tap twice {x}"); } });
        await Case("tap_held", b => b.Text = Words, async () => { foreach (double x in new[] { 30.0, 150, 235 }) { await Tap(x, 16, 1, 1200); await Task.Delay(500); bool open = box.ContextFlyout?.IsOpen ?? false; box.ContextFlyout?.Hide(); await Task.Delay(300); Note($"hold {x}", new { open }); } });
        await Case("tap_lines", b => { b.AcceptsReturn = true; b.Text = Lines; b.TextWrapping = TextWrapping.Wrap; b.Width = 200; b.Height = 90; }, async () =>
        {
            foreach (double y in new[] { 16.0, 36, 56, 76 }) { await Tap(60, y, 1); await Task.Delay(700); Note($"tap at {y}"); }
            Script.Contact(window, box, 60, 80, Script.Finger.Down, false);
            for (int n = 1; n <= 10; n++) { await Task.Delay(16); Script.Contact(window, box, 60, 80 - 5 * n, Script.Finger.Move, false); }
            await Stay(60, 30, 200); Script.Contact(window, box, 60, 30, Script.Finger.Up, false); await Task.Delay(900); Note("pan 50");
        });
        Save();
    }
}
