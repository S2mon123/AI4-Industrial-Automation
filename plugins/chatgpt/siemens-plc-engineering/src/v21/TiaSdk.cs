using System;
using System.IO;
using System.Linq;
using System.Collections.Generic;
using System.Reflection;
using Microsoft.Win32;
using Siemens.Engineering;
using Siemens.Engineering.HW;
using Siemens.Engineering.HW.Features;
using Siemens.Engineering.Compiler;
using Siemens.Engineering.SW;

namespace SiemensPlcMcp;

internal static class TiaSdk
{
    public static string? Find()
    {
        var setting = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),
            "SiemensTiaPlugins", "tia-v21-root.txt");
        using var key = Registry.LocalMachine.OpenSubKey(@"SOFTWARE\Siemens\Automation\_InstalledSW\TIAP21\Global");
        var roots = new[] { Environment.GetEnvironmentVariable("SIEMENS_TIA_V21_ROOT"),
            Environment.GetEnvironmentVariable("TiaPortalLocation"),
            File.Exists(setting) ? File.ReadAllText(setting).Trim() : null,
            key?.GetValue("Path") as string,
            Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.ProgramFiles), "Siemens", "Automation", "Portal V21") };
        return roots.Where(root => !string.IsNullOrWhiteSpace(root))
            .Select(root => Path.Combine(root!, "PublicAPI", "V21", "net48"))
            .FirstOrDefault(directory => File.Exists(Path.Combine(directory, "Siemens.Engineering.Base.dll")));
    }

    public static void Enable()
    {
        AppDomain.CurrentDomain.AssemblyResolve += (_, request) =>
        {
            var identity = new AssemblyName(request.Name);
            if (identity.Name == null || !identity.Name.StartsWith("Siemens.Engineering.", StringComparison.Ordinal))
                return null;
            var sdk = Find();
            if (sdk == null) return null;
            var candidate = Path.Combine(sdk, identity.Name + ".dll");
            return File.Exists(candidate) && AssemblyName.GetAssemblyName(candidate).FullName == identity.FullName
                ? Assembly.LoadFrom(candidate) : null;
        };
    }

    public static IEnumerable<(string Device, Software Software)> SoftwareIn(Project project)
    {
        IEnumerable<DeviceItem> Walk(IEnumerable<DeviceItem> children)
        {
            foreach (var child in children)
            {
                yield return child;
                foreach (var nested in Walk(child.DeviceItems)) yield return nested;
            }
        }
        foreach (var device in project.Devices.Concat(project.UngroupedDevicesGroup.Devices).Distinct())
            foreach (var item in Walk(device.DeviceItems))
                if (item.GetService<SoftwareContainer>()?.Software is Software software)
                    yield return (device.Name, software);
    }

    public static T Pick<T>(IEnumerable<T> candidates, string problem)
    {
        var items = candidates.Take(2).ToList();
        if (items.Count != 1) throw new InvalidOperationException(problem);
        return items[0];
    }

    public static bool SamePath(string first, string second) =>
        string.Equals(Path.GetFullPath(first), Path.GetFullPath(second), StringComparison.OrdinalIgnoreCase);

    public static string InProject(string? file, int? pid, Func<Project, string> action)
    {
        var candidates = TiaPortal.GetProcesses().Where(p => !pid.HasValue || p.Id == pid.Value);
        if (!string.IsNullOrWhiteSpace(file))
            candidates = candidates.Where(p => p.ProjectPath != null && SamePath(p.ProjectPath.FullName, file!));
        var target = Pick(candidates, "Open the exact TIA project and specify its Portal PID when several sessions are running.");
        using var portal = target.Attach();
        var project = Pick(portal.Projects.Where(p => file == null || SamePath(p.Path.FullName, file)),
            "The requested project must be open in this Portal session.");
        return action(project);
    }

    public static FileInfo Output(string path)
    {
        var result = new FileInfo(Path.GetFullPath(path));
        if (result.Exists) throw new IOException("Choose a new export file.");
        result.Directory?.Create();
        return result;
    }

    public static string Compile(object item)
    {
        var provider = (item as IEngineeringServiceProvider)?.GetService<ICompilable>();
        if (provider == null) throw new InvalidOperationException("This engineering object does not expose the compiler.");
        return Render(provider.Compile());
    }

    public static string Render(CompilerResult result)
    {
        var output = new List<string> { $"state={result.State} errors={result.ErrorCount} warnings={result.WarningCount}" };
        void Add(IEnumerable<CompilerResultMessage> messages)
        {
            foreach (var message in messages)
            {
                if (!string.IsNullOrWhiteSpace(message.Description))
                    output.Add(message.Description);
                Add(message.Messages);
            }
        }
        Add(result.Messages);
        return string.Join(Environment.NewLine, output);
    }
}
