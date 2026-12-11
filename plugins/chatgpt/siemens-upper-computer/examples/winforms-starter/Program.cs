namespace UpperComputerStarter;

internal static class Program
{
    [STAThread]
    private static void Main(string[] args)
    {
        ApplicationConfiguration.Initialize();
        if (args.Length == 2 && args[0] == "--demo-snapshot")
            Application.Run(new DemoForm(Path.GetFullPath(args[1])));
        else Application.Run(new MainForm());
    }
}
