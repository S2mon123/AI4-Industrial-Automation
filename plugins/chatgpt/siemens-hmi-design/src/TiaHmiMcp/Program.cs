using System;
using System.Text;
using Microsoft.Extensions.DependencyInjection;
using Microsoft.Extensions.Hosting;
using Microsoft.Extensions.Logging;
using ModelContextProtocol.Server;

namespace TiaHmiMcp;

internal static class Program
{
    private static int Main()
    {
        Console.OutputEncoding = new UTF8Encoding(false);
        TiaSdk.Enable();
        var builder = Host.CreateApplicationBuilder();
        builder.Logging.ClearProviders();
        builder.Services.AddMcpServer().WithStdioServerTransport().WithTools<ClassicHmi>();
        using var host = builder.Build();
        host.Run();
        return 0;
    }
}
