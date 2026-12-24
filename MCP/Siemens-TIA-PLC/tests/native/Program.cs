using System;
using System.IO;
using System.Linq;
using Siemens.Engineering;
using Siemens.Engineering.HW;
using Siemens.Engineering.HW.Features;
using Siemens.Engineering.SW;
using Siemens.Engineering.SW.ExternalSources;

using SiemensPlcMcp;

internal static class SessionFixture
{
    static void Main(string[] args)
    {
        TiaSdk.Enable();
        try { Run(args); }
        catch (Exception e)
        {
            for (Exception? x = e; x != null; x = x.InnerException)
                Console.Error.WriteLine(x.GetType().Name + ": " + x.Message);
            Environment.ExitCode = 1;
        }
    }

    static void Run(string[] args)
    {
        if (args.Length != 1) throw new ArgumentException("Supply the isolated SCL builder's SclOffline.ap21 path.");
        var file = new FileInfo(Path.GetFullPath(args[0]));
        var fixture = file.Directory!.Parent!.Parent!;
        if (file.Name != "SclOffline.ap21" || !File.Exists(Path.Combine(fixture.FullName, ".lad-build"))
            || !File.Exists(Path.Combine(fixture.FullName, "report.json")))
            throw new InvalidOperationException("Only the synthetic SCL fixture is accepted.");
        using var portal = new TiaPortal(TiaPortalMode.WithoutUserInterface);
        var project = portal.Projects.Open(file);
        try
        {
            System.Collections.Generic.IEnumerable<DeviceItem> Walk(System.Collections.Generic.IEnumerable<DeviceItem> items)
            {
                foreach (var item in items) { yield return item; foreach (var nested in Walk(item.DeviceItems)) yield return nested; }
            }
            var plc = project.Devices.SelectMany(d => Walk(d.DeviceItems)).Select(d => d.GetService<SoftwareContainer>()?.Software).OfType<PlcSoftware>().Single();
            if (plc.Name != "OfflineCPU" || plc.BlockGroup.Blocks.Find("HumidityCall") == null || plc.BlockGroup.Blocks.Find("HumidityDemand") == null)
                throw new InvalidOperationException("Unexpected fixture blocks or CPU.");
            Console.WriteLine("READY"); Console.Out.Flush();
            while (Console.ReadLine() is string command)
            {
                if (command == "close") break;
                if (command != "invalidate") throw new ArgumentException("Unknown fixture command.");
                var bad = Path.Combine(fixture.FullName, "invalid-" + Guid.NewGuid().ToString("N") + ".scl");
                File.WriteAllText(bad, "FUNCTION \"BadCompile\" : Bool\nBEGIN\n #BadCompile := #MissingProof;\nEND_FUNCTION", new System.Text.UTF8Encoding(true));
                var source = plc.ExternalSourceGroup.ExternalSources.CreateFromFile(Path.GetFileName(bad), bad);
                try { source.GenerateBlocksFromSource(GenerateBlockOption.KeepOnError); }
                catch (EngineeringException e) { Console.WriteLine("GENERATION_DIAGNOSTIC " + e.Message.Replace("\n", " ").Replace("\r", " ")); }
                finally { source.Delete(); }
                Console.WriteLine("INVALID_READY"); Console.Out.Flush();
            }
        }
        finally { project.Close(); }
    }
}
