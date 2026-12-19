using System;
using System.Diagnostics;
using System.IO;
using System.Reflection;
using System.Text;

[assembly: AssemblyTitle("PDF Studio")]
[assembly: AssemblyDescription("PDF Studio 1.0 - Czytnik i edytor PDF")]
[assembly: AssemblyProduct("PDF Studio 1.0")]
[assembly: AssemblyCompany("PDF Studio")]
[assembly: AssemblyVersion("1.0.0.0")]
[assembly: AssemblyFileVersion("1.0.0.0")]

static class Program
{
    [STAThread]
    static int Main(string[] args)
    {
        if (args.Length == 1 && args[0] == "--launcher-check")
        {
            return 0;
        }

        string baseDir = AppDomain.CurrentDomain.BaseDirectory;
        string mainPy = Path.Combine(baseDir, "main.py");
        string pythonw = @"C:\Users\xtadm\AppData\Local\Programs\Python\Python313\pythonw.exe";
        if (!File.Exists(pythonw))
        {
            pythonw = @"C:\Users\xtadm\AppData\Local\Programs\Python\Python313\python.exe";
        }

        var sb = new StringBuilder();
        sb.Append('"').Append(mainPy).Append('"');
        foreach (string arg in args)
        {
            sb.Append(' ').Append('"').Append(arg.Replace("\"", "\\\"")).Append('"');
        }

        var psi = new ProcessStartInfo
        {
            FileName = pythonw,
            Arguments = sb.ToString(),
            WorkingDirectory = baseDir,
            UseShellExecute = false,
            CreateNoWindow = true
        };

        try
        {
            Process.Start(psi);
            return 0;
        }
        catch
        {
            return 1;
        }
    }
}
