using System;
using System.Text;
using Microsoft.Extensions.DependencyInjection;
using Microsoft.Extensions.Hosting;
using Microsoft.Extensions.Logging;
using ModelContextProtocol.Server;

namespace TiaHmiMcp;

internal static class Program
{
    private static int Main(string[] args)
    {
        Console.OutputEncoding = new UTF8Encoding(false);
        TiaSdk.Enable();
        if (args.Length == 1 && args[0] == "--api-check") return TiaSdk.Probe();
        var builder = Host.CreateApplicationBuilder();
        builder.Logging.ClearProviders();
        builder.Services.AddMcpServer().WithStdioServerTransport().WithTools<ClassicHmi>();
        using var host = builder.Build();
        host.Run();
        return 0;
    }
}
