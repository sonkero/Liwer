using System;
using System.Diagnostics;
using System.IO;
using System.Windows.Forms;

public class LyricsEverywhereLauncher
{
    [STAThread]
    public static void Main(string[] args)
    {
        string baseDir = AppDomain.CurrentDomain.BaseDirectory;
        string script = args.Length > 0 ? args[0] : Path.Combine(baseDir, "lyrics_everywhere.py");

        if (!File.Exists(script))
        {
            ShowError("lyrics_everywhere.py was not found next to the executable.");
            return;
        }

        string python = FindPython();
        if (python == null)
        {
            ShowError("Python was not found on PATH. Install Python and check 'Add Python to PATH'.");
            return;
        }

        try
        {
            ProcessStartInfo start = new ProcessStartInfo();
            start.FileName = python;
            start.Arguments = Quote(script);
            start.WorkingDirectory = baseDir;
            start.UseShellExecute = false;
            start.CreateNoWindow = true;
            Process.Start(start);
        }
        catch (Exception ex)
        {
            ShowError("Could not start Lyrics Everywhere:\n" + ex.Message);
        }
    }

    private static string FindPython()
    {
        return FindInPath("pythonw.exe") ?? FindInPath("python.exe");
    }

    private static string FindInPath(string name)
    {
        string path = Environment.GetEnvironmentVariable("PATH");
        if (string.IsNullOrEmpty(path)) return null;

        foreach (string folder in path.Split(Path.PathSeparator))
        {
            if (string.IsNullOrWhiteSpace(folder)) continue;
            string candidate = Path.Combine(folder.Trim(), name);
            if (File.Exists(candidate)) return candidate;
        }
        return null;
    }

    private static string Quote(string value)
    {
        return "\"" + value.Replace("\"", "\\\"") + "\"";
    }

    private static void ShowError(string message)
    {
        MessageBox.Show(
            message,
            "Lyrics Everywhere",
            MessageBoxButtons.OK,
            MessageBoxIcon.Error
        );
    }
}
