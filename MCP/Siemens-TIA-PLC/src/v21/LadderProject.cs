using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Security.Cryptography;
using System.Text;
using System.Text.Json;
using System.Text.RegularExpressions;
using Siemens.Engineering;
using Siemens.Engineering.HW;
using Siemens.Engineering.HW.Features;
using Siemens.Engineering.SW;
using Siemens.Engineering.SW.Blocks;
using Siemens.Engineering.SW.Tags;

namespace SiemensPlcMcp;

internal static partial class LadderProject
{
    private static readonly object HeadlessGate = new();

    internal static string Render(string planPath, string outputPath)
    {
        var plan = LadderPlan.Load(planPath);
        var output = Fresh(outputPath);
        LadderPlan.Emit(plan, output);
        return JsonSerializer.Serialize(new {
            directory = output.FullName,
            blocks = LadderPlan.Order(plan).Select(b => b.Name).ToArray(),
            nativeDocuments = plan.Documents.Select(x => x.Path).ToArray()
        }, LadderPlan.JsonOptions);
    }

    internal static string Build(string planPath, string outputPath, string? seedPath)
    {
        var plan = LadderPlan.Load(planPath);
        if (seedPath == null && plan.CatalogCpu == null)
            throw new InvalidDataException("A seed .ap21 or a fresh CPU catalog identifier is required.");
        if (seedPath != null && plan.CatalogCpu != null)
            throw new InvalidDataException("CatalogCpu applies to fresh projects only.");
        if (seedPath != null)
        {
            var seedFolder = Path.GetDirectoryName(Path.GetFullPath(seedPath))!.TrimEnd(Path.DirectorySeparatorChar);
            var resultFolder = Path.GetFullPath(outputPath).TrimEnd(Path.DirectorySeparatorChar);
            if ((resultFolder + Path.DirectorySeparatorChar).StartsWith(
                seedFolder + Path.DirectorySeparatorChar, StringComparison.OrdinalIgnoreCase))
                throw new IOException("The output directory must be outside the seed.");
        }
        var output = Fresh(outputPath);
        var source = output.CreateSubdirectory("source");
        var readback = output.CreateSubdirectory("readback");
        var projectDir = output.CreateSubdirectory("project");
        var reportPath = Path.Combine(output.FullName, "report.json");
        var state = new Dictionary<string, object?>();
        state["status"] = "failed";
        state["planSha256"] = Hash(planPath);
        state["engine"] = "TIA Portal V21 Openness, headless";
        state["seed"] = seedPath;
        string phase = "";
        void Mark(string stage)
        {
            phase = stage;
            File.WriteAllText(Path.Combine(output.FullName, "stage.txt"), stage, new UTF8Encoding(false));
        }
        try
        {
            Mark("render");
            LadderPlan.Emit(plan, source);
            var nativeInputs = StageDocuments(planPath, plan, output);
            Mark("copy project");
            var copied = seedPath == null ? null : CopySeed(seedPath, projectDir);
            lock (HeadlessGate)
            {
                Mark("start TIA Portal without user interface");
                using var portal = new TiaPortal(TiaPortalMode.WithoutUserInterface);
                Mark("open project");
                var project = copied == null ? portal.Projects.Create(projectDir, "LadProject") :
                    portal.Projects.Open(copied);
                try
                {
                    if (copied == null)
                        project.Devices.CreateWithItem(plan.CatalogCpu!, plan.Plc, plan.Station!);
                    var plc = FindPlc(project, plan.Plc, plan.Station);
                    state["project"] = project.Path.FullName;
                    state["before"] = Snapshot(project, plc);

                    Mark("apply network");
                    ConfigureNetwork(project, plan.Network);
                    Mark("create PLC tags");
                    ApplyTags(plc, plan.Tags);
                    Mark("import SIMATIC SD");
                    var imported = new List<(string Name, PlcBlock Block)>();
                    var importResults = new List<object>();
                    state["imports"] = importResults;
                    foreach (var entry in nativeInputs)
                    {
                        var name = Path.GetFileNameWithoutExtension(entry.File.Name);
                        if (entry.Kind == "type")
                            ImportType(plc, entry.File.Directory!, name, plan.ReplaceBlocks, importResults);
                        else
                            imported.Add((name, ImportBlock(plc, entry.File.Directory!, name, plan.ReplaceBlocks, importResults)));
                    }
                    foreach (var block in LadderPlan.Order(plan))
                        imported.Add((block.Name, ImportBlock(plc, source, block.Name, plan.ReplaceBlocks, importResults)));

                    Mark("compile PLC software");
                    var sw = PlcNavigator.Compile(plc);
                    state["softwareCompile"] = PlcNavigator.DescribeCompilerResult(sw);
                    state["softwareCompileReport"] = CompilerReports.Capture(sw);
                    if (sw.ErrorCount != 0) throw new InvalidOperationException("PLC software compile failed.");
                    if (plan.CompileHardware)
                    {
                        Mark("compile station hardware");
                        var hw = PlcNavigator.Compile(FindStation(project, plc, plan.Station));
                        state["hardwareCompile"] = PlcNavigator.DescribeCompilerResult(hw);
                        state["hardwareCompileReport"] = CompilerReports.Capture(hw);
                        if (hw.ErrorCount != 0) throw new InvalidOperationException("Station hardware compile failed.");
                    }

                    Mark("verify native exports");
                    var exported = new List<object>();
                    state["readback"] = exported;
                    foreach (var entry in imported)
                    {
                        var block = entry.Block;
                        block.ExportAsDocuments(readback, entry.Name);
                        var path = Path.Combine(readback.FullName, entry.Name + ".s7dcl");
                        var expected = Path.Combine(source.FullName, entry.Name + ".s7dcl");
                        var isGenerated = File.Exists(expected);
                        bool matches = !isGenerated || Equivalent(expected, path);
                        exported.Add(new {
                            entry.Name, language = block.ProgrammingLanguage.ToString(),
                            file = path, sha256 = Hash(path), generated = isGenerated, normalizedBodyMatches = matches
                        });
                        if (!matches || (isGenerated && block.ProgrammingLanguage.ToString() != "LAD"))
                            throw new InvalidDataException("Native export differs from generated LAD: " + entry.Name);
                    }
                    var observedTags = PlcNavigator.AllTags(plc).Select(row => row.Tag)
                        .ToDictionary(tag => tag.Name, StringComparer.OrdinalIgnoreCase);
                    state["tagReadback"] = plan.Tags.Select(expected =>
                    {
                        if (!observedTags.TryGetValue(expected.Name, out var actual) ||
                            actual.DataTypeName != expected.Type || actual.LogicalAddress != expected.Address)
                            throw new InvalidDataException("Native tag differs from plan: " + expected.Name);
                        return new { actual.Name, type = actual.DataTypeName, address = actual.LogicalAddress };
                    }).ToArray();
                    state["after"] = Snapshot(project, plc);
                    Mark("save compiled project");
                    project.Save();
                    state["status"] = "saved";
                }
                finally { project.Close(); }
            }
        }
        catch (Exception ex)
        {
            state["phase"] = phase;
            state["error"] = Text.Describe(PortalSession.Wrap(ex));
        }
        var result = JsonSerializer.Serialize(state, LadderPlan.JsonOptions);
        File.WriteAllText(reportPath, result, new UTF8Encoding(false));
        if (!Equals(state["status"], "saved"))
            throw new InvalidOperationException("Build failed in " + phase + ". " + state["error"] + "\nReport: " + reportPath);
        Mark("saved");
        return JsonSerializer.Serialize(new { status = "saved", project = state["project"], report = reportPath,
            source = source.FullName, readback = readback.FullName }, LadderPlan.JsonOptions);
    }

    internal static object Snapshot(Project project, PlcSoftware plc)
    {
        return new
        {
            project = project.Path.FullName,
            plc = plc.Name,
            blocks = PlcNavigator.AllBlocks(plc).Select(b => new
                { b.Path, name = b.Block.Name, language = b.Block.ProgrammingLanguage.ToString(), b.Block.Number }).ToArray(),
            devices = AllDevices(project).Select(d => new
            {
                d.Name, d.TypeIdentifier,
                interfaces = Interfaces(d).Select(port => new
                {
                    item = port.Item.Name,
                    nodes = port.Interface.Nodes.Select(n => new
                    {
                        n.Name, subnet = n.ConnectedSubnet?.Name, ip = Optional(n, "Address"),
                        mask = Optional(n, "SubnetMask"), pnName = Optional(n, "PnDeviceName")
                    }).ToArray(),
                    ioSystems = port.Interface.IoControllers.Select(c => c.IoSystem?.Name)
                        .Concat(port.Interface.IoConnectors.Select(c => c.ConnectedToIoSystem?.Name))
                        .Where(n => n != null).Distinct().ToArray()
                }).ToArray(),
                io = Items(d.DeviceItems).SelectMany(i => i.Addresses.Select(a => new
                    { item = i.Name, direction = a.IoType.ToString(), start = a.StartAddress, bits = a.Length }))
                    .Where(a => a.start >= 0 && a.bits > 0).ToArray()
            }).ToArray()
        };
    }

    private static DirectoryInfo Fresh(string path)
    {
        var dir = new DirectoryInfo(Path.GetFullPath(path));
        if (dir.Exists || File.Exists(dir.FullName))
            throw new IOException("Use a new output directory: " + dir.FullName);
        dir.Create();
        using (new FileStream(Path.Combine(dir.FullName, ".lad-build"), FileMode.CreateNew)) { }
        return dir;
    }

    private static FileInfo CopySeed(string path, DirectoryInfo target)
    {
        var file = new FileInfo(Path.GetFullPath(path));
        if (!file.Exists || !file.Extension.Equals(".ap21", StringComparison.OrdinalIgnoreCase))
            throw new FileNotFoundException("Expected a saved V21 .ap21 project.", file.FullName);
        var seed = file.Directory!;
        var prefix = seed.FullName.TrimEnd(Path.DirectorySeparatorChar) + Path.DirectorySeparatorChar;
        if (target.FullName.StartsWith(prefix, StringComparison.OrdinalIgnoreCase))
            throw new IOException("The output directory must be outside the seed.");
        if (seed.GetFiles("*.ap21").Length != 1 || !Directory.Exists(Path.Combine(seed.FullName, "System")))
            throw new IOException("Select the .ap21 in its dedicated project directory.");
        // Prevent copying a moving database. File sharing also protects against a concurrent write.
        var dest = target.CreateSubdirectory(seed.Name);
        CopyDirectory(seed, dest);
        return new FileInfo(Path.Combine(dest.FullName, file.Name));
    }

    private static void CopyDirectory(DirectoryInfo from, DirectoryInfo to)
    {
        if (from.Attributes.HasFlag(FileAttributes.ReparsePoint))
            throw new IOException("Project copy encountered a reparse point: " + from.FullName);
        foreach (var file in from.GetFiles())
        {
            if (file.Attributes.HasFlag(FileAttributes.ReparsePoint))
                throw new IOException("Project copy encountered a reparse point: " + file.FullName);
            if (file.Extension.Equals(".lck", StringComparison.OrdinalIgnoreCase))
                throw new IOException("Close the seed project before copying: " + from.FullName);
            using var input = new FileStream(file.FullName, FileMode.Open, FileAccess.Read, FileShare.Read);
            using var output = new FileStream(Path.Combine(to.FullName, file.Name), FileMode.CreateNew);
            input.CopyTo(output);
        }
        foreach (var dir in from.GetDirectories()) CopyDirectory(dir, to.CreateSubdirectory(dir.Name));
    }

    private static List<(string Kind, FileInfo File)> StageDocuments(string planPath, LadPlan plan, DirectoryInfo output)
    {
        var files = new List<(string Kind, FileInfo File)>();
        foreach (var document in plan.Documents)
        {
            var original = LadderPlan.DocumentPath(planPath, document.Path);
            var dir = output.CreateSubdirectory("native-input").CreateSubdirectory(files.Count.ToString("D3"));
            var copy = Path.Combine(dir.FullName, Path.GetFileName(original));
            File.Copy(original, copy);
            var resource = Path.ChangeExtension(original, ".s7res");
            if (File.Exists(resource)) File.Copy(resource, Path.Combine(dir.FullName, Path.GetFileName(resource)));
            files.Add((document.Kind, new FileInfo(copy)));
        }
        return files;
    }

    private static void ApplyTags(PlcSoftware plc, List<LadTag> tags)
    {
        if (tags.Count == 0) return;
        var old = PlcNavigator.AllTags(plc).Select(t => t.Tag).ToDictionary(t => t.Name, StringComparer.OrdinalIgnoreCase);
        foreach (var tag in tags)
            if (old.TryGetValue(tag.Name, out var existing) &&
                (existing.DataTypeName != tag.Type || existing.LogicalAddress != tag.Address))
                throw new InvalidDataException("Existing tag disagrees with planned address or type: " + tag.Name);
        var table = plc.TagTableGroup.TagTables.Find("LAD_MCP_Tags") ?? plc.TagTableGroup.TagTables.Create("LAD_MCP_Tags");
        foreach (var tag in tags.Where(t => !old.ContainsKey(t.Name)))
            table.Tags.Create(tag.Name, tag.Type, tag.Address);
    }

    private static PlcBlock ImportBlock(PlcSoftware plc, DirectoryInfo source, string name, bool replace, List<object> results)
    {
        var existing = PlcNavigator.AllBlocks(plc).SingleOrDefault(b =>
            b.Block.Name.Equals(name, StringComparison.OrdinalIgnoreCase));
        if (existing != null && !replace) throw new InvalidDataException("Block already exists: " + name);
        var group = existing == null ? plc.BlockGroup : existing.Block.Parent as PlcBlockGroup
            ?? throw new InvalidOperationException("Cannot identify the existing block group: " + name);
        var composition = group.Blocks;
        var options = ImportDocumentOptions.SkipInactiveCultures |
            (existing != null ? ImportDocumentOptions.Override : ImportDocumentOptions.None);
        var result = composition.ImportFromDocuments(source, name, options);
        RecordImport(name, result, results);
        return result.ImportedPlcBlocks.Single(b => b.Name.Equals(name, StringComparison.OrdinalIgnoreCase));
    }

    private static void ImportType(PlcSoftware plc, DirectoryInfo source, string name, bool replace, List<object> results)
    {
        var existing = PlcNavigator.AllTypes(plc).SingleOrDefault(t => t.Type.Name.Equals(name, StringComparison.OrdinalIgnoreCase));
        if (existing != null && !replace) throw new InvalidDataException("PLC data type already exists: " + name);
        var group = existing == null ? plc.TypeGroup : existing.Type.Parent as Siemens.Engineering.SW.Types.PlcTypeGroup
            ?? throw new InvalidOperationException("Cannot identify the existing PLC type group: " + name);
        var options = ImportDocumentOptions.SkipInactiveCultures |
            (existing != null ? ImportDocumentOptions.Override : ImportDocumentOptions.None);
        RecordImport(name, group.Types.ImportFromDocuments(source, name, options), results);
    }

    private static void RecordImport(string name, DocumentImportResult result, List<object> results)
    {
        var messages = result.Messages.Select(m => m.Message).ToArray();
        results.Add(new { name, state = result.State.ToString(), messages });
        if (result.State != DocumentResultState.Success)
            throw new InvalidDataException("ImportFromDocuments " + name + ": " + string.Join(" | ", messages));
    }

    private static bool Equivalent(string expected, string actual)
    {
        // Siemens canonicalizes metadata, indentation, and junction IDs on export.
        string Canonical(string file)
        {
            var text = Regex.Replace(File.ReadAllText(file), @"\{[^{}]*\}", "");
            var wires = new Dictionary<string, int>(StringComparer.OrdinalIgnoreCase);
            text = Regex.Replace(text, @"wire#w\d+", m =>
            {
                if (!wires.TryGetValue(m.Value, out var index)) wires[m.Value] = index = wires.Count + 1;
                return "wire#j" + index;
            }, RegexOptions.IgnoreCase);
            return Regex.Replace(text, @"\s+", "").Replace("T#0ms", "T#0s");
        }
        return string.Equals(Canonical(expected), Canonical(actual), StringComparison.OrdinalIgnoreCase);
    }

    private static IEnumerable<Device> AllDevices(Project project) =>
        project.Devices.Concat(project.UngroupedDevicesGroup.Devices).Concat(FromGroups(project.DeviceGroups)).Distinct();

    private static IEnumerable<Device> FromGroups(IEnumerable<DeviceUserGroup> groups)
    {
        foreach (var group in groups)
        {
            foreach (var device in group.Devices) yield return device;
            foreach (var item in FromGroups(group.Groups)) yield return item;
        }
    }

    private static IEnumerable<DeviceItem> Items(IEnumerable<DeviceItem> items)
    {
        foreach (var item in items)
        {
            yield return item;
            foreach (var child in Items(item.DeviceItems)) yield return child;
        }
    }

    private static IEnumerable<(DeviceItem Item, NetworkInterface Interface)> Interfaces(Device device) =>
        Items(device.DeviceItems).Select(i => (Item: i, Interface: i.GetService<NetworkInterface>()))
            .Where(x => x.Interface != null);

    private static IEnumerable<(Device Station, PlcSoftware Plc)> AllPlcs(Project project)
    {
        foreach (var device in AllDevices(project))
            foreach (var item in Items(device.DeviceItems))
                if (item.GetService<SoftwareContainer>()?.Software is PlcSoftware plc)
                    yield return (device, plc);
    }

    private static PlcSoftware FindPlc(Project project, string name, string? station) =>
        AllPlcs(project).Single(x => x.Plc.Name == name && (station == null || x.Station.Name == station)).Plc;

    private static Device FindStation(Project project, PlcSoftware plc, string? station) =>
        AllPlcs(project).Single(x => x.Plc.Name == plc.Name && (station == null || x.Station.Name == station)).Station;

    private static string? Optional(IEngineeringObject item, string key)
    {
        var info = item.GetAttributeInfos().FirstOrDefault(a => a.Name == key);
        return info == null ? null : item.GetAttribute(key)?.ToString();
    }

    private static void ConfigureNetwork(Project project, List<LadNode> specs)
    {
        if (specs.Count == 0) return;
        var ports = specs.ToDictionary(s => s.Id, s =>
        {
            var device = AllDevices(project).Single(d => d.Name == s.Device);
            var selected = Interfaces(device).Where(p => s.Interface == null || p.Item.Name == s.Interface).Single();
            return (selected.Interface, Node: selected.Interface.Nodes.Single());
        }, StringComparer.OrdinalIgnoreCase);
        foreach (var spec in specs)
        {
            var node = ports[spec.Id].Node;
            var subnet = project.Subnets.Find(spec.Subnet) ?? project.Subnets.Create("System:Subnet.Ethernet", spec.Subnet);
            if (node.ConnectedSubnet?.Name != subnet.Name)
            {
                if (node.ConnectedSubnet != null)
                    throw new InvalidOperationException("Node already belongs to another subnet: " + spec.Device);
                node.ConnectToSubnet(subnet);
            }
            SetIfDifferent(node, "Address", spec.Ip);
            SetIfDifferent(node, "SubnetMask", spec.Mask);
            if (spec.PnName != null)
            {
                if (!string.Equals(Optional(node, "PnDeviceName"), spec.PnName, StringComparison.Ordinal))
                {
                    if (Optional(node, "PnDeviceNameAutoGeneration") == bool.TrueString)
                        node.SetAttribute("PnDeviceNameAutoGeneration", false);
                    SetIfDifferent(node, "PnDeviceName", spec.PnName);
                }
            }
        }

        var systems = new Dictionary<string, IoSystem>(StringComparer.OrdinalIgnoreCase);
        foreach (var spec in specs.Where(s => s.IoSystem != null))
        {
            var controllers = ports[spec.Id].Interface.IoControllers.ToArray();
            if (spec.IoControllerIndex is int controllerIndex)
            {
                if (controllerIndex < 0 || controllerIndex >= controllers.Length)
                    throw new InvalidOperationException("Reference IO controller index is unavailable on " + spec.Device);
                controllers = new[] { controllers[controllerIndex] };
            }
            var system = controllers.Select(c => c.IoSystem).FirstOrDefault(s => s?.Name == spec.IoSystem);
            if (system == null)
            {
                if (controllers.Length != 1 || controllers[0].IoSystem != null)
                    throw new InvalidOperationException("Cannot choose a free IO controller for " + spec.Device +
                        ". Controllers on the selected interface: " + controllers.Length);
                system = controllers[0].CreateIoSystem(spec.IoSystem);
                if (system.Name != spec.IoSystem)
                    throw new InvalidDataException("IO-system name readback mismatch: " + spec.Device);
            }
            systems.Add(spec.Id, system);
        }
        foreach (var spec in specs.Where(s => s.Controller != null))
        {
            var system = systems[spec.Controller!];
            var connectors = ports[spec.Id].Interface.IoConnectors.ToArray();
            if (spec.IoConnectorIndex is int connectorIndex)
            {
                if (connectorIndex < 0 || connectorIndex >= connectors.Length)
                    throw new InvalidOperationException("Reference IO connector index is unavailable on " + spec.Device);
                connectors = new[] { connectors[connectorIndex] };
            }
            if (connectors.Any(c => c.ConnectedToIoSystem?.Name == system.Name)) continue;
            if (connectors.Length != 1 || connectors[0].ConnectedToIoSystem != null)
                throw new InvalidOperationException("Cannot choose a free IO connector for " + spec.Device +
                    ". Connectors on the selected interface: " + connectors.Length);
            var connector = connectors[0];
            connector.ConnectToIoSystem(system);
            if (connector.ConnectedToIoSystem?.Name != system.Name)
                throw new InvalidDataException("IO-system readback mismatch: " + spec.Device);
        }
    }

    private static void SetIfDifferent(Node node, string key, string value)
    {
        if (Optional(node, key) == value) return;
        node.SetAttribute(key, value);
        if (Optional(node, key) != value) throw new InvalidDataException("Network readback differs for " + key + ".");
    }

    private static string Hash(string path)
    {
        using var sha = SHA256.Create();
        using var file = File.OpenRead(path);
        return BitConverter.ToString(sha.ComputeHash(file)).Replace("-", "").ToLowerInvariant();
    }
}

