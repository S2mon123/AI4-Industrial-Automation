using System;
using System.Collections.Generic;
using System.Linq;
using System.IO;
using System.Text.Json;
using Siemens.Engineering;
using Siemens.Engineering.Compiler;
using Siemens.Engineering.SW;
using Siemens.Engineering.SW.Blocks;
using Siemens.Engineering.SW.Tags;
using Siemens.Engineering.SW.Types;

namespace SiemensPlcMcp;

internal enum AccessMode { ReadOnly, Create, Write }

public sealed class ToolHost
{
    public string? ProjectPath { get; }
    public string? SoftwarePath { get; }
    public int? PortalId { get; }
    public bool Writable { get; }
    private readonly bool create;

    public ToolHost(string[] args)
    {
        string? Value(string key)
        {
            int index = Array.IndexOf(args, key);
            if (index < 0) return null;
            if (index + 1 >= args.Length) throw new ArgumentException("Missing argument after " + key);
            return args[index + 1];
        }
        var target = Environment.GetEnvironmentVariable("SIEMENS_PLC_TEST_PROJECT");
        ProjectPath = Value("--project-path") ?? target;
        SoftwarePath = Value("--software-path");
        var pid = Value("--portal-id");
        if (pid != null) PortalId = int.TryParse(pid, out var id) && id > 0 ? id : throw new ArgumentException("Invalid Portal PID.");
        var mode = Value("--mode") ?? Environment.GetEnvironmentVariable("SIEMENS_PLC_MODE") ?? "read";
        create = mode == "create";
        Writable = mode == "write" && !String.IsNullOrWhiteSpace(target) && Path.IsPathRooted(target) &&
            String.Equals(Path.GetExtension(target), ".ap21", StringComparison.OrdinalIgnoreCase) && File.Exists(target) &&
            !String.IsNullOrWhiteSpace(ProjectPath) && TiaSdk.SamePath(ProjectPath!, target!);
    }

    internal void Require(AccessMode mode, string? requested = null)
    {
        if (mode == AccessMode.Create && !create) throw new InvalidOperationException("Set SIEMENS_PLC_MODE=create for a new offline project.");
        if (mode == AccessMode.Write && (!Writable || !File.Exists(ProjectPath) ||
            (requested != null && (!Path.IsPathRooted(requested) || !TiaSdk.SamePath(requested, ProjectPath!)))))
            throw new InvalidOperationException("Explicit write mode and matching SIEMENS_PLC_TEST_PROJECT required.");
    }

    internal string Read(string? name, Func<PlcSoftware, string> action, string? project = null) =>
        TiaSdk.InProject(project ?? ProjectPath, PortalId, current =>
        {
            var matches = TiaSdk.SoftwareIn(current).Where(s => s.Software is PlcSoftware);
            var selector = name ?? SoftwarePath;
            if (selector != null)
                matches = matches.Where(s => string.Equals(s.Software.Name, selector, StringComparison.OrdinalIgnoreCase) ||
                    string.Equals(s.Device + "/" + s.Software.Name, selector, StringComparison.OrdinalIgnoreCase));
            return action((PlcSoftware)TiaSdk.Pick(matches, "Select one PLC software instance.").Software);
        });

    internal string Write(string? name, Func<PlcSoftware, string> action)
    {
        Require(AccessMode.Write);
        return Read(name, action);
    }

    internal static string Run(Func<string> action)
    {
        try { return action(); }
        catch (Exception error) { return "ERROR\n" + Text.Describe(error); }
    }

    internal static string Json(object result) => JsonSerializer.Serialize(result, new JsonSerializerOptions { WriteIndented=true });
}

internal static class Text
{
    internal static string Describe(Exception error) => string.Join(" | ",
        Messages(error).Distinct());
    private static IEnumerable<string> Messages(Exception error)
    {
        for (Exception? value=error; value!=null; value=value.InnerException)
            yield return value.Message;
    }
}

internal static class PortalSession
{
    internal static Exception Wrap(Exception error) => error;
}

internal static class PlcNavigator
{
    internal sealed class BlockLocation(string path, string group, PlcBlock block)
    {
        public string Path { get; } = path;
        public string GroupPath { get; } = group;
        public PlcBlock Block { get; } = block;
    }

    internal sealed class TypeLocation(string path, PlcType type)
    {
        public string Path { get; } = path;
        public PlcType Type { get; } = type;
    }

    internal static IEnumerable<BlockLocation> AllBlocks(PlcSoftware plc) =>
        Blocks(plc.BlockGroup, "");
    private static IEnumerable<BlockLocation> Blocks(PlcBlockGroup group, string path)
    {
        foreach (var block in group.Blocks) yield return new BlockLocation(Child(path, block.Name), path, block);
        foreach (var subordinate in group.Groups)
            foreach (var row in Blocks(subordinate, Child(path, subordinate.Name))) yield return row;
    }

    internal static IEnumerable<(string Path, PlcTagTable Table)> AllTagTables(PlcSoftware plc) =>
        Tables(plc.TagTableGroup, "");
    private static IEnumerable<(string Path, PlcTagTable Table)> Tables(PlcTagTableGroup group, string path)
    {
        foreach (var table in group.TagTables) yield return (Child(path, table.Name), table);
        foreach (var subgroup in group.Groups)
            foreach (var row in Tables(subgroup, Child(path, subgroup.Name))) yield return row;
    }

    internal static IEnumerable<(string Path, PlcTag Tag)> AllTags(PlcSoftware plc) =>
        AllTagTables(plc).SelectMany(t => t.Table.Tags.Select(tag => (Child(t.Path, tag.Name), tag)));

    internal static IEnumerable<TypeLocation> AllTypes(PlcSoftware plc) =>
        Types(plc.TypeGroup, "");
    private static IEnumerable<TypeLocation> Types(PlcTypeGroup group, string path)
    {
        foreach (var type in group.Types) yield return new TypeLocation(Child(path, type.Name), type);
        foreach (var subgroup in group.Groups)
            foreach (var row in Types(subgroup, Child(path, subgroup.Name))) yield return row;
    }

    internal static string Child(string path, string name) => path.Length == 0 ? name : path + "/" + name;

    internal static CompilerResult Compile(IEngineeringServiceProvider item) =>
        (item.GetService<ICompilable>() ?? throw new InvalidOperationException("Compilation unavailable.")).Compile();

    internal static string DescribeCompilerResult(CompilerResult result) => TiaSdk.Render(result);
}
