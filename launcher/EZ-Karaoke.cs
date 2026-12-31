// EZ-Karaoke.exe: opens a window, finds Python and starts the app. After an update it swaps the app folder.
// EZ-Karaoke.command does the same on a Mac: change them together. tools/launcher.py makes the .exe out of this.
//
// An update replaces the app folder and never this program. So whatever may change belongs in the app, like the Python versions it runs on (python.txt).
// Written for the compiler that comes with Windows, which only knows C# 5.
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Text;
using System.Threading;
using Microsoft.Win32;

[assembly: AssemblyTitle("EZ Karaoke")]
[assembly: AssemblyProduct("EZ Karaoke")]
[assembly: AssemblyVersion("1.0.0.0")]

static class Launcher
{
    const int Update = 77;                  // the app's exit code for: app-update is ready, swap it and start again
    const string Window = "--window";       // how this program tells itself that it's the one with the window

    static readonly string Here = AppDomain.CurrentDomain.BaseDirectory;       // the folder this is in
    static readonly string App = Path.Combine(Here, "app"), New = App + "-update", Old = App + "-old", Failed = App + "-failed";

    static int Main(string[] args)
    {
        bool window = args.Length > 0 && args[0] == Window;
        if (window) { args = Rest(args); OpenWindow(); }
        else if (!Redirected()) { StartWithWindow(args); return 0; }
        Handler ignore = kind => kind < 2;  // CTRL+C is for the app: this has to stay, to see how it ends
        SetConsoleCtrlHandler(ignore, true);
        int code;
        try { code = Run(args); }
        catch (Exception e) { Pause("EZ Karaoke could not start.\n" + e.Message); code = 1; }
        GC.KeepAlive(ignore);
        return code;
    }

    static int Run(string[] args)
    {
        FinishSwap();
        while (true)
        {
            int code = Start(args);
            args = new string[0];           // the song was for the first time only
            if (code == Update)
            {
                if (!Swap()) Pause("The update could not be put in place, so you still have the version you had. A program may be using the app folder.");
            }
            else if (code != 0 && OnTrial())
            {
                Console.WriteLine("\nThe new version could not start. What went wrong is above.");
                if (!GoBack()) { Pause("The version you had could not be put back yet. Start EZ Karaoke again to try that again."); return code; }
                Pause("The version you had is back, and starts now.");
            }
            else return code;
        }
    }

    /// Start the app once and wait until it ends. Returns its exit code.
    static int Start(string[] args)
    {
        string code = Directory.Exists(App) ? App : Here;                      // a copy for development has the code right here
        if (!Directory.Exists(Path.Combine(code, "ez_karaoke"))) { Pause("The app folder is missing. Download EZ Karaoke again."); return 1; }
        Environment.SetEnvironmentVariable("PYTHONUTF8", "1");
        Environment.SetEnvironmentVariable("PYTHONPATH", code);
        string[] versions = File.ReadAllText(Path.Combine(code, "ez_karaoke", "python.txt")).Split((char[])null, StringSplitOptions.RemoveEmptyEntries);
        string[] python = FindPython(versions[0], versions[1]);
        if (python == null && InstallPython(versions[0], versions[1])) python = FindPython(versions[0], versions[1]);
        if (python == null)
        {
            Pause("EZ Karaoke needs Python " + versions[0] + " to " + versions[1] + ".\nThe quickest way: winget install Python.Python." + versions[1]
                + "\nOr get " + versions[1] + " from https://www.python.org/downloads/ and tick \"Add python.exe to PATH\" when installing.\nNewer ones than " + versions[1] + " have not been tried with EZ Karaoke yet.\nThen start this again.");
            return 1;
        }
        int ended = Call(false, python[0], python[1] + " -B -m ez_karaoke.setup");
        if (ended != 0) { if (!OnTrial()) Pause(""); return ended; }
        StringBuilder all = new StringBuilder("-B -m ez_karaoke");
        foreach (string a in args) all.Append(' ').Append(Quoted(a));
        return Call(false, Path.Combine(Own(), ".venv", "Scripts", "python.exe"), all.ToString());
    }

    /// The folder with what belongs to the user. The same rule as in ez_karaoke\paths.py: next to this program if settings.yml is, and else in the home folder.
    static string Own() { return File.Exists(Path.Combine(Here, "settings.yml")) ? Here : Path.Combine(Environment.GetEnvironmentVariable("USERPROFILE"), "EZ Karaoke"); }

    /// The first Python that the app runs on: {program, what goes before the rest}. Null if there is none.
    static string[] FindPython(string low, string high)
    {
        int first = int.Parse(low.Split('.')[1]), last = int.Parse(high.Split('.')[1]);
        string test = " -c \"import sys; sys.exit(not (3, " + first + ") <= sys.version_info[:2] <= (3, " + last + "))\"";
        List<string[]> tries = new List<string[]> { new[] { "py", "-3" }, new[] { "python", "" } };
        for (int n = last; n >= first; n--) tries.Add(new[] { "py", "-3." + n });
        for (int n = last; n >= first; n--)                                     // one that was just installed isn't on the PATH of this program yet
            foreach (RegistryKey root in new[] { Registry.CurrentUser, Registry.LocalMachine })
                using (RegistryKey k = root.OpenSubKey(@"Software\Python\PythonCore\3." + n + @"\InstallPath"))
                {
                    string there = k == null ? null : k.GetValue("ExecutablePath") as string;
                    if (there != null) tries.Add(new[] { there, "" });
                }
        foreach (string[] t in tries)
        {
            try { if (Call(true, t[0], t[1] + test) == 0) return t; }
            catch (System.ComponentModel.Win32Exception) { }                    // there is no such program
        }
        return null;
    }

    /// Offer to install Python with winget, Windows' own installer. Returns whether to look again.
    static bool InstallPython(string low, string high)
    {
        Console.WriteLine("EZ Karaoke needs Python " + low + " to " + high + ", and it is not on this computer yet.\n");
        Console.Write("Press Enter to install Python " + high + " (32 MB), or type N to do it yourself: ");
        string answer = Console.ReadLine();
        if (answer == null || answer.Trim().ToLowerInvariant().StartsWith("n")) return false;           // null: nobody is at the keyboard
        try { Call(false, "winget", "install --id Python.Python." + high + " --exact --source winget --scope user --accept-package-agreements --accept-source-agreements --disable-interactivity"); }
        catch (System.ComponentModel.Win32Exception) { Console.WriteLine("\nwinget is not on this computer. It comes with App Installer, in the Microsoft Store."); return false; }
        return true;
    }

    /// Run a program in this window and wait until it ends. quiet: only the exit code matters, so what it prints isn't shown.
    static int Call(bool quiet, string program, string arguments)
    {
        STARTUPINFO how = new STARTUPINFO();
        bool hidden = quiet || GetConsoleWindow() == IntPtr.Zero;               // there is no window in the tests, and then it must not open one
        if (!quiet && Redirected()) { how.dwFlags = 0x100; how.hStdInput = GetStdHandle(-10); how.hStdOutput = GetStdHandle(-11); how.hStdError = GetStdHandle(-12); }    // STARTF_USESTDHANDLES
        PROCESS_INFORMATION p = Create(null, Quoted(program) + " " + arguments, hidden ? 0x8000000 : 0, how);                                                             // CREATE_NO_WINDOW
        int code;
        WaitForSingleObject(p.hProcess, -1);
        GetExitCodeProcess(p.hProcess, out code);
        CloseHandle(p.hProcess); CloseHandle(p.hThread);
        return code;
    }

    static PROCESS_INFORMATION Create(string program, string line, int flags, STARTUPINFO how)
    {
        PROCESS_INFORMATION p;
        how.cb = Marshal.SizeOf(how);
        if (!CreateProcess(program, new StringBuilder(line), IntPtr.Zero, IntPtr.Zero, (how.dwFlags & 0x100) != 0, flags, IntPtr.Zero, null, ref how, out p)) throw new System.ComponentModel.Win32Exception();
        return p;
    }

    // ---- the swap: app becomes app-old, app-update becomes app. The app itself deletes app-old once it runs, and leaves a file "started" in its folder.

    /// Is this a new version that has not run yet, with the old one still there?
    static bool OnTrial() { return Directory.Exists(Old) && Directory.Exists(App) && !File.Exists(Path.Combine(App, "started")); }

    /// The computer may have stopped halfway: then there is no app folder.
    static void FinishSwap()
    {
        if (Directory.Exists(App)) return;
        if (Directory.Exists(New)) Move(New, App);
        else if (Directory.Exists(Old)) Move(Old, App);
    }

    static bool Swap()
    {
        if (!Directory.Exists(New) || !Delete(Old) || !Move(App, Old)) return false;
        if (Move(New, App)) return true;
        Move(Old, App);
        return false;
    }

    static bool GoBack()
    {
        if (!Delete(Failed) || !Move(App, Failed)) return false;
        if (!Move(Old, App)) return false;
        Delete(Failed);
        return true;
    }

    static bool Move(string from, string to) { return Insist(() => Directory.Move(from, to)); }
    static bool Delete(string folder) { return Insist(() => { if (Directory.Exists(folder)) Directory.Delete(folder, true); }); }

    /// A virus scanner or a program that is just closing can hold on to a file for a moment, so keep trying for some seconds.
    static bool Insist(Action act)
    {
        for (int left = 20; ; left--)
        {
            try { act(); return true; }
            catch (IOException) { }
            catch (UnauthorizedAccessException) { }
            if (left == 0) return false;
            Thread.Sleep(250);
        }
    }

    // ---- the window

    /// Start this program once more, with a hidden window that it then shows itself. Windows gives a visible one to Windows Terminal,
    /// which has its own icon on the taskbar. A hidden one stays ours, with our icon.
    static void StartWithWindow(string[] args)
    {
        string self = Assembly.GetExecutingAssembly().Location;
        StringBuilder line = new StringBuilder(Quoted(self) + " " + Window);
        foreach (string a in args) line.Append(' ').Append(Quoted(a));
        STARTUPINFO how = new STARTUPINFO(); how.dwFlags = 1; how.wShowWindow = 0;                  // STARTF_USESHOWWINDOW, SW_HIDE
        PROCESS_INFORMATION started = Create(self, line.ToString(), 0, how);
        AllowSetForegroundWindow(started.dwProcessId);
    }

    static void OpenWindow()
    {
        AllocConsole();
        Console.Title = "EZ Karaoke";
        IntPtr window = GetConsoleWindow();
        SetProcessDpiAwarenessContext((IntPtr)(-4));        // real pixels, also with monitors that are scaled differently
        FitScreen(window);
        int show = PutBack(window) ? 3 : 5;                 // SW_SHOWMAXIMIZED, SW_SHOW
        ShowWindow(window, show); ShowWindow(window, show); // in a program that was started hidden, Windows ignores the first one
        SetForegroundWindow(window);
        new Thread(() => Remember(window)) { IsBackground = true }.Start();
    }

    /// Where the window was: left, top, right, bottom, and 1 if it was maximized.
    static string Place() { return Path.Combine(Own(), "window.txt"); }

    /// For the first time: three quarters of the screen wide and four fifths high, without the taskbar, and in the middle.
    static void FitScreen(IntPtr window)
    {
        MONITORINFO m = new MONITORINFO(); m.size = Marshal.SizeOf(m);
        if (!GetMonitorInfo(MonitorFromWindow(window, 2), ref m)) return;                   // the monitor that Windows opened it on, or the nearest
        int wide = m.work.right - m.work.left, high = m.work.bottom - m.work.top;
        SetWindowPos(window, IntPtr.Zero, m.work.left + wide / 8, m.work.top + high / 10, wide * 3 / 4, high * 4 / 5, 0x14);
    }

    /// Put the window where it was the last time. Not if no monitor is there now: then it stays as FitScreen left it. Returns whether it was maximized.
    static bool PutBack(IntPtr window)
    {
        try
        {
            int[] n = Array.ConvertAll(File.ReadAllText(Place()).Split(' '), int.Parse);
            RECT r = new RECT { left = n[0], top = n[1], right = n[2], bottom = n[3] };
            if (MonitorFromRect(ref r, 0) != IntPtr.Zero) SetWindowPos(window, IntPtr.Zero, r.left, r.top, r.right - r.left, r.bottom - r.top, 0x14);       // SWP_NOZORDER, SWP_NOACTIVATE
            return n[4] == 1;
        }
        catch (Exception) { return false; }                 // the first time there is nothing to put back, and it's never a reason not to start
    }

    /// Runs until the program ends: write down where the window is whenever that changed. Not at the end, because closing the window ends this program too.
    static void Remember(IntPtr window)
    {
        string last = "";
        for (; ; Thread.Sleep(500))
        {
            WINDOWPLACEMENT p = new WINDOWPLACEMENT(); p.length = Marshal.SizeOf(p);
            RECT r;
            if (!GetWindowPlacement(window, ref p) || !GetWindowRect(window, out r) || p.showCmd == 2) continue;                                            // minimized
            if (p.showCmd == 3) r = p.normal;               // maximized: also where it goes back to after that
            string now = r.left + " " + r.top + " " + r.right + " " + r.bottom + " " + (p.showCmd == 3 ? 1 : 0);
            if (now == last || !Directory.Exists(Own())) continue;
            try { File.WriteAllText(Place(), now); last = now; }
            catch (Exception) { }                           // the next time, then
        }
    }

    /// Does what this prints go to a file or to another program, as in the tests? Then it needs no window.
    static bool Redirected() { int kind = GetFileType(GetStdHandle(-11)); return kind == 1 || kind == 3; }      // a file, a pipe

    static void Pause(string text)
    {
        Console.WriteLine(text + "\n");
        Console.Write("Press Enter to go on. ");
        Console.ReadLine();
    }

    static string[] Rest(string[] a) { string[] b = new string[a.Length - 1]; Array.Copy(a, 1, b, 0, b.Length); return b; }

    /// The way Windows programs read their command line: backslashes only count before a quote.
    static string Quoted(string a)
    {
        StringBuilder s = new StringBuilder("\"");
        int slashes = 0;
        foreach (char c in a)
        {
            if (c == '"') s.Append('\\', slashes + 1);
            slashes = c == '\\' ? slashes + 1 : 0;
            s.Append(c);
        }
        return s.Append('\\', slashes).Append('"').ToString();
    }

    delegate bool Handler(int kind);
    [StructLayout(LayoutKind.Sequential, CharSet = CharSet.Unicode)]
    struct STARTUPINFO
    {
        public int cb; public string lpReserved, lpDesktop, lpTitle; public int dwX, dwY, dwXSize, dwYSize, dwXCountChars, dwYCountChars, dwFillAttribute, dwFlags;
        public short wShowWindow, cbReserved2; public IntPtr lpReserved2, hStdInput, hStdOutput, hStdError;
    }
    [StructLayout(LayoutKind.Sequential)]
    struct PROCESS_INFORMATION { public IntPtr hProcess, hThread; public int dwProcessId, dwThreadId; }
    [DllImport("kernel32", CharSet = CharSet.Unicode, SetLastError = true)]
    static extern bool CreateProcess(string app, StringBuilder line, IntPtr a, IntPtr b, bool inherit, int flags, IntPtr env, string folder, ref STARTUPINFO how, out PROCESS_INFORMATION started);
    [DllImport("kernel32")] static extern int WaitForSingleObject(IntPtr handle, int milliseconds);
    [DllImport("kernel32")] static extern bool GetExitCodeProcess(IntPtr process, out int code);
    [DllImport("kernel32")] static extern bool CloseHandle(IntPtr handle);
    [DllImport("kernel32")] static extern bool AllocConsole();
    [DllImport("kernel32")] static extern IntPtr GetConsoleWindow();
    [DllImport("kernel32")] static extern IntPtr GetStdHandle(int which);
    [DllImport("kernel32")] static extern int GetFileType(IntPtr handle);
    [DllImport("kernel32")] static extern bool SetConsoleCtrlHandler(Handler h, bool add);
    [StructLayout(LayoutKind.Sequential)]
    struct RECT { public int left, top, right, bottom; }
    [StructLayout(LayoutKind.Sequential)]
    struct WINDOWPLACEMENT { public int length, flags, showCmd, minX, minY, maxX, maxY; public RECT normal; }
    [StructLayout(LayoutKind.Sequential)]
    struct MONITORINFO { public int size; public RECT all, work; public int flags; }
    [DllImport("user32")] static extern IntPtr MonitorFromWindow(IntPtr window, int otherwise);
    [DllImport("user32")] static extern bool GetMonitorInfo(IntPtr monitor, ref MONITORINFO m);
    [DllImport("user32")] static extern bool SetProcessDpiAwarenessContext(IntPtr how);
    [DllImport("user32")] static extern bool GetWindowPlacement(IntPtr window, ref WINDOWPLACEMENT p);
    [DllImport("user32")] static extern bool GetWindowRect(IntPtr window, out RECT r);
    [DllImport("user32")] static extern IntPtr MonitorFromRect(ref RECT r, int otherwise);
    [DllImport("user32")] static extern bool SetWindowPos(IntPtr window, IntPtr after, int x, int y, int wide, int high, int how);
    [DllImport("user32")] static extern bool ShowWindow(IntPtr window, int how);
    [DllImport("user32")] static extern bool SetForegroundWindow(IntPtr window);
    [DllImport("user32")] static extern bool AllowSetForegroundWindow(int process);
}
