using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Globalization;
using System.Text;
using System.Text.Json;
using Siemens.Engineering;
using Siemens.Engineering.HW;
using Siemens.Engineering.SW;
using Siemens.Engineering.SW.Blocks;
using Siemens.Engineering.SW.Tags;
using Siemens.Engineering.SW.TechnologicalObjects;
using Siemens.Engineering.SW.Types;

namespace SiemensPlcMcp;

internal sealed class RebuildManifest
{
    public int Version { get; set; } = 1;
    public string Plc { get; set; } = "";
    public string Station { get; set; } = "";
    public string Reference { get; set; } = "";
    public List<RebuildDevice> Devices { get; set; } = new();
    public List<RebuildObject> Software { get; set; } = new();
    public List<LadNode> Network { get; set; } = new();
    public List<string> CaptureFailures { get; set; } = new();
}
internal sealed class RebuildDevice
{
    public string Device { get; set; } = "";
    public string Type { get; set; } = "";
    public List<RebuildItem> Items { get; set; } = new();
}
internal sealed class RebuildItem
{
    public string[] Path { get; set; } = Array.Empty<string>();
    public string Type { get; set; } = "";
    public int Slot { get; set; }
    public List<RebuildAddress> Addresses { get; set; } = new();
}
internal sealed class RebuildAddress
{
    public string Direction { get; set; } = "";
    public int Start { get; set; }
    public int Bits { get; set; }
}
internal sealed class RebuildObject
{
    public string Kind { get; set; } = "";
    public string Name { get; set; } = "";
    public string Group { get; set; } = "";
    public string Asset { get; set; } = "";
    public string Language { get; set; } = "";
    public int? Number { get; set; }
    public string? TechnologyType { get; set; }
    public string? TechnologyVersion { get; set; }
    public Dictionary<string, string> TechnologyParameters { get; set; } = new();
}

internal static partial class LadderProject
{
    internal static string CaptureBaseline(string reference, string plcName, string stationName, string outputDirectory,
        TiaPortal? sharedPortal = null, int referencePortalId = 0)
    {
        var output = Fresh(outputDirectory);
        var input = new FileInfo(Path.GetFullPath(reference));
        if (!input.Exists || !input.Extension.Equals(".ap21", StringComparison.OrdinalIgnoreCase))
            throw new ArgumentException("Expected the original project .ap21 path.");
        var data = new RebuildManifest { Plc = plcName, Station = stationName, Reference = input.Name };
        var assets = output.CreateSubdirectory("assets");
        bool attach = referencePortalId > 0;
        var closedReference = attach ? null : CopySeed(input.FullName, output.CreateSubdirectory("reference-work"));
        File.WriteAllText(Path.Combine(output.FullName, "stage.txt"), attach ? "attach for reference export" : "open isolated reference copy");
        lock (HeadlessGate)
        {
            // The reference project is opened solely to read metadata and export objects.
            using var ownedPortal = sharedPortal != null ? null : attach
                ? TiaPortal.GetProcess(referencePortalId, TimeSpan.FromSeconds(30)).Attach()
                : new TiaPortal(TiaPortalMode.WithoutUserInterface);
            var portal = sharedPortal ?? ownedPortal!;
            var project = attach
                ? portal.Projects.SingleOrDefault(p => string.Equals(p.Path.FullName, input.FullName, StringComparison.OrdinalIgnoreCase))
                    ?? throw new InvalidOperationException("The specified reference is not open in that TIA session.")
                : portal.Projects.Open(closedReference!);
            try
            {
                var plc = FindPlc(project, plcName, stationName);
                var station = FindStation(project, plc, stationName);
                var io = Interfaces(station).SelectMany(p => p.Interface.IoControllers)
                    .Select(p => p.IoSystem).Where(i => i != null).ToArray();
                var relevant = AllDevices(project).Where(d => d.Name == stationName ||
                    Interfaces(d).SelectMany(p => p.Interface.IoConnectors)
                        .Any(p => io.Any(i => p.ConnectedToIoSystem != null &&
                            p.ConnectedToIoSystem.Name == i!.Name && p.ConnectedToIoSystem.Subnet.Name == i.Subnet.Name))).ToArray();
                File.WriteAllText(Path.Combine(output.FullName, "stage.txt"), "capture hardware");
                foreach (var device in relevant)
                {
                    data.Devices.Add(new RebuildDevice { Device = device.Name, Type = device.TypeIdentifier,
                        Items = CaptureItems(device.DeviceItems, Array.Empty<string>()).ToList() });
                    foreach (var port in Interfaces(device))
                    {
                        foreach (var node in port.Interface.Nodes.Where(n => n.ConnectedSubnet != null))
                        {
                            string? ip = Optional(node, "Address");
                            string? mask = Optional(node, "SubnetMask");
                            if (string.IsNullOrEmpty(ip) || string.IsNullOrEmpty(mask)) continue;
                            var controllerList = port.Interface.IoControllers.Select(c => c.IoSystem).ToArray();
                            var connectorList = port.Interface.IoConnectors.Select(c => c.ConnectedToIoSystem).ToArray();
                            int controllerIndex = Array.FindIndex(controllerList, s => s != null);
                            int connectorIndex = Array.FindIndex(connectorList, s => s != null);
                            if (controllerList.Count(s => s != null) > 1 || connectorList.Count(s => s != null) > 1)
                                throw new InvalidOperationException("Multiple active IO systems on the reference interface: " + device.Name);
                            data.Network.Add(new LadNode { Id = "Node" + (data.Network.Count + 1),
                                Device = device.Name, Interface = port.Item.Name, Ip = ip!, Mask = mask!,
                                Subnet = node.ConnectedSubnet.Name, PnName = Optional(node, "PnDeviceName"),
                                IoSystem = controllerIndex < 0 ? null : controllerList[controllerIndex]!.Name,
                                Controller = connectorIndex < 0 ? null : connectorList[connectorIndex]!.Name,
                                IoControllerIndex = controllerIndex < 0 ? null : controllerIndex,
                                IoConnectorIndex = connectorIndex < 0 ? null : connectorIndex
                            });
                        }
                    }
                }
                foreach (var node in data.Network.Where(n => n.Controller != null))
                    node.Controller = data.Network.Single(n => n.IoSystem == node.Controller && n.Subnet == node.Subnet).Id;
                WriteManifest(output, data);
                void Export(string kind, string name, string group, Action<FileInfo> exporter, string language = "", int? number = null)
                {
                    var entry = new RebuildObject { Kind = kind, Name = name, Group = group, Language = language,
                        Number = number, Asset = "assets/" + data.Software.Count.ToString("D3") + ".xml" };
                    try
                    {
                        exporter(new FileInfo(Path.Combine(output.FullName, entry.Asset)));
                        data.Software.Add(entry);
                    }
                    catch (EngineeringException ex) { data.CaptureFailures.Add(kind + " " + name + ": " + ex.Message); }
                    WriteManifest(output, data);
                }
                File.WriteAllText(Path.Combine(output.FullName, "stage.txt"), "export PLC objects");
                foreach (var tag in PlcNavigator.AllTagTables(plc))
                    Export("tags", tag.Table.Name, ParentPath(tag.Path), f => tag.Table.Export(f, ExportOptions.WithDefaults));
                foreach (var type in PlcNavigator.AllTypes(plc))
                    Export("type", type.Type.Name, ParentPath(type.Path), f => type.Type.Export(f, ExportOptions.WithDefaults));
                foreach (var (axis, group) in AllTechnology(plc.TechnologicalObjectGroup, ""))
                {
                    try
                    {
                        string asset = "assets/" + data.Software.Count.ToString("D3") + ".xml";
                        axis.Export(new FileInfo(Path.Combine(output.FullName, asset)), ExportOptions.WithDefaults);
                        data.Software.Add(new RebuildObject { Kind = "technology", Group = group, Name = axis.Name, Asset = asset });
                    }
                    catch (EngineeringException)
                    {
                        data.Software.Add(new RebuildObject
                        {
                            Kind = "technology-parameters", Name = axis.Name, Group = group,
                            TechnologyType = axis.OfSystemLibElement, TechnologyVersion = axis.OfSystemLibVersion.ToString(),
                            TechnologyParameters = CaptureTechnology(axis)
                        });
                    }
                    WriteManifest(output, data);
                }
                foreach (var block in PlcNavigator.AllBlocks(plc))
                {
                    var b = block.Block;
                    if (b.Name is "MC_Servo" or "MC_Interpolator")
                    {
                        data.Software.Add(new RebuildObject { Kind = "system", Name = b.Name, Number = b.Number,
                            Group = block.GroupPath, Language = b.ProgrammingLanguage.ToString() });
                        continue;
                    }
                    Export("block", b.Name, block.GroupPath, f => b.Export(f, ExportOptions.WithDefaults),
                        b.ProgrammingLanguage.ToString(), b.Number);
                }
                foreach (var entry in SystemInstances(plc))
                    Export("system-instance", entry.Block.Name, entry.Path,
                        f => entry.Block.Export(f, ExportOptions.WithDefaults),
                        entry.Block.ProgrammingLanguage.ToString(), entry.Block.Number);
                WriteManifest(output, data);
                File.WriteAllText(Path.Combine(output.FullName, "snapshot.json"),
                    JsonSerializer.Serialize(Snapshot(project, plc), LadderPlan.JsonOptions));
            }
            finally { if (!attach) project.Close(); }
        }
        File.WriteAllText(Path.Combine(output.FullName, "stage.txt"), "exported");
        return Path.Combine(output.FullName, "rebuild.json");
    }

    private static void WriteManifest(DirectoryInfo dir, RebuildManifest data) =>
        File.WriteAllText(Path.Combine(dir.FullName, "rebuild.json"), JsonSerializer.Serialize(data, LadderPlan.JsonOptions));

    internal static string CaptureAndRebuild(string reference, string plc, string station, string assets, string output)
    {
        lock (HeadlessGate)
        {
            using var portal = new TiaPortal(TiaPortalMode.WithoutUserInterface);
            var manifest = CaptureBaseline(reference, plc, station, assets, portal);
            return RebuildFromAssets(manifest, output, sharedPortal: portal);
        }
    }

    internal static string RebuildFromAssets(string manifestPath, string outputDirectory, bool hardwareOnly = false,
        TiaPortal? sharedPortal = null, int portalId = 0, string? targetProjectPath = null, bool generatedLogic = false)
    {
        bool attach = portalId > 0;
        string? targetPath = targetProjectPath == null ? null : Path.GetFullPath(targetProjectPath);
        if (targetPath != null && (!File.Exists(targetPath) ||
                                  !string.Equals(Path.GetExtension(targetPath), ".ap21", StringComparison.OrdinalIgnoreCase)))
            throw new ArgumentException("The target must be an existing AP21 file.");
        if (attach && targetPath == null)
            throw new ArgumentException("The exact open AP21 path is required when attaching to TIA Portal.");
        var manifest = new FileInfo(Path.GetFullPath(manifestPath));
        var data = JsonSerializer.Deserialize<RebuildManifest>(File.ReadAllText(manifest.FullName), LadderPlan.JsonOptions)
            ?? throw new InvalidDataException("Empty PLC reconstruction manifest.");
        if (data.Version != 1 || data.Devices.Count == 0 || (!hardwareOnly && data.Software.Count == 0))
            throw new InvalidDataException("Missing V1 hardware and software assets.");
        if (!hardwareOnly && data.CaptureFailures.Count != 0)
            throw new InvalidDataException("Baseline export is incomplete: " + string.Join(" | ", data.CaptureFailures));

        var baseline = Path.GetDirectoryName(manifest.FullName)!.TrimEnd(Path.DirectorySeparatorChar) + Path.DirectorySeparatorChar;
        var assets = data.Software.Where(x => x.Kind is not ("system" or "technology-parameters")).ToDictionary(x => x, x =>
        {
            var path = Path.GetFullPath(Path.Combine(baseline, x.Asset));
            if (!path.StartsWith(baseline, StringComparison.OrdinalIgnoreCase) ||
                !path.EndsWith(".xml", StringComparison.OrdinalIgnoreCase) || !File.Exists(path))
                throw new InvalidDataException("Missing or out-of-scope native XML asset: " + x.Asset);
            return new FileInfo(path);
        });
        var output = Fresh(outputDirectory);
        var projectDir = targetPath != null ? null : output.CreateSubdirectory("project");
        var readback = output.CreateSubdirectory("readback");
        var evidence = new Dictionary<string, object?> { ["status"] = "failed", ["sourceManifest"] = manifest.FullName,
            ["scope"] = hardwareOnly ? "hardware" : "PLC",
            ["copiedProjectDatabase"] = false, ["softwareInput"] = generatedLogic ? "generated-logic" : "native-xml" };
        var operations = new List<string>();
        evidence["operations"] = operations;
        var progress = Path.Combine(output.FullName, "stage.txt");
        string phase = "";
        void Stage(string value)
        {
            phase = value;
            File.WriteAllText(progress, value);
        }

        try
        {
            lock (HeadlessGate)
            {
                Stage(attach ? "attach to requested V21 process" : "start V21 backend");
                using var ownedPortal = sharedPortal != null ? null : attach
                    ? TiaPortal.GetProcess(portalId, TimeSpan.FromSeconds(30)).Attach()
                    : new TiaPortal(TiaPortalMode.WithoutUserInterface);
                var portal = sharedPortal ?? ownedPortal!;
                using var exclusive = attach ? portal.ExclusiveAccess("Create offline PLC hardware and software") : null;
                Stage(targetPath == null ? "create blank V21 project" : "verify exact project is saved and blank");
                var project = attach
                    ? portal.Projects.SingleOrDefault(candidate =>
                        string.Equals(candidate.Path.FullName, targetPath, StringComparison.OrdinalIgnoreCase))
                        ?? throw new InvalidOperationException("The exact project must already be open in the specified TIA session.")
                    : targetPath != null ? portal.Projects.Open(new FileInfo(targetPath))
                    : portal.Projects.Create(projectDir!, "PLC_Reconstructed");
                if (targetPath != null && (project.IsModified || AllDevices(project).Any() || project.Subnets.Any()))
                    throw new InvalidOperationException("The open project must be saved and contain no devices or subnets.");
                Transaction? transaction = exclusive?.Transaction(project, "Reconstruct PLC configuration");
                bool saveSucceeded = false;
                void CommitEngineeringChanges()
                {
                    if (transaction == null) return;
                    transaction.CommitOnDispose();
                    transaction.Dispose();
                    transaction = null;
                }
                try
                {
                    evidence["project"] = project.Path.FullName;
                    var addressSteps = new List<Action>();
                    foreach (var device in data.Devices)
                    {
                        Stage("create catalog device " + device.Device);
                        var head = device.Device == data.Station
                            ? device.Items.Single(i => i.Path.Last() == data.Plc && i.Type.StartsWith("OrderNumber:", StringComparison.Ordinal))
                            : device.Items.Single(i => i.Type.IndexOf("/DAP/", StringComparison.Ordinal) >= 0);
                        var target = project.Devices.CreateWithItem(head.Type, head.Path.Last(), device.Device);
                        operations.Add($"CreateWithItem {device.Device}: {head.Type}");
                        addressSteps.Add(RecreateItems(target, device, operations, Stage));
                    }

                    var plc = FindPlc(project, data.Plc, data.Station);
                    Stage("assign network addresses and PROFINET associations");
                    ConfigureNetwork(project, data.Network);
                    foreach (var apply in addressSteps) apply();
                    evidence["hardware"] = Snapshot(project, plc);
                    if (hardwareOnly)
                    {
                        CommitEngineeringChanges();
                        Stage("compile hardware-only project");
                        var check = PlcNavigator.Compile(FindStation(project, plc, data.Station));
                        evidence["hardwareCompile"] = PlcNavigator.DescribeCompilerResult(check);
                        evidence["hardwareCompileReport"] = CompilerReports.Capture(check);
                        if (check.ErrorCount != 0) throw new InvalidOperationException("Hardware compile failed.");
                        project.Save();
                        saveSucceeded = true;
                        evidence["status"] = "saved";
                    }
                    else
                    {
                    Stage("activate languages used by native PLC XML");
                    ActivateAssetCultures(project, assets.Values, operations);

                    foreach (var obj in data.Software.Where(x => x.Kind is "type" or "tags" or "technology" or "technology-parameters"))
                    {
                        Stage((generatedLogic ? "create " : "import ") + obj.Kind + " " + obj.Name);
                        switch (obj.Kind)
                        {
                            case "type":
                                var types = ResolveTypeGroup(plc.TypeGroup, obj.Group);
                                types.Types.Import(assets[obj], ImportOptions.Override, SWImportOptions.IgnoreMissingReferencedObjects);
                                break;
                            case "tags":
                                var group = ResolveTagGroup(plc.TagTableGroup, obj.Group);
                                if (generatedLogic)
                                    CreateGeneratedTags(project, group, obj.Name, assets[obj], operations);
                                else
                                    group.TagTables.Import(assets[obj], ImportOptions.Override);
                                break;
                            case "technology":
                                ResolveTechnologyGroup(plc.TechnologicalObjectGroup, obj.Group)
                                    .TechnologicalObjects.Import(assets[obj], ImportOptions.Override);
                                break;
                            case "technology-parameters":
                                var axis = ResolveTechnologyGroup(plc.TechnologicalObjectGroup, obj.Group)
                                    .TechnologicalObjects.Create(obj.Name, obj.TechnologyType, Version.Parse(obj.TechnologyVersion!));
                                RestoreTechnology(axis, obj, operations);
                                break;
                        }
                        if (obj.Kind is not "technology-parameters" && !(generatedLogic && obj.Kind == "tags"))
                            operations.Add((generatedLogic ? "Materialized generated " : "Imported ") + obj.Kind + " " + obj.Name);
                    }

                    var blocks = data.Software.Where(x => x.Kind is "block" or "system-instance").ToArray();
                    foreach (var obj in OrderXmlBlocks(blocks, assets))
                    {
                        Stage((generatedLogic ? "materialize generated program block " : "import program block ") + obj.Name);
                        var destination = obj.Kind == "system-instance"
                            ? FindSystemGroup(plc, obj.Group)?.Blocks ?? plc.BlockGroup.Blocks
                            : ResolveProgramGroup(plc.BlockGroup, obj.Group).Blocks;
                        destination.Import(assets[obj],
                            ImportOptions.Override, SWImportOptions.IgnoreMissingReferencedObjects);
                        operations.Add((generatedLogic ? "Materialized generated PLC block " : "Imported PLC block ") + obj.Name);
                    }
                    CommitEngineeringChanges();
                    Stage("compile reconstructed PLC");
                    var sw = PlcNavigator.Compile(plc);
                    evidence["softwareCompile"] = PlcNavigator.DescribeCompilerResult(sw);
                    evidence["softwareCompileReport"] = CompilerReports.Capture(sw);
                    var hw = PlcNavigator.Compile(FindStation(project, plc, data.Station));
                    evidence["hardwareCompile"] = PlcNavigator.DescribeCompilerResult(hw);
                    evidence["hardwareCompileReport"] = CompilerReports.Capture(hw);
                    Stage("read back reconstructed hardware and blocks");
                    var actual = PlcNavigator.AllBlocks(plc).ToList();
                    var differences = new List<string>();
                    evidence["differences"] = differences;
                    foreach (var item in data.Software.Where(x => x.Kind is "block" or "system"))
                    {
                        var hit = actual.SingleOrDefault(x => x.Block.Name == item.Name && x.GroupPath == item.Group);
                        if (hit == null || hit.Block.Number != item.Number || hit.Block.ProgrammingLanguage.ToString() != item.Language)
                            differences.Add("PLC block identity differs: " + item.Name);
                        if (item.Kind == "block" && hit != null && hit.Block.IsConsistent)
                        {
                            hit.Block.Export(new FileInfo(Path.Combine(readback.FullName, Path.GetFileName(item.Asset))), ExportOptions.WithDefaults);
                        }
                    }
                    var instances = SystemInstances(plc).Select(x => x.Block)
                        .Concat(actual.Select(x => x.Block).OfType<InstanceDB>()).ToArray();
                    foreach (var item in data.Software.Where(x => x.Kind == "system-instance"))
                    {
                        var instance = instances.FirstOrDefault(x => x.Name == item.Name && x.Number == item.Number);
                        if (instance == null)
                            differences.Add("Instance DB identity differs: " + item.Name);
                        else if (instance.IsConsistent)
                            instance.Export(new FileInfo(Path.Combine(readback.FullName, Path.GetFileName(item.Asset))), ExportOptions.WithDefaults);
                    }
                    var currentTags = PlcNavigator.AllTagTables(plc).ToDictionary(t => t.Path, StringComparer.OrdinalIgnoreCase);
                    var currentTypes = PlcNavigator.AllTypes(plc).ToDictionary(t => t.Path, StringComparer.OrdinalIgnoreCase);
                    var currentTechnology = AllTechnology(plc.TechnologicalObjectGroup, "").ToDictionary(t =>
                        string.IsNullOrEmpty(t.Group) ? t.Object.Name : t.Group + "/" + t.Object.Name, StringComparer.OrdinalIgnoreCase);
                    foreach (var item in data.Software.Where(x => x.Kind is "type" or "tags" or "technology"))
                    {
                        string qualified = string.IsNullOrEmpty(item.Group) ? item.Name : item.Group + "/" + item.Name;
                        var file = new FileInfo(Path.Combine(readback.FullName, Path.GetFileName(item.Asset)));
                        if (item.Kind == "tags" && currentTags.TryGetValue(qualified, out var table))
                            table.Table.Export(file, ExportOptions.WithDefaults);
                        else if (item.Kind == "type" && currentTypes.TryGetValue(qualified, out var type))
                            type.Type.Export(file, ExportOptions.WithDefaults);
                        else if (item.Kind == "technology" && currentTechnology.TryGetValue(qualified, out var axis))
                            axis.Object.Export(file, ExportOptions.WithDefaults);
                        else differences.Add("PLC object identity differs: " + qualified);
                    }
                    foreach (var item in data.Software.Where(x => x.Kind == "technology-parameters"))
                    {
                        string qualified = string.IsNullOrEmpty(item.Group) ? item.Name : item.Group + "/" + item.Name;
                        if (!currentTechnology.TryGetValue(qualified, out var axis) ||
                            axis.Object.OfSystemLibElement != item.TechnologyType ||
                            axis.Object.OfSystemLibVersion.ToString() != item.TechnologyVersion)
                            differences.Add("Technology object identity differs: " + qualified);
                        else
                        {
                            var actualParameters = CaptureTechnology(axis.Object);
                            File.WriteAllText(Path.Combine(readback.FullName, item.Name + ".parameters.json"),
                                JsonSerializer.Serialize(actualParameters, LadderPlan.JsonOptions));
                            foreach (var parameter in item.TechnologyParameters.Where(p => IsEncoderType(p.Key)))
                                if (!actualParameters.TryGetValue(parameter.Key, out string? observedValue) ||
                                    observedValue != parameter.Value)
                                    differences.Add("Encoder type differs: " + qualified + "/" + parameter.Key);
                        }
                    }
                    evidence["after"] = Snapshot(project, plc);
                    if (sw.ErrorCount != 0 || hw.ErrorCount != 0 || differences.Count != 0)
                        throw new InvalidOperationException("Rebuild did not meet the compile and object readback criteria.");
                    Stage("save reconstructed project");
                    project.Save();
                    saveSucceeded = true;
                    evidence["status"] = "saved";
                    }
                }
                finally
                {
                    transaction?.Dispose();
                    if (!attach) project.Close();
                    else if (!saveSucceeded && project.IsModified)
                        evidence["targetHasUnsavedChanges"] = true;
                }
            }
        }
        catch (Exception ex)
        {
            evidence["phase"] = phase;
            evidence["error"] = Text.Describe(PortalSession.Wrap(ex));
        }
        string report = Path.Combine(output.FullName, "report.json");
        File.WriteAllText(report, JsonSerializer.Serialize(evidence, LadderPlan.JsonOptions));
        if (!Equals(evidence["status"], "saved"))
            throw new InvalidOperationException("Rebuild failed in " + phase + ". " + evidence["error"] + "\n" + report);
        Stage("saved");
        return report;
    }

    private static Action RecreateItems(Device target, RebuildDevice reference, List<string> operations, Action<string> stage)
    {
        var mapped = new Dictionary<string, DeviceItem>(StringComparer.Ordinal);
        foreach (var wanted in reference.Items)
        {
            string key = string.Join("\u001f", wanted.Path);
            string parentKey = string.Join("\u001f", wanted.Path.Take(wanted.Path.Length - 1));
            HardwareObject container = wanted.Path.Length == 1 ? target : mapped[parentKey];
            var same = container.DeviceItems.Where(i => i.Name == wanted.Path.Last()).ToArray();
            var item = same.SingleOrDefault(i => i.TypeIdentifier == wanted.Type && i.PositionNumber == wanted.Slot);
            if (item == null)
            {
                var fixedItem = container.DeviceItems.Where(i => i.PositionNumber == wanted.Slot && i.TypeIdentifier == wanted.Type).ToArray();
                if (fixedItem.Length == 1 && !mapped.Values.Contains(fixedItem[0]))
                {
                    item = fixedItem[0];
                    if (item.Name != wanted.Path.Last() && !string.IsNullOrEmpty(wanted.Type))
                        item.Name = wanted.Path.Last();
                }
                else
                {
                    stage("plug " + reference.Device + "/" + string.Join("/", wanted.Path));
                    var slot = wanted.Slot;
                    if (!string.IsNullOrEmpty(wanted.Type) && !container.CanPlugNew(wanted.Type, wanted.Path.Last(), slot)
                        && wanted.Type.StartsWith("GSD:", StringComparison.Ordinal)
                        && (wanted.Type.IndexOf("/SM/", StringComparison.Ordinal) >= 0 ||
                            wanted.Type.IndexOf("/M/", StringComparison.Ordinal) >= 0))
                    {
                        // Some GSD objects are exposed as logical device-level siblings, but the
                        // catalog plugs them into a subslot of a DAP or drive module.
                        var candidates = Items(target.DeviceItems).SelectMany(parent => parent.GetPlugLocations()
                            .Select(loc => (Parent: parent, Slot: loc.PositionNumber)))
                            .Where(loc => loc.Parent.CanPlugNew(wanted.Type, wanted.Path.Last(), loc.Slot)).ToArray();
                        if (candidates.Length == 1) (container, slot) = candidates[0];
                        else operations.Add($"Catalog alternatives for {wanted.Path.Last()}: " +
                            string.Join(", ", candidates.Select(x => $"{x.Parent.Name}[{x.Slot}]")));
                    }
                    if (string.IsNullOrEmpty(wanted.Type) || !container.CanPlugNew(wanted.Type, wanted.Path.Last(), slot))
                        throw new InvalidOperationException($"Catalog rejected {wanted.Type} at slot {slot} under {container.Name}.");
                    item = container.PlugNew(wanted.Type, wanted.Path.Last(), slot);
                    operations.Add($"PlugNew {reference.Device}/{wanted.Path.Last()} under {container.Name} slot {slot}: {wanted.Type}");
                }
            }
            mapped.Add(key, item);
        }

        // Configure address starts after every planned module has been inserted.
        return () =>
        {
            foreach (var item in reference.Items)
            foreach (var spec in item.Addresses)
            {
                string key = string.Join("\u001f", item.Path);
                var module = mapped[key];
                var address = module.Addresses.Single(a => a.IoType.ToString() == spec.Direction && a.Length == spec.Bits);
                if (address.StartAddress == spec.Start) continue;
                stage("set I/O address " + reference.Device + "/" + module.Name + "/" + spec.Direction);
                address.StartAddress = spec.Start;
                if (address.StartAddress != spec.Start)
                    throw new InvalidOperationException("I/O address readback differs: " + module.Name);
                operations.Add($"Set {reference.Device}/{module.Name}: {spec.Direction} {spec.Start} ({spec.Bits} bits)");
            }
        };
    }

    private static IEnumerable<RebuildObject> OrderXmlBlocks(RebuildObject[] blocks, Dictionary<RebuildObject, FileInfo> files)
    {
        var names = blocks.ToDictionary(x => x.Name, StringComparer.OrdinalIgnoreCase);
        var dependencies = new Dictionary<string, string[]>(StringComparer.OrdinalIgnoreCase);
        foreach (var block in blocks)
        {
            var xml = System.Xml.Linq.XDocument.Load(files[block].FullName);
            dependencies[block.Name] = xml.Descendants().SelectMany(e =>
            {
                if (e.Name.LocalName is "CallInfo" or "Component") return new[] { (string?)e.Attribute("Name") };
                if (e.Name.LocalName is "InstanceOfName" or "InstanceOf") return new[] { e.Value };
                return Array.Empty<string?>();
            }).Where(n => n != null && names.ContainsKey(n) && !n.Equals(block.Name, StringComparison.OrdinalIgnoreCase))
                .Cast<string>().Distinct(StringComparer.OrdinalIgnoreCase).ToArray();
        }
        var seen = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
        var inPath = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
        IEnumerable<RebuildObject> Visit(RebuildObject item)
        {
            if (seen.Contains(item.Name) || !inPath.Add(item.Name)) yield break;
            foreach (var name in dependencies[item.Name])
                foreach (var child in Visit(names[name])) yield return child;
            inPath.Remove(item.Name);
            seen.Add(item.Name);
            yield return item;
        }
        foreach (var item in blocks.OrderBy(b => b.Name == "Main" ? 2 : b.Language == "DB" ? 0 : 1))
            foreach (var result in Visit(item)) yield return result;
    }

    private static PlcBlockGroup ResolveProgramGroup(PlcBlockGroup group, string path)
    {
        foreach (var name in path.Split(new[] { '/' }, StringSplitOptions.RemoveEmptyEntries))
            group = group.Groups.Find(name) ?? group.Groups.Create(name);
        return group;
    }

    private static PlcTypeGroup ResolveTypeGroup(PlcTypeGroup group, string path)
    {
        foreach (var name in path.Split(new[] { '/' }, StringSplitOptions.RemoveEmptyEntries))
            group = group.Groups.Find(name) ?? group.Groups.Create(name);
        return group;
    }

    private static PlcTagTableGroup ResolveTagGroup(PlcTagTableGroup group, string path)
    {
        foreach (var name in path.Split(new[] { '/' }, StringSplitOptions.RemoveEmptyEntries))
            group = group.Groups.Find(name) ?? group.Groups.Create(name);
        return group;
    }

    private static TechnologicalInstanceDBGroup ResolveTechnologyGroup(TechnologicalInstanceDBGroup group, string path)
    {
        foreach (var name in path.Split(new[] { '/' }, StringSplitOptions.RemoveEmptyEntries))
            group = group.Groups.Find(name) ?? group.Groups.Create(name);
        return group;
    }


    private static Dictionary<string, string> CaptureTechnology(TechnologicalInstanceDB axis)
    {
        var result = new Dictionary<string, string>(StringComparer.OrdinalIgnoreCase);
        foreach (var parameter in axis.Parameters)
        {
            try
            {
                object value = parameter.Value;
                if (value is string || (value?.GetType().IsPrimitive ?? false))
                    result[parameter.Name] = Convert.ToString(value, CultureInfo.InvariantCulture);
            }
            catch (EngineeringException) { /* SDK returns unavailable runtime-only parameters. */ }
        }
        return result;
    }

    private static void RestoreTechnology(TechnologicalInstanceDB axis, RebuildObject spec, List<string> operations)
    {
        operations.Add($"Created technology object {axis.Name}: {axis.OfSystemLibElement} {axis.OfSystemLibVersion}");
        var pending = spec.TechnologyParameters.Where(p => !string.IsNullOrWhiteSpace(p.Key))
            .OrderBy(p => IsEncoderType(p.Key) ? 3 :
                p.Key.EndsWith(".Type", StringComparison.Ordinal) ? 0 :
                p.Key.EndsWith(".DataConnection", StringComparison.Ordinal) ? 1 : 2).ToList();
        var failed = new List<string>();
        for (int pass = 0; pass < 2; pass++)
        {
            failed.Clear();
            foreach (var p in pending.ToArray())
            {
                try
                {
                    var parameter = axis.Parameters.Find(p.Key);
                    if (parameter == null) { failed.Add(p.Key + ": parameter not available"); continue; }
                    var current = parameter.Value;
                    if (Convert.ToString(current, CultureInfo.InvariantCulture) != p.Value)
                    {
                        if (current == null) { failed.Add(p.Key + ": value type not available"); continue; }
                        parameter.Value = Convert.ChangeType(p.Value, current.GetType(), CultureInfo.InvariantCulture);
                        if (Convert.ToString(parameter.Value, CultureInfo.InvariantCulture) != p.Value)
                        {
                            failed.Add(p.Key + ": readback differs");
                            continue;
                        }
                    }
                    pending.Remove(p);
                }
                catch (Exception ex) when (ex is EngineeringException or FormatException or InvalidCastException)
                {
                    failed.Add(p.Key + ": " + ex.Message);
                }
            }
        }
        foreach (var message in failed) operations.Add("Technology parameter not copied: " + message);
    }

    // A drive or encoder interface change can reset the encoder's measurement type.
    private static bool IsEncoderType(string name) =>
        System.Text.RegularExpressions.Regex.IsMatch(name, @"^Sensor\[\d+\]\.Type$");

    private static string ParentPath(string path)
    {
        var i = path.LastIndexOf('/');
        return i < 0 ? "" : path.Substring(0, i);
    }

    private static IEnumerable<(InstanceDB Block, string Path)> SystemInstances(PlcSoftware plc)
    {
        foreach (var entry in WalkSystemGroups(plc.BlockGroup.SystemBlockGroups, ""))
            foreach (var block in entry.Group.Blocks.OfType<InstanceDB>())
                yield return (block, entry.Path);
    }

    private static PlcSystemBlockGroup? FindSystemGroup(PlcSoftware plc, string path) =>
        WalkSystemGroups(plc.BlockGroup.SystemBlockGroups, "").FirstOrDefault(entry => entry.Path == path).Group;

    private static IEnumerable<(PlcSystemBlockGroup Group, string Path)> WalkSystemGroups(
        IEnumerable<PlcSystemBlockGroup> groups, string root)
    {
        foreach (var group in groups)
        {
            var path = root.Length == 0 ? group.Name : root + "/" + group.Name;
            yield return (group, path);
            foreach (var entry in WalkSystemGroups(group.Groups, path))
                yield return entry;
        }
    }

    private static void ActivateAssetCultures(Project project, IEnumerable<FileInfo> files, List<string> evidence)
    {
        var settings = project.LanguageSettings;
        var cultures = files.SelectMany(f => System.Xml.Linq.XDocument.Load(f.FullName).Descendants())
            .Where(x => x.Name.LocalName == "Culture" && !string.IsNullOrWhiteSpace(x.Value))
            .Select(x => x.Value.Trim()).Distinct(StringComparer.OrdinalIgnoreCase);
        foreach (var code in cultures)
        {
            var culture = CultureInfo.GetCultureInfo(code);
            if (settings.ActiveLanguages.Find(culture) != null) continue;
            var language = settings.Languages.Find(culture) ??
                throw new InvalidDataException("Project language is unavailable: " + code);
            settings.ActiveLanguages.Add(language);
            evidence.Add("Activated PLC source language " + code);
        }
    }

    private static IEnumerable<(TechnologicalInstanceDB Object, string Group)> AllTechnology(TechnologicalInstanceDBGroup group, string path)
    {
        foreach (var obj in group.TechnologicalObjects) yield return (obj, path);
        foreach (var child in group.Groups)
            foreach (var entry in AllTechnology(child, string.IsNullOrEmpty(path) ? child.Name : path + "/" + child.Name))
                yield return entry;
    }

    private static IEnumerable<RebuildItem> CaptureItems(IEnumerable<DeviceItem> items, string[] prefix)
    {
        foreach (var item in items)
        {
            var path = prefix.Concat(new[] { item.Name }).ToArray();
            yield return new RebuildItem { Path = path, Type = item.TypeIdentifier, Slot = item.PositionNumber,
                Addresses = item.Addresses.Where(a => a.StartAddress >= 0 && a.Length > 0)
                    .Select(a => new RebuildAddress { Direction = a.IoType.ToString(), Start = a.StartAddress, Bits = a.Length }).ToList() };
            foreach (var child in CaptureItems(item.DeviceItems, path)) yield return child;
        }
    }
}

