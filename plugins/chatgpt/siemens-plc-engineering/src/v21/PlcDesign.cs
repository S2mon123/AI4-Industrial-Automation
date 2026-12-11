using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Text.Json;

namespace SiemensPlcMcp;

internal sealed class LadDesign
{
    public int Version { get; set; }
    public string Brief { get; set; } = "";
    public List<string> Assumptions { get; set; } = new();
    public List<LadRequirement> Requirements { get; set; } = new();
    public LadPlan Plan { get; set; } = new();
    public List<LadScenario> Scenarios { get; set; } = new();
}

internal sealed class LadRequirement
{
    public string Id { get; set; } = "";
    public string Statement { get; set; } = "";
    public List<LadNetworkRef> Networks { get; set; } = new();
}

internal sealed class LadNetworkRef
{
    public string Block { get; set; } = "";
    public int Network { get; set; }
}

internal sealed class LadScenario
{
    public string Name { get; set; } = "";
    public List<string> Covers { get; set; } = new();
    public List<LadScan> Scans { get; set; } = new();
}

internal sealed class LadScan
{
    public Dictionary<string, bool> Inputs { get; set; } = new();
    public Dictionary<string, bool> Expect { get; set; } = new();
}

internal static partial class LadderProject
{
    internal static string CheckDesign(string designPath, string outputPath)
    {
        var design = LoadDesign(designPath);
        var results = CheckScans(design);
        var output = Fresh(outputPath);
        return ExportDesign(design, results, output);
    }

    internal static string BuildDesign(string designPath, string outputPath)
    {
        var design = LoadDesign(designPath);
        var results = CheckScans(design);
        var output = Fresh(outputPath);
        ExportDesign(design, results, output);
        return Build(Path.Combine(output.FullName, "lad-plan.json"), Path.Combine(output.FullName, "engineering"), null);
    }

    internal static string BuildDesignFromMcp(string designPath, string outputPath) =>
        RunLogicProcess(typeof(LadderProject).Assembly.Location,
            $"--plc-build-design \"{Path.GetFullPath(designPath)}\" \"{Path.GetFullPath(outputPath).TrimEnd(Path.DirectorySeparatorChar)}\"",
            "Offline PLC design build");

    private static string ExportDesign(LadDesign design, object results, DirectoryInfo output)
    {
        string Write(string name, object value)
        {
            var path = Path.Combine(output.FullName, name);
            File.WriteAllText(path, JsonSerializer.Serialize(value, LadderPlan.JsonOptions));
            return path;
        }

        var designPath = Write("design.json", design);
        var planPath = Write("lad-plan.json", design.Plan);
        var checksPath = Write("scenario-results.json", results);
        return JsonSerializer.Serialize(new { design = designPath, plan = planPath, checks = checksPath }, LadderPlan.JsonOptions);
    }

    private static LadDesign LoadDesign(string path)
    {
        var design = JsonSerializer.Deserialize<LadDesign>(File.ReadAllText(path), LadderPlan.JsonOptions)
            ?? throw new InvalidDataException("Empty PLC design.");
        if (design.Version != 1 || string.IsNullOrWhiteSpace(design.Brief) ||
            design.Requirements.Count == 0 || design.Scenarios.Count == 0)
            throw new InvalidDataException("A version 1 design needs a brief, requirements and scenarios.");
        LadderPlan.Validate(design.Plan);
        var organizationBlocks = design.Plan.Blocks.Where(b => b.Kind == "ob").ToArray();
        if (design.Plan.CatalogCpu == null || !design.Plan.CompileHardware || design.Plan.Documents.Count != 0 ||
            organizationBlocks.Length != 1 || organizationBlocks[0].Name != "Main")
            throw new InvalidDataException("A standalone design needs a catalog CPU, hardware compilation and only Main OB, and takes no source documents.");
        var blocks = design.Plan.Blocks.ToDictionary(b => b.Name, StringComparer.OrdinalIgnoreCase);
        var requirements = new HashSet<string>(StringComparer.Ordinal);
        foreach (var requirement in design.Requirements)
        {
            if (string.IsNullOrWhiteSpace(requirement.Id) || string.IsNullOrWhiteSpace(requirement.Statement) ||
                !requirements.Add(requirement.Id) || requirement.Networks.Count == 0)
                throw new InvalidDataException("Every requirement needs a unique ID, a statement and a network reference.");
            foreach (var location in requirement.Networks)
                if (!blocks.TryGetValue(location.Block, out var block) || location.Network < 1 || location.Network > block.Rungs.Count)
                    throw new InvalidDataException($"Unknown network for {requirement.Id}: {location.Block}/{location.Network}");
        }
        var covered = new HashSet<string>(StringComparer.Ordinal);
        var scenarios = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
        foreach (var scenario in design.Scenarios)
        {
            if (string.IsNullOrWhiteSpace(scenario.Name) || !scenarios.Add(scenario.Name) ||
                scenario.Covers.Count == 0 || scenario.Scans.Count == 0 ||
                scenario.Covers.Any(id => !requirements.Contains(id)))
                throw new InvalidDataException("Scenario needs a unique name, known requirements and scans: " + scenario.Name);
            covered.UnionWith(scenario.Covers);
        }
        if (!requirements.SetEquals(covered))
            throw new InvalidDataException("Requirements without a scenario: " + string.Join(", ", requirements.Except(covered)));
        return design;
    }

    private static object CheckScans(LadDesign design)
    {
        var blocks = design.Plan.Blocks.ToDictionary(b => b.Name, StringComparer.OrdinalIgnoreCase);
        var cyclic = new List<LadRung>();
        void Expand(LadBlock block)
        {
            foreach (var rung in block.Rungs)
            {
                if (rung.Timer != null || rung.Target.StartsWith("#", StringComparison.Ordinal) ||
                    rung.Branches.SelectMany(b => b).Any(c => c.EqualsValue != null || c.Tag.StartsWith("#", StringComparison.Ordinal)))
                    throw new InvalidDataException("Scan checks support global Bool contacts/coils and FC calls: " + block.Name);
                if (rung.Action == "call")
                {
                    if (rung.Branches.Count != 0 || !blocks.TryGetValue(rung.Target, out var child))
                        throw new InvalidDataException("Scan checks require unconditional calls to authored FCs: " + rung.Target);
                    Expand(child);
                }
                else cyclic.Add(rung);
            }
        }
        Expand(blocks["Main"]);
        var written = cyclic.Select(r => r.Target).ToHashSet(StringComparer.OrdinalIgnoreCase);
        var tagNames = design.Plan.Tags.Where(t => t.Type == "Bool").Select(t => t.Name).ToArray();
        var scenarioReports = new List<object>();
        foreach (var scenario in design.Scenarios)
        {
            var values = tagNames.ToDictionary(name => name, _ => false, StringComparer.OrdinalIgnoreCase);
            var scans = new List<object>();
            for (int index = 0; index < scenario.Scans.Count; index++)
            {
                var scan = scenario.Scans[index];
                var id = $"{scenario.Name}, scan {index + 1}";
                if (scan.Expect.Count == 0)
                    throw new InvalidDataException("Scan needs at least one expected output: " + id);
                foreach (var input in scan.Inputs)
                {
                    if (!values.ContainsKey(input.Key) || written.Contains(input.Key))
                        throw new InvalidDataException($"Unknown or program-written input {input.Key} in {id}.");
                    values[input.Key] = input.Value;
                }
                foreach (var rung in cyclic)
                {
                    bool enable = rung.Branches.Count == 0 ||
                        rung.Branches.Any(branch => branch.All(contact => values[contact.Tag] != contact.Closed));
                    if (rung.Action == "coil" || enable)
                        values[rung.Target] = rung.Action != "reset" && enable;
                }
                var observed = new Dictionary<string, bool>();
                foreach (var expected in scan.Expect)
                {
                    if (!written.Contains(expected.Key))
                        throw new InvalidDataException($"Unknown or unwritten expected output {expected.Key} in {id}.");
                    bool actual = values[expected.Key];
                    if (actual != expected.Value)
                        throw new InvalidDataException($"{id}: {expected.Key} expected {expected.Value}, observed {actual}.");
                    observed.Add(expected.Key, actual);
                }
                scans.Add(new { scan = index + 1, inputs = scan.Inputs, expected = scan.Expect, observed });
            }
            scenarioReports.Add(new { scenario.Name, scenario.Covers, scans });
        }
        return new { method = "Boolean LAD plan scan evaluation", status = "passed", scenarios = scenarioReports };
    }
}
