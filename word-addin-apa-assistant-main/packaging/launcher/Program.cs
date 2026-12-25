using System.Diagnostics;

var root = AppContext.BaseDirectory;
var node = Path.Combine(root, "node.exe");
var server = Path.Combine(root, "server.js");

if (!File.Exists(node) || !File.Exists(server))
{
    Console.Error.WriteLine($"The packaged add-in is incomplete. Expected node.exe and server.js in {root}");
    return 1;
}

var existing = Process.GetProcessesByName("node")
    .FirstOrDefault(process =>
    {
        try { return process.MainModule?.FileName?.Equals(node, StringComparison.OrdinalIgnoreCase) == true; }
        catch { return false; }
    });

if (existing is not null)
    return 0;

var startInfo = new ProcessStartInfo
{
    FileName = node,
    Arguments = "server.js",
    WorkingDirectory = root,
    UseShellExecute = false,
    CreateNoWindow = true,
    WindowStyle = ProcessWindowStyle.Hidden
};

Process.Start(startInfo);
return 0;
