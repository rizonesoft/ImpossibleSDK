using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Linq;
using System.Text;
using System.Text.Json;
using System.Threading.Tasks;
using Microsoft.UI.Xaml;
using Microsoft.UI.Xaml.Automation;
using Microsoft.UI.Xaml.Controls;
using Microsoft.UI.Xaml.Media;
using WinRT.Interop;

namespace Reference;

/// <summary>What a screen reader gets from a real TextBox and PasswordBox: tests/fixtures/text_reader.c follows its script from a process of its own
/// and presses real keys, so it runs in the guest or on GitHub alone.</summary>
public static class ReaderTrace
{
    private const string Words = "The quick, brown-fox  jumps_over 3.14 don't (a+b) \u00e9t\u00e9 \u65e5\u672c\u8a9e \U0001F600\U0001F601 end.";
    private const string Lines = "First line here\rSecond, a longer line that has to wrap because the box is narrow\r\rFourth\rFifth line";
    private static readonly FontFamily Selawik = new("ms-appx:///fonts/selawk.ttf#Selawik");

    public static async Task RunAsync(Window window, Grid canvas, string folder, int part)
    {
        if (Environment.GetEnvironmentVariable("IMPOSSIBLE_DISPLAY") != "vm" && Environment.GetEnvironmentVariable("GITHUB_ACTIONS") != "true")
            throw new InvalidOperationException("the reader presses keys and runs only in a machine of its own");
        var page = new Canvas();
        void Put(FrameworkElement box, string id, double x, double y, double width)
        {
            box.Width = width;
            AutomationProperties.SetAutomationId(box, id);
            Canvas.SetLeft(box, x);
            Canvas.SetTop(box, y);
            page.Children.Add(box);
        }
        TextBox Box(string text, bool many = false) => new() { FontFamily = Selawik, IsSpellCheckEnabled = false, AcceptsReturn = many, TextWrapping = many ? TextWrapping.Wrap : TextWrapping.NoWrap, Text = text };
        Put(Box(Words), "words", 40, 40, 420);
        var lines = Box(Lines, true);
        lines.Height = 100;
        Put(lines, "lines", 40, 100, 300);
        Put(Box(""), "empty", 40, 220, 200);
        var still = Box("Read only text");
        still.IsReadOnly = true;
        Put(still, "fixed", 40, 280, 200);
        Put(new PasswordBox { FontFamily = Selawik, Password = "hunter" }, "secret", 40, 340, 200);
        var right = Box("\u05e9\u05dc\u05d5\u05dd abc");
        right.FlowDirection = FlowDirection.RightToLeft;
        Put(right, "right", 40, 400, 200);
        canvas.Children.Add(page);
        await Task.Delay(600);
        string repo = Path.Combine(AppContext.BaseDirectory, "..", "repo"), script = Path.Combine(folder, "reader-script.txt"), answers = Path.Combine(folder, "reader-answers.txt");
        // The guest turns itself off after some minutes, so one start asks one box.
        var asked = File.ReadAllText(Path.Combine(repo, "tests", "fixtures", "text_reader.txt")).Split("\nbox ");
        File.WriteAllText(script, "box " + asked[part]);
        var hwnd = WindowNative.GetWindowHandle(window);
        using var reader = Process.Start(new ProcessStartInfo(Path.Combine(repo, "build", "test", "text_reader.exe")) { ArgumentList = { "0x" + hwnd.ToString("x"), script, answers }, UseShellExecute = false, CreateNoWindow = true })!;
        for (int n = 0; n < 2100 && !reader.HasExited; n++) await Task.Delay(100);
        bool ended = reader.HasExited;
        if (!ended) reader.Kill(true);
        var said = File.Exists(answers) ? File.ReadAllLines(answers, Encoding.UTF8) : [];
        File.WriteAllText(Path.Combine(folder, "reader-trace.json"), JsonSerializer.Serialize(new { scale = canvas.XamlRoot.RasterizationScale, parts = asked.Length - 1, answers = said }));
        if (!ended || reader.ExitCode != 0) throw new InvalidOperationException($"the reader ended {(ended ? $"with {reader.ExitCode}" : "not at all")} after {said.Length} answers");
    }
}
