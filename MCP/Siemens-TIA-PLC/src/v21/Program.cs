using System;
using System.Linq;
using System.Text;
using Microsoft.Extensions.DependencyInjection;
using Microsoft.Extensions.Hosting;
using Microsoft.Extensions.Logging;
using ModelContextProtocol.Server;

namespace SiemensPlcMcp;

internal static class Program
{
    private static int Main(string[] args)
    {
        Console.OutputEncoding = new UTF8Encoding(false);
        TiaSdk.Enable();
        if (args.Length == 1 && args[0] == "--api-check") return TiaSdk.Probe();
        try
        {
            var command = args.FirstOrDefault();
            var result = command switch
            {
                "--plc-scl-readback" when args.Length == 2 => LadderProject.ReadbackScl(args[1]),
                "--plc-check-design" when args.Length == 3 => LadderProject.CheckDesign(args[1], args[2]),
                "--plc-build-design" when args.Length == 3 => LadderProject.BuildDesign(args[1], args[2]),
                "--plc-analyze-logic" when args.Length == 3 => LadderProject.AnalyzeLogic(args[1], args[2]),
                "--plc-build-logic" when args.Length == 3 => LadderProject.BuildLogic(args[1], args[2]),
                "--plc-snapshot" when args.Length == 5 => LadderProject.CaptureBaseline(args[1], args[2], args[3], args[4]),
                "--plc-snapshot-open" when args.Length == 6 => LadderProject.CaptureBaseline(args[1], args[2], args[3], args[4], referencePortalId:int.Parse(args[5])),
                "--plc-rebuild-file" when args.Length == 4 => LadderProject.RebuildFromAssets(args[1], args[2], targetProjectPath:args[3]),
                "--plc-rebuild-open" when args.Length == 5 => LadderProject.RebuildFromAssets(args[1], args[2], portalId:int.Parse(args[3]), targetProjectPath:args[4]),
                "--plc-reproduce" when args.Length == 6 => LadderProject.CaptureAndRebuild(args[1], args[2], args[3], args[4], args[5]),
                "--plc-rebuild" or "--plc-rack" when args.Length == 3 => LadderProject.RebuildFromAssets(args[1], args[2], command=="--plc-rack"),
                "--lad-render" when args.Length == 3 => LadderProject.Render(args[1], args[2]),
                "--lad-build" when args.Length is 3 or 4 => LadderProject.Build(args[1], args[2], args.Length == 4 ? args[3] : null),
                "--version" => "Siemens PLC V21 MCP " + typeof(Program).Assembly.GetName().Version.ToString(3),
                "--help" => "Supply --offline-design for design tools, --mode write to enable job updates, and --project-path/--portal-id to select TIA.",
                _ => null
            };
            if (result != null) { Console.WriteLine(result); return 0; }
            if (command != null && (command.StartsWith("--plc-") || command.StartsWith("--lad-")))
                throw new ArgumentException("Incorrect arguments for " + command);
            var host = Host.CreateApplicationBuilder();
            host.Logging.ClearProviders();
            host.Services.AddSingleton(new ToolHost(args));
            var server = host.Services.AddMcpServer().WithStdioServerTransport().WithTools<LadDesignTools>();
            if (!args.Contains("--offline-design")) server.WithTools<LadderTools>().WithTools<PlcTools>();
            using var running = host.Build();
            running.Run();
            return 0;
        }
        catch (Exception error)
        {
            Console.Error.WriteLine(Text.Describe(error));
            return 1;
        }
    }
}
