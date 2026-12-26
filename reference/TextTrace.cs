using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Linq;
using System.Text.Json;
using System.Threading.Tasks;
using Microsoft.UI.Xaml;
using Microsoft.UI.Xaml.Controls;
using Microsoft.UI.Xaml.Media;
using Windows.ApplicationModel.DataTransfer;
using Windows.System;
using WinRT.Interop;

namespace Reference;

/// <summary>What a real TextBox does with keys, a mouse, a finger, the clipboard and a program: after each step the text, what is selected,
/// where the caret and the text stand, what the box told, and whether it can undo. Much of this is decided in the text services of Windows,
/// whose source is not published. ui/controls/text_box.c is held to it. Places are in units from the corner of the box.</summary>
public static class TextTrace
{
    private const string Mixed = "The quick  brown fox, don't stop 3.14 (now) a_b na\u00EFve \u65E5\u672C\u8A9E \u30AB\u30CA \U0001F600\U0001F600 e\u0301nd.";
    private const string Lines = "First line of the text\rSecond, a longer line that wraps at the edge of the box\r\rFourth\rFifth line";

    private sealed class Run
    {
        public readonly TextBox Box;
        public readonly List<object> Steps = new();
        private readonly Window _window;
        private readonly List<string> _told = new();
        private readonly Stopwatch _clock = Stopwatch.StartNew();

        public Run(Window window, TextBox box)
        {
            _window = window;
            Box = box;
            box.BeforeTextChanging += (_, e) => _told.Add("before:" + e.NewText);
            box.TextChanging += (_, _) => _told.Add("changing");
            box.TextChanged += (_, _) => _told.Add("changed");
            box.SelectionChanging += (_, e) => _told.Add($"selecting:{e.SelectionStart}:{e.SelectionLength}");
            box.SelectionChanged += (_, _) => _told.Add("selected");
            box.Paste += (_, _) => _told.Add("paste");
            box.CuttingToClipboard += (_, _) => _told.Add("cut");
            box.CopyingToClipboard += (_, _) => _told.Add("copy");
            box.ContextMenuOpening += (_, _) => _told.Add("menu");
        }

        private ScrollViewer? Scroll => Find(Box, "ContentElement") as ScrollViewer;
        private static double Two(double value) => Math.Round(value, 2);
        private string Now() => $"{Box.Text}|{Box.SelectionStart}|{Box.SelectionLength}|{Scroll?.HorizontalOffset}|{Scroll?.VerticalOffset}|{_told.Count}";

        /// <summary>Does it, waits until nothing has changed for 120 ms, and keeps what is then there.</summary>
        public async Task Step(string act, Func<Task> what)
        {
            _told.Clear();
            string error = "";
            try { await what(); } catch (Exception wrong) when (act.StartsWith("set ")) { error = wrong.GetType().Name; }
            double began = _clock.Elapsed.TotalMilliseconds, moved = began;
            for (string last = Now(); _clock.Elapsed.TotalMilliseconds - began < 2500 && _clock.Elapsed.TotalMilliseconds - moved < 120;)
            {
                await Task.Delay(20);
                if (Now() is var now && now != last) (last, moved) = (now, _clock.Elapsed.TotalMilliseconds);
            }
            Steps.Add(new { act, error, told = _told.ToArray(), state = State() });
        }

        public Task Set(string what, Action act) => Step("set " + what, () => { act(); return Task.CompletedTask; });

        private object State()
        {
            Box.UpdateLayout();
            int at = Box.SelectionStart, end = at + Box.SelectionLength;
            double[] Caret(int index)
            {
                if (Box.Text.Length == 0) return Array.Empty<double>();
                var r = index < Box.Text.Length ? Box.GetRectFromCharacterIndex(index, false) : Box.GetRectFromCharacterIndex(index - 1, true);
                return new[] { Two(r.X), Two(r.Y), Two(r.Height) };
            }
            var scroll = Scroll;
            return new
            {
                text = Box.Text, start = at, length = Box.SelectionLength, undo = Box.CanUndo, redo = Box.CanRedo, paste = Box.CanPasteClipboardContent,
                from = Caret(at), to = Caret(end), offset = new[] { Two(scroll?.HorizontalOffset ?? 0), Two(scroll?.VerticalOffset ?? 0) },
                extent = new[] { Two(scroll?.ExtentWidth ?? 0), Two(scroll?.ExtentHeight ?? 0) }, viewport = new[] { Two(scroll?.ViewportWidth ?? 0), Two(scroll?.ViewportHeight ?? 0) },
                size = new[] { Two(Box.ActualWidth), Two(Box.ActualHeight) }, clear = (Find(Box, "DeleteButton") as FrameworkElement)?.Visibility == Visibility.Visible,
                focus = Box.FocusState != FocusState.Unfocused,
            };
        }

        public IntPtr Handle => WindowNative.GetWindowHandle(_window);

        public Task Key(VirtualKey key, bool ctrl = false, bool shift = false)
        {
            Script.SendKeyChord(Handle, (ushort)key, ctrl, "text_key", shift);
            return Task.CompletedTask;
        }

        public Task Keys(string named)
        {
            var parts = named.Split('-');
            return Key(Enum.Parse<VirtualKey>(parts[^1]), parts.Contains("Ctrl"), parts.Contains("Shift"));
        }

        public async Task Type(string text)
        {
            foreach (var rune in text.EnumerateRunes())
            {
                Script.SendText(Handle, rune.ToString());
                await Task.Delay(25);
            }
        }

        /// <summary>The middle of a character as the box shows it now. GetRectFromCharacterIndex knows neither the padding nor the scrolling.</summary>
        public double[] Middle(int index)
        {
            Box.UpdateLayout();
            var a = Box.GetRectFromCharacterIndex(index, false);
            var b = Box.GetRectFromCharacterIndex(index, true);
            double left = Box.BorderThickness.Left + Box.Padding.Left, top = Box.BorderThickness.Top + Box.Padding.Top;
            return new[] { (a.X + b.X) / 2 + left - (Scroll?.HorizontalOffset ?? 0), a.Y + a.Height / 2 + top - (Scroll?.VerticalOffset ?? 0) };
        }

        public async Task Click(double x, double y, int count = 1, bool shift = false, bool right = false)
        {
            if (shift) Script.Hold(VirtualKey.Shift, true);
            try
            {
                for (int i = 0; i < count; i++)
                {
                    Script.MouseButton(_window, Box, x, y, true, right);
                    await Task.Delay(30);
                    Script.MouseButton(_window, Box, x, y, false, right);
                    if (i + 1 < count) await Task.Delay(50);
                }
            }
            finally { if (shift) Script.Hold(VirtualKey.Shift, false); }
        }

        public async Task Drag(double x, double y, double tox, double toy, int clicks = 1, int hold = 0, bool release = true)
        {
            if (clicks > 1) { await Click(x, y, clicks - 1); await Task.Delay(50); }
            Script.MouseButton(_window, Box, x, y, true);
            for (int i = 1; i <= 8; i++)
            {
                await Task.Delay(20);
                Script.MoveMouse(_window, Box, x + (tox - x) * i / 8, y + (toy - y) * i / 8);
            }
            await Task.Delay(40 + hold);
            if (release) Script.MouseButton(_window, Box, tox, toy, false);
        }

        public async Task Wheel(int delta)
        {
            Script.MoveMouse(_window, Box, Box.ActualWidth / 2, Box.ActualHeight / 2);
            await Task.Delay(60);
            Script.SendWheel(_window, Box, delta, false);
            await Task.Delay(300);
        }

        public async Task Finger(double x, double y, double tox, double toy, int held = 30)
        {
            Script.Contact(_window, Box, x, y, Script.Finger.Down, false);
            for (var since = Stopwatch.StartNew(); since.ElapsedMilliseconds < held;) // Windows gives up a contact that says nothing for 100 ms
            {
                await Task.Delay(16);
                Script.Contact(_window, Box, x, y, Script.Finger.Move, false);
            }
            for (int i = 1; i <= 8 && (tox != x || toy != y); i++)
            {
                Script.Contact(_window, Box, x + (tox - x) * i / 8, y + (toy - y) * i / 8, Script.Finger.Move, false);
                await Task.Delay(16);
            }
            Script.Contact(_window, Box, tox, toy, Script.Finger.Up, false);
        }

        /// <summary>What the two menus of the box hold, and which of them is open.</summary>
        public void Menus(string act)
        {
            object Of(Microsoft.UI.Xaml.Controls.Primitives.FlyoutBase? menu)
            {
                string One(ICommandBarElement one) => one is AppBarButton button ? $"{button.Label}|{(button.IsEnabled ? "on" : "off")}|{(button.Icon as SymbolIcon)?.Symbol.ToString() ?? ""}|{string.Join("+", button.KeyboardAccelerators.Select(key => key.Modifiers + "-" + key.Key))}|{button.KeyboardAcceleratorTextOverride}" : one.GetType().Name;
                var bar = menu as CommandBarFlyout;
                return new { type = menu?.GetType().Name ?? "", open = menu?.IsOpen ?? false, primary = bar?.PrimaryCommands.Select(One).ToArray(), secondary = bar?.SecondaryCommands.Select(One).ToArray() };
            }
            var popups = VisualTreeHelper.GetOpenPopupsForXamlRoot(Box.XamlRoot).Select(popup =>
            {
                var child = popup.Child as FrameworkElement;
                var at = child?.TransformToVisual(Box).TransformPoint(new Windows.Foundation.Point(0, 0)) ?? default;
                return new { child = child?.GetType().Name ?? "", at = new[] { Two(at.X), Two(at.Y), Two(child?.ActualWidth ?? 0), Two(child?.ActualHeight ?? 0) } };
            }).ToArray();
            Steps.Add(new { act, context = Of(Box.ContextFlyout), selection = Of(Box.SelectionFlyout), popups });
        }

        public async Task Close()
        {
            Box.ContextFlyout?.Hide();
            Box.SelectionFlyout?.Hide();
            await Task.Delay(400);
        }
    }

    private static DependencyObject? Find(DependencyObject root, string name)
    {
        for (int i = 0; i < VisualTreeHelper.GetChildrenCount(root); i++)
        {
            var child = VisualTreeHelper.GetChild(root, i);
            if (child is FrameworkElement element && element.Name == name) return element;
            if (Find(child, name) is { } found) return found;
        }
        return null;
    }

    private static void Copy(string text)
    {
        var package = new DataPackage();
        package.SetText(text);
        Clipboard.SetContent(package);
        Clipboard.Flush();
    }

    public static async Task RunAsync(Window window, Grid canvas, string folder, int part)
    {
        var runs = new List<object>();
        double scale = canvas.XamlRoot.RasterizationScale;
        void Save() => File.WriteAllText(Path.Combine(folder, "text-trace.json"), JsonSerializer.Serialize(new { scale, runs }));

        async Task With(string name, Action<TextBox> set, Func<Run, Task> script)
        {
            var box = new TextBox
            {
                Width = 200, FontFamily = new FontFamily("ms-appx:///fonts/selawk.ttf#Selawik"), Language = "en-US",
                HorizontalAlignment = HorizontalAlignment.Left, VerticalAlignment = VerticalAlignment.Top, Margin = new Thickness(60),
            };
            set(box);
            var other = new Button { Content = "Other", HorizontalAlignment = HorizontalAlignment.Right, VerticalAlignment = VerticalAlignment.Bottom };
            canvas.Children.Add(box);
            canvas.Children.Add(other);
            await Task.Delay(250);
            box.Focus(FocusState.Programmatic);
            await Task.Delay(80);
            var run = new Run(window, box);
            string failed = "";
            try
            {
                await run.Step("shown", () => Task.CompletedTask);
                await script(run);
            }
            catch (Exception wrong) { failed = wrong.ToString(); }
            runs.Add(new
            {
                name, failed, width = double.IsNaN(box.Width) ? 0 : box.Width, height = double.IsNaN(box.Height) ? 0 : box.Height, returns = box.AcceptsReturn, wrapping = box.TextWrapping.ToString(), most = box.MaxLength,
                casing = box.CharacterCasing.ToString(), only_read = box.IsReadOnly, mirrored = box.FlowDirection == FlowDirection.RightToLeft, steps = run.Steps,
            });
            Save();
            await run.Close();
            canvas.Children.Remove(box);
            canvas.Children.Remove(other);
            Script.MoveMouse(window, canvas, 8, 8);
            await Task.Delay(80);
        }

        void Multi(TextBox box)
        {
            box.AcceptsReturn = true;
            box.TextWrapping = TextWrapping.Wrap;
            box.Height = 90;
            box.Text = Lines;
        }

        async Task All(Run run, string keys)
        {
            foreach (string key in keys.Split(' ')) await run.Step(key, () => run.Keys(key));
        }

        static string Times(string key, int count) => string.Join(' ', Enumerable.Repeat(key, count));

        if (part == 1) // the keys in one line
        {
            await With("words right", box => box.Text = Mixed, async run => { await All(run, "Ctrl-Home " + Times("Ctrl-Right", 20)); await All(run, Times("Ctrl-Left", 20)); });
            await With("words selected", box => box.Text = Mixed, async run => { await All(run, "Home " + Times("Ctrl-Shift-Right", 5) + " Ctrl-Shift-Left Shift-Right Shift-Left Right"); await All(run, "End " + Times("Ctrl-Shift-Left", 5) + " Left"); });
            await With("letters", box => box.Text = "a\U0001F600e\u0301\u65E5\U0001F469\u200D\U0001F469\u200D\U0001F467b", async run => { await All(run, "Home " + Times("Right", 7) + " " + Times("Left", 7) + " End " + Times("Back", 8)); });
            await With("letters away", box => box.Text = "a\U0001F600e\u0301\u65E5\U0001F469\u200D\U0001F469\u200D\U0001F467b", async run => await All(run, "Home " + Times("Delete", 7)));
            await With("words away", box => box.Text = Mixed, async run => { await All(run, "Home " + Times("Ctrl-Delete", 4) + " End " + Times("Ctrl-Back", 6)); });
            await With("ends", box => box.Text = "one two three", async run => await All(run, "Home Left End Right Shift-Home Shift-End Home Shift-End Left Shift-Home Right Ctrl-A Left Ctrl-A Right Ctrl-A Up Ctrl-A Down Up Down PageUp PageDown Ctrl-Up Ctrl-Down Ctrl-Home Ctrl-Shift-End Ctrl-Shift-Home"));
            await With("others", box => box.Text = "one two", async run =>
            {
                await All(run, "Home Ctrl-Shift-Right Ctrl-C End Ctrl-V Ctrl-X Ctrl-Z Ctrl-Shift-Z Ctrl-Y Home Shift-Right Ctrl-Insert Shift-Insert Shift-Right Shift-Delete Ctrl-Z Enter Escape");
                await run.Step("Insert", () => run.Keys("Insert"));
                await run.Step("type xy", () => run.Type("xy"));
                await All(run, "Insert Ctrl-B Ctrl-I Ctrl-U Ctrl-E Ctrl-L Ctrl-R Ctrl-J Ctrl-H Ctrl-M Ctrl-Shift-A Ctrl-Shift-C Ctrl-Shift-X Ctrl-Shift-V Tab");
            });
            await With("mirrored", box => { box.FlowDirection = FlowDirection.RightToLeft; box.Text = "\u05E9\u05DC\u05D5\u05DD abc \u05E2\u05D5\u05DC\u05DD"; }, async run => await All(run, "Home " + Times("Left", 6) + " " + Times("Right", 3) + " End Ctrl-Right Ctrl-Left Ctrl-Left Shift-Left Shift-Right"));
        }
        else if (part == 2) // more than one line
        {
            await With("lines", Multi, async run =>
            {
                await All(run, "Ctrl-Home End Down Down Down Down Down Down Up Up Up Up Up Up Down Home End Right Right Left Home Up Down End Down Home");
                await All(run, "Ctrl-End Up Home Shift-Up Shift-Up Shift-Down Ctrl-Up Ctrl-Up Ctrl-Down Ctrl-Down Ctrl-Shift-Up Ctrl-Shift-Down Ctrl-Home PageDown PageDown PageUp PageUp Shift-PageDown Shift-PageUp");
            });
            await With("edits in lines", Multi, async run =>
            {
                await All(run, "Ctrl-Home Down Enter Back Back Enter Shift-Enter Ctrl-Enter Delete End Delete Tab");
                await run.Step("paste lines", async () => { run.Box.Focus(FocusState.Programmatic); Copy("one\r\ntwo\nthree\rfour"); await Task.Delay(60); await run.Keys("Ctrl-V"); });
                await run.Set("text one\\r\\ntwo\\nthree", () => run.Box.Text = "one\r\ntwo\nthree");
                await run.Set("all selected", () => run.Box.SelectAll());
                await run.Step("Ctrl-C", () => run.Keys("Ctrl-C"));
                string held = await Clipboard.GetContent().GetTextAsync();
                run.Steps.Add(new { act = "clipboard", held });
            });
            await With("returns without wrap", box => { box.AcceptsReturn = true; box.Height = 70; box.Text = Lines; }, async run => await All(run, "Ctrl-Home Down End Home Down Down Down Up PageDown PageUp"));
            await With("wrap without returns", box => { box.TextWrapping = TextWrapping.Wrap; box.Text = "a longer line that wraps at the edge of the box, twice at least"; }, async run =>
            {
                await All(run, "Home Down End Down Up Enter");
                await run.Step("paste lines", async () => { Copy("one\r\ntwo"); await Task.Delay(60); await run.Keys("Ctrl-V"); });
            });
            await With("typed at the edge", box => { box.AcceptsReturn = true; box.TextWrapping = TextWrapping.Wrap; box.Height = 70; }, async run =>
            {
                foreach (string word in "a line that is long enough to wrap and to go below the lower edge of the box, word by word".Split(' ')) await run.Step("type " + word, () => run.Type(word + " "));
                await run.Step("type      ", () => run.Type("          "));
            });
        }
        else if (part == 3) // the mouse
        {
            await With("clicks", box => { box.Width = 540; box.Text = Mixed; }, async run =>
            {
                foreach (int index in new[] { 0, 5, 9, 10, 13, 20, 24, 26, 33, 35, 39, 43, 47, 52, 53, 56, 59, 67, 70 })
                {
                    var at = run.Middle(index);
                    await run.Step($"click {index}", () => run.Click(at[0] - 1, at[1]));
                    await Task.Delay(600);
                    at = run.Middle(index);
                    await run.Step($"click {index} x2", () => run.Click(at[0], at[1], 2));
                    await Task.Delay(500);
                }
                var middle = run.Middle(13);
                await run.Step("click 13 x3", () => run.Click(middle[0], middle[1], 3)); await Task.Delay(500);
                await run.Step("click 13 x4", () => run.Click(middle[0], middle[1], 4)); await Task.Delay(500);
                await run.Step("click 13", () => run.Click(middle[0], middle[1])); await Task.Delay(500);
                var later = run.Middle(26);
                await run.Step("Shift-click 26", () => run.Click(later[0], later[1], 1, true)); await Task.Delay(500);
                await run.Step("Shift-click 5", async () => { var at = run.Middle(5); await run.Click(at[0], at[1], 1, true); });
                await run.Step("Shift-Right", () => run.Keys("Shift-Right"));
            });
            await With("drags", box => { box.Width = 540; box.Text = Mixed; }, async run =>
            {
                async Task One(int from, int to, int clicks)
                {
                    var a = run.Middle(from); var b = run.Middle(to);
                    await run.Step($"drag {from} {to} x{clicks}", () => run.Drag(a[0], a[1], b[0], b[1], clicks)); await Task.Delay(500);
                    await run.Step("Shift-Right", () => run.Keys("Shift-Right"));
                }
                await One(5, 23, 1); await One(23, 5, 1); await One(12, 23, 2); await One(23, 12, 2); await One(12, 13, 2); await One(6, 17, 3);
                await run.Step("drag above", () => run.Drag(run.Middle(20)[0], run.Middle(20)[1], run.Middle(8)[0], -20)); await Task.Delay(500);
                await run.Step("drag below", () => run.Drag(run.Middle(20)[0], run.Middle(20)[1], run.Middle(8)[0], 60)); await Task.Delay(500);
                // The selected text itself, dragged.
                await run.Set("selection 4 5", () => run.Box.Select(4, 5));
                await run.Step("drag selected 6 23", () => run.Drag(run.Middle(6)[0], run.Middle(6)[1], run.Middle(23)[0], run.Middle(23)[1])); await Task.Delay(500);
                await run.Set("selection 4 5", () => run.Box.Select(4, 5));
                await run.Step("click in selected 6", () => run.Click(run.Middle(6)[0], run.Middle(6)[1]));
            });
            await With("clicks in lines", Multi, async run =>
            {
                await run.Step("click 3", () => run.Click(run.Middle(3)[0], run.Middle(3)[1])); await Task.Delay(500);
                await run.Step("click right of the first", () => run.Click(190, run.Middle(3)[1])); await Task.Delay(500);
                await run.Step("click below", () => run.Click(60, 88)); await Task.Delay(500);
                await run.Set("start", () => run.Box.Select(0, 0));
                foreach (int count in new[] { 2, 3, 4 }) { await run.Step($"click 30 x{count}", () => run.Click(run.Middle(30)[0], run.Middle(30)[1], count)); await Task.Delay(500); }
                await run.Step("drag 3 30", () => run.Drag(run.Middle(3)[0], run.Middle(3)[1], run.Middle(30)[0], run.Middle(30)[1])); await Task.Delay(500);
                await run.Step("drag 3 30 x3", () => run.Drag(run.Middle(3)[0], run.Middle(3)[1], run.Middle(30)[0], run.Middle(30)[1], 3)); await Task.Delay(500);
                await run.Step("drag out below, held", () => run.Drag(40, 20, 60, 130, 1, 1200)); await Task.Delay(500);
                await run.Step("drag out above, held", () => run.Drag(40, 60, 60, -40, 1, 1200));
            });
            await With("drag out of a line, held", box => box.Text = Mixed, async run =>
            {
                await run.Set("start", () => run.Box.Select(0, 0));
                await run.Step("drag right 400", () => run.Drag(60, 16, 230, 16, 1, 400)); await Task.Delay(500);
                await run.Step("drag right 1200", () => run.Drag(60, 16, 260, 16, 1, 1200)); await Task.Delay(500);
                await run.Step("drag left 1200", () => run.Drag(100, 16, -60, 16, 1, 1200));
            });
        }
        else if (part == 4) // what a box refuses: length, casing, and a program that says no
        {
            async Task Fill(Run run, bool program = true)
            {
                await run.Step("type abcdefgh", () => run.Type("abcdefgh"));
                await run.Step("Home", () => run.Keys("Home"));
                await run.Step("type Z", () => run.Type("Z"));
                await run.Set("selection 1 2", () => run.Box.Select(1, 2));
                await run.Step("type \u00DF\u0131XY", () => run.Type("\u00DF\u0131XY"));
                foreach (string held in new[] { "123456789", "\U0001F600\U0001F600\U0001F600", "e\u0301e\u0301e\u0301", "a\r\nb\r\nc", "\u01C6\uFB01i\u0130\u03C3\u03C2" })
                {
                    await run.Set("text ab", () => run.Box.Text = "ab");
                    await run.Set("selection 1 0", () => run.Box.Select(1, 0));
                    await run.Step("paste " + held, async () => { Copy(held); await Task.Delay(60); await run.Keys("Ctrl-V"); });
                    await run.Step("Ctrl-Z", () => run.Keys("Ctrl-Z"));
                }
                if (!program) return;
                await run.Set("text by the program", () => run.Box.Text = "Longer Than It May Be");
                await run.Set("selection 2 3", () => run.Box.Select(2, 3));
                await run.Set("selected text by the program", () => run.Box.SelectedText = "Inserted Text");
                await run.Step("type q", () => run.Type("q"));
                await run.Step("Back", () => run.Keys("Back"));
            }
            await With("most 5", box => box.MaxLength = 5, run => Fill(run));
            await With("most 6 in lines", box => { box.AcceptsReturn = true; box.Height = 80; box.MaxLength = 6; }, run => Fill(run));
            await With("upper", box => box.CharacterCasing = CharacterCasing.Upper, run => Fill(run));
            await With("lower", box => box.CharacterCasing = CharacterCasing.Lower, run => Fill(run));
            await With("casing changed", box => box.Text = "Some Text", async run =>
            {
                await run.Set("upper", () => run.Box.CharacterCasing = CharacterCasing.Upper);
                await run.Step("type ab", () => run.Type("ab"));
                await run.Set("lower", () => run.Box.CharacterCasing = CharacterCasing.Lower);
                await run.Step("type AB", () => run.Type("AB"));
                await run.Set("normal", () => run.Box.CharacterCasing = CharacterCasing.Normal);
            });
            await With("digits only", box => box.BeforeTextChanging += (_, e) => e.Cancel = e.NewText.Any(one => !char.IsAsciiDigit(one)), async run =>
            {
                await run.Step("type 12a3", () => run.Type("12a3"));
                await run.Step("Ctrl-Z", () => run.Keys("Ctrl-Z"));
                await run.Set("selection 1 1", () => run.Box.Select(1, 1));
                await run.Step("type x", () => run.Type("x"));
                await run.Step("paste 45b", async () => { Copy("45b"); await Task.Delay(60); await run.Keys("Ctrl-V"); });
                await run.Step("paste 45", async () => { Copy("45"); await Task.Delay(60); await run.Keys("Ctrl-V"); });
                await run.Set("text 9z", () => run.Box.Text = "9z");
                await run.Set("text 77", () => run.Box.Text = "77");
                await run.Step("Ctrl-Z", () => run.Keys("Ctrl-Z"));
            });
            await With("read only", box => { box.Text = "one two"; box.IsReadOnly = true; }, async run =>
            {
                await run.Step("type a", () => run.Type("a"));
                await All(run, "End Back Delete Ctrl-A Ctrl-C Ctrl-X Ctrl-V Delete Ctrl-Back Enter Ctrl-Z Home Shift-Right");
                await run.Set("text by the program", () => run.Box.Text = "three");
                await run.Set("selected text by the program", () => { run.Box.Select(0, 1); run.Box.SelectedText = "T"; });
            });
        }
        else if (part == 5) // undo
        {
            async Task Back(Run run, int most = 40)
            {
                for (int i = 0; i < most && run.Box.CanUndo; i++) await run.Step("Ctrl-Z", () => run.Keys("Ctrl-Z"));
                for (int i = 0; i < most && run.Box.CanRedo; i++) await run.Step("Ctrl-Y", () => run.Keys("Ctrl-Y"));
            }
            async Task Typed(Run run, params string[] acts)
            {
                foreach (string act in acts)
                    await run.Step(act.StartsWith("type ") ? act : act, () => act.StartsWith("type ") ? run.Type(act[5..]) : act == "wait" ? Task.Delay(2500) : act.StartsWith("paste ") ? Pasted(run, act[6..]) : run.Keys(act));
                await Back(run);
            }
            async Task Pasted(Run run, string text) { Copy(text); await Task.Delay(60); await run.Keys("Ctrl-V"); }
            await With("undo words", _ => { }, run => Typed(run, "type hello world, again"));
            await With("undo after a wait", _ => { }, run => Typed(run, "type hello", "wait", "type there"));
            await With("undo after a move", _ => { }, run => Typed(run, "type hello", "Left", "Right", "type there", "Home", "type A"));
            await With("undo deletes", box => box.Text = "one two three four", run => Typed(run, "End", "Back", "Back", "Back", "Left", "Back", "Back", "Home", "Delete", "Delete", "Ctrl-Delete", "Ctrl-Back"));
            await With("undo a mix", box => box.Text = "start", run => Typed(run, "End", "type ab", "Back", "type cd", "Back", "Back", "type e", "Shift-Home", "type new", "Ctrl-A", "Back", "type end"));
            await With("undo the clipboard", box => box.Text = "one two", run => Typed(run, "Home", "Ctrl-Shift-Right", "Ctrl-X", "End", "Ctrl-V", "Ctrl-V", "paste more", "type x", "Ctrl-A", "Ctrl-V"));
            await With("undo lines", box => { box.AcceptsReturn = true; box.Height = 80; }, run => Typed(run, "type one", "Enter", "type two", "Enter", "Enter", "type three", "Back", "Back"));
            await With("a new edit after an undo", _ => { }, run => Typed(run, "type one", "Left", "type X", "Ctrl-Z", "type Y", "Ctrl-Y"));
            await With("undo and the program", _ => { }, async run =>
            {
                await run.Step("type one", () => run.Type("one"));
                await run.Set("text two", () => run.Box.Text = "two");
                await run.Step("Ctrl-Z", () => run.Keys("Ctrl-Z"));
                await run.Step("End", () => run.Keys("End"));
                await run.Step("type X", () => run.Type("X"));
                await run.Set("selected text", () => run.Box.SelectedText = "program");
                await run.Step("type Y", () => run.Type("Y"));
                await Back(run);
                await run.Set("same text", () => run.Box.Text = run.Box.Text);
                await run.Set("undo history away", () => run.Box.ClearUndoRedoHistory());
            });
            await With("undo the clear button", box => box.Width = 200, async run =>
            {
                await run.Step("type one two", () => run.Type("one two"));
                await run.Step("clear", () => run.Click(184, 16));
                await Back(run);
            });
            await With("how much is kept", _ => { }, async run =>
            {
                await run.Step("150 edits", async () =>
                {
                    for (int i = 0; i < 150; i++) { Script.SendText(run.Handle, i % 2 == 0 ? "a" : "b"); await run.Keys("Left"); await run.Keys("Right"); await Task.Delay(25); }
                });
                int count = 0;
                while (run.Box.CanUndo && count < 200) { run.Box.Undo(); count++; await Task.Delay(8); }
                await run.Set($"undone {count}", () => { });
            });
        }
        else if (part == 6) // where the text stands
        {
            await With("typed beyond the edge", _ => { }, async run =>
            {
                foreach (char one in "The quick brown fox jumps over it") await run.Step("type " + one, () => run.Type(one.ToString()));
                await All(run, Times("Left", 30) + " Home End Home Ctrl-Right Ctrl-Right Ctrl-Right Ctrl-Right Ctrl-Right Ctrl-Right End " + Times("Back", 6));
            });
            await With("wheel in lines", Multi, async run =>
            {
                await run.Set("start", () => run.Box.Select(0, 0));
                foreach (int delta in new[] { -120, -120, -120, 120, -30, 120, 120 }) await run.Step($"wheel {delta}", () => run.Wheel(delta));
                await All(run, "Down Ctrl-End Ctrl-Home");
            });
            await With("wheel in a line", box => box.Text = Mixed, async run => { foreach (int delta in new[] { -120, 120 }) await run.Step($"wheel {delta}", () => run.Wheel(delta)); });
            await With("a finger in lines", Multi, async run =>
            {
                await run.Set("start", () => run.Box.Select(0, 0));
                await run.Step("finger up 40", () => run.Finger(100, 70, 100, 30)); await Task.Delay(700);
                await run.Step("finger down 40", () => run.Finger(100, 30, 100, 70));
            });
            foreach (var align in new[] { TextAlignment.Center, TextAlignment.Right, TextAlignment.Justify })
                await With("aligned " + align, box => { box.TextAlignment = align; box.Text = "short"; }, async run =>
                {
                    await All(run, "Home End");
                    await run.Set("long", () => run.Box.Text = Mixed);
                    await All(run, "Home End");
                });
            await With("focus and the place", box => box.Text = Mixed, async run =>
            {
                await All(run, "End Tab");
                await run.Step("Shift-Tab", () => run.Keys("Shift-Tab"));
                await run.Set("focus by the program", () => run.Box.Focus(FocusState.Programmatic));
            });
        }
        else if (part == 7) // the menus, and a finger
        {
            async Task Open(Run run, string name)
            {
                await run.Step("menu " + name, () => run.Click(40, 16, 1, false, true));
                await Task.Delay(500);
                run.Menus("menus " + name);
                await run.Close();
            }
            await With("the menu", _ => { }, async run =>
            {
                Clipboard.Clear(); await Task.Delay(100);
                await Open(run, "empty, nothing to paste");
                Copy("held"); await Task.Delay(100);
                await Open(run, "empty");
                await run.Step("type one two", () => run.Type("one two"));
                await Open(run, "with text");
                await run.Set("all selected", () => run.Box.SelectAll());
                await Open(run, "all selected");
                await run.Set("selection 0 3", () => run.Box.Select(0, 3));
                await run.Step("menu beside the selection", () => run.Click(90, 16, 1, false, true)); await Task.Delay(500); run.Menus("menus beside the selection"); await run.Close();
                await run.Step("Ctrl-Z", () => run.Keys("Ctrl-Z"));
                await Open(run, "after an undo");
                run.Box.IsReadOnly = true;
                await run.Set("text one two", () => run.Box.Text = "one two");
                await Open(run, "read only");
                await run.Set("selection 0 3", () => run.Box.Select(0, 3));
                await Open(run, "read only, selected");
                run.Box.IsReadOnly = false;
                await run.Set("focus", () => run.Box.Focus(FocusState.Keyboard));
                await run.Step("Shift-F10", () => run.Keys("Shift-F10")); await Task.Delay(500); run.Menus("menus by Shift-F10"); await run.Close();
                await run.Step("Application", () => run.Keys("Application")); await Task.Delay(500); run.Menus("menus by the menu key");
                await run.Step("Down", () => run.Keys("Down")); await run.Step("Escape", () => run.Keys("Escape")); await Task.Delay(400); run.Menus("menus after Escape");
            });
            await With("a finger", box => { box.Width = 300; box.Text = "one two three four"; }, async run =>
            {
                async Task Touch(string act, Func<Task> what) { await run.Step(act, what); await Task.Delay(700); run.Menus("menus after " + act); }
                double[] at = run.Middle(5);
                await run.Set("start", () => run.Box.Select(0, 0));
                await Touch("tap 5", () => run.Finger(at[0], at[1], at[0], at[1]));
                await Touch("tap 5 again", () => run.Finger(at[0], at[1], at[0], at[1]));
                await Touch("tap 5 x2", async () => { await run.Finger(at[0], at[1], at[0], at[1]); await Task.Delay(80); await run.Finger(at[0], at[1], at[0], at[1]); });
                double[] far = run.Middle(16);
                await Touch("tap 16", () => run.Finger(far[0], far[1], far[0], far[1]));
                await run.Close();
                await Touch("hold 5", () => run.Finger(at[0], at[1], at[0], at[1], 1300));
                await run.Close();
                await run.Set("selection 4 3", () => run.Box.Select(4, 3));
                await Touch("tap in the selection", () => run.Finger(at[0], at[1], at[0], at[1]));
                await run.Close();
                await Touch("finger along", () => run.Finger(at[0], at[1], at[0] + 60, at[1]));
            });
        }
        else // sizes, and when the clear button shows
        {
            foreach (int width in new[] { 60, 69, 70, 71, 72, 100, 200 })
                await With("clear button at " + width, box => { box.Width = width; box.MinWidth = 0; box.Text = "ab"; }, async run => await run.Step("Tab", () => run.Keys("Tab")));
            foreach (var (name, set) in new (string, Action<TextBox>)[]
            {
                ("header", box => box.Header = "Name"), ("description", box => box.Description = "What it is for"), ("header and description", box => { box.Header = "Name"; box.Description = "What it is for"; }),
                ("large", box => box.FontSize = 28), ("empty", _ => { }), ("lines without a height", box => { box.AcceptsReturn = true; box.TextWrapping = TextWrapping.Wrap; box.Text = Lines; }),
                ("no width", box => { box.Width = double.NaN; box.Text = "ab"; }), ("placeholder without a width", box => { box.Width = double.NaN; box.PlaceholderText = "Type a longer name here"; }),
            })
                await With("size " + name, set, async run =>
                {
                    foreach (string named in new[] { "HeaderContentPresenter", "DescriptionPresenter", "ContentElement", "PlaceholderTextContentPresenter", "DeleteButton", "BorderElement" })
                        if (Find(run.Box, named) is FrameworkElement one && one.Visibility == Visibility.Visible)
                        {
                            var at = one.TransformToVisual(run.Box).TransformPoint(new Windows.Foundation.Point(0, 0));
                            run.Steps.Add(new { act = "part " + named, at = new[] { Math.Round(at.X, 2), Math.Round(at.Y, 2), Math.Round(one.ActualWidth, 2), Math.Round(one.ActualHeight, 2) } });
                        }
                    await run.Step("type ab", () => run.Type("ab"));
                });
        }
        Save();
    }
}
