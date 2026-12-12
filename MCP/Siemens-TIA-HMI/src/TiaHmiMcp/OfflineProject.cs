using System;
using System.IO;
using System.Linq;
using System.Text.Json;
using Siemens.Engineering;

namespace TiaHmiMcp;

internal static class OfflineProject
{
    static void Copy(DirectoryInfo from, DirectoryInfo to)
    {
        if ((from.Attributes & FileAttributes.ReparsePoint) != 0) throw new IOException("Linked directory.");
        to.Create();
        foreach (var file in from.GetFiles())
        {
            if ((file.Attributes & FileAttributes.ReparsePoint) != 0) throw new IOException("Linked file.");
            file.CopyTo(Path.Combine(to.FullName,file.Name),false);
        }
        foreach (var dir in from.GetDirectories()) Copy(dir,new DirectoryInfo(Path.Combine(to.FullName,dir.Name)));
    }

    internal static bool Authorized(string path)
    {
        var target = Environment.GetEnvironmentVariable("SIEMENS_HMI_TEST_PROJECT");
        return !String.IsNullOrWhiteSpace(target) && Path.IsPathRooted(target) && Path.IsPathRooted(path)
            && String.Equals(Path.GetExtension(path), ".ap21", StringComparison.OrdinalIgnoreCase)
            && File.Exists(path) && TiaSdk.SamePath(target!,path);
    }

    internal static string Run(string path, Func<Project,string> import, Func<Project,string> compile)
    {
        if (!Authorized(path))
            throw new InvalidOperationException("Explicit test project access required.");
        var source = new FileInfo(Path.GetFullPath(path));
        if (!source.Exists || !source.Extension.Equals(".ap21",StringComparison.OrdinalIgnoreCase))
            throw new IOException("Select a closed AP21 test project.");
        if (TiaPortal.GetProcesses().Any(p => p.ProjectPath != null && TiaSdk.SamePath(p.ProjectPath.FullName,path)))
            throw new IOException("Close the source test project first.");
        var stage = new DirectoryInfo(Path.Combine(Path.GetTempPath(),"HmiDemo-"+Guid.NewGuid().ToString("N")));
        if(stage.FullName.StartsWith(source.Directory!.FullName.TrimEnd(Path.DirectorySeparatorChar)+Path.DirectorySeparatorChar,StringComparison.OrdinalIgnoreCase))
            throw new IOException("Stage must be outside source.");
        try
        {
            Copy(source.Directory!,stage);
            var copy = new FileInfo(Path.Combine(stage.FullName,source.Name));
            using var portal = new TiaPortal(TiaPortalMode.WithoutUserInterface);
            var project = portal.Projects.Open(copy);
            try
            {
                var imported = import(project);
                var report = compile(project);
                if (!report.Split(new[]{'\r','\n'},StringSplitOptions.RemoveEmptyEntries)[0].Split(' ').Contains("errors=0") ||
                    !report.StartsWith("state=Success",StringComparison.OrdinalIgnoreCase) &&
                    !report.StartsWith("state=Warning",StringComparison.OrdinalIgnoreCase))
                    throw new InvalidOperationException(report);
                project.Save();
                return JsonSerializer.Serialize(new { project=copy.FullName, imported, compile=report });
            }
            finally { project.Close(); }
        }
        catch
        {
            if(stage.Exists) stage.Delete(true);
            throw;
        }
    }
}
