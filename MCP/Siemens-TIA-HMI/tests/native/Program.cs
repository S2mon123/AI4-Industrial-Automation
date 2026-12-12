using System;
using System.IO;
using System.Linq;
using Siemens.Engineering;
using Siemens.Engineering.Hmi;
using TiaHmiMcp;

internal static class Fixture
{
    static void Main()
    {
        TiaSdk.Enable();
        try { Create(); }
        catch(Exception e)
        {
            for (Exception? x=e; x!=null; x=x.InnerException) Console.Error.WriteLine(x.GetType().Name+": "+x.Message);
            Environment.ExitCode=1;
        }
    }

    static void Create()
    {
        var folder = Directory.CreateDirectory(Path.Combine(Path.GetTempPath(), "IA-HMI-" + Guid.NewGuid().ToString("N")));
        Console.WriteLine(folder.FullName);
        using var portal = new TiaPortal(TiaPortalMode.WithoutUserInterface);
        var project = portal.Projects.Create(new DirectoryInfo(folder.FullName),"ClassicTest");
        try
        {
            project.Devices.CreateWithItem("OrderNumber:6AV2 124-0GC01-0AX0/17.0.0.0", "Panel", "PanelStation");
            var hmi = TiaSdk.SoftwareIn(project).Select(x=>x.Software).OfType<HmiTarget>().Single();
            var sample = new FileInfo(Path.Combine(folder.FullName,"Probe.xml"));
            File.WriteAllText(sample.FullName, @"<Document><Engineering version=""V21""/><Hmi.Screen.Screen ID=""0"" CompositionName=""Screens""><AttributeList><Name>Home</Name><Number>1</Number></AttributeList></Hmi.Screen.Screen></Document>");
            hmi.ScreenFolder.Screens.Import(sample, ImportOptions.None);
            var screen = hmi.ScreenFolder.Screens.First();
            screen.Export(new FileInfo(Path.Combine(folder.FullName,"NativeSample.xml")), ExportOptions.WithDefaults);
            project.Save();
            Console.WriteLine(project.Path.FullName);
        }
        finally { project.Close(); }
    }
}
