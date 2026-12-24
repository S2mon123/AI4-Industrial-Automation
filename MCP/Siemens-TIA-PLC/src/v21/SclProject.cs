using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Text;
using System.Security.Cryptography;
using System.Text.RegularExpressions;
using System.Text.Json;
using System.Threading;
using Siemens.Engineering;
using Siemens.Engineering.SW;
using Siemens.Engineering.SW.Blocks;
using Siemens.Engineering.SW.ExternalSources;

namespace SiemensPlcMcp;

internal static partial class LadderProject
{
    private static bool AbsoluteLocalPath(string path) => Regex.IsMatch(path, @"^[a-zA-Z]:[\\/]");

    internal static DirectoryInfo FreshArtifacts(string path)
    {
        if (!AbsoluteLocalPath(path)) throw new ArgumentException("Use an absolute local-drive output directory.");
        var folder = new DirectoryInfo(Path.GetFullPath(path));
        for (var current = folder; current != null; current = current.Parent)
            if (current.Exists && current.Attributes.HasFlag(FileAttributes.ReparsePoint))
                throw new IOException("Output parent cannot be a reparse point.");
        return Fresh(folder.FullName);
    }

    internal static object SourceEvidence(FileInfo file, string block, bool withDependencies)
    {
        file.Refresh();
        if (!file.Exists || file.Length == 0) throw new InvalidDataException("Vendor source export produced no bytes.");
        return new { block, file = file.FullName, bytes = file.Length, sha256 = Hash(file.FullName),
            withDependencies, dependencyClosureVerified = false, diskVerified = true };
    }

    private static string NormalSource(string file) => File.ReadAllText(file).Replace("\r\n", "\n").Trim();

    internal static string BuildScl(string sourcePath, string outputDirectory)
    {
        using var mutex = new Mutex(false, @"Local\EngiAxis.Siemens.V21.SclOffline");
        bool owned;
        try { owned = mutex.WaitOne(0); }
        catch (AbandonedMutexException) { owned = true; }
        if (!owned) throw new InvalidOperationException("Another offline SCL job is running; reconcile its result before starting a new job.");
        try { return BuildSclCore(sourcePath, outputDirectory); }
        finally { mutex.ReleaseMutex(); }
    }

    private static string BuildSclCore(string sourcePath, string outputDirectory)
    {
        if (!AbsoluteLocalPath(sourcePath)) throw new ArgumentException("Use an absolute local-drive UTF-8 .scl source.");
        var input = new FileInfo(Path.GetFullPath(sourcePath));
        if (!input.Exists || !input.Extension.Equals(".scl", StringComparison.OrdinalIgnoreCase)
            || input.Length == 0 || input.Length > 1024 * 1024)
            throw new InvalidDataException("Expected a nonempty .scl source of at most 1 MiB.");
        for (var parent = input.Directory; parent != null; parent = parent.Parent)
            if (parent.Attributes.HasFlag(FileAttributes.ReparsePoint)) throw new IOException("Source parent cannot be a reparse point.");
        if (input.Attributes.HasFlag(FileAttributes.ReparsePoint)) throw new IOException("Source cannot be a reparse point.");
        var bytes = File.ReadAllBytes(input.FullName);
        var text = new UTF8Encoding(false, true).GetString(bytes).TrimStart('\uFEFF');
        if (string.IsNullOrWhiteSpace(text)) throw new InvalidDataException("Source is empty.");
        var output = FreshArtifacts(outputDirectory);
        var staged = new FileInfo(Path.Combine(output.FullName, "input.scl"));
        File.WriteAllText(staged.FullName, text, new UTF8Encoding(true));
        var state = new Dictionary<string, object?> { ["status"] = "failed", ["inputSha256"] = BitConverter.ToString(SHA256.Create().ComputeHash(bytes)).Replace("-", "").ToLowerInvariant(),
            ["stagedSha256"] = Hash(staged.FullName), ["cpu"] = "OrderNumber:6ES7 214-1AG40-0XB0/V4.2",
            ["engine"] = "TIA Portal V21 Openness / new offline SCL project", ["runtimeVerified"] = false };
        var exports = output.CreateSubdirectory("exports");
        var reopened = output.CreateSubdirectory("reopened");
        string phase = "create", projectPath = "";
        void Stage(string value) { phase = value; File.WriteAllText(Path.Combine(output.FullName, "stage.txt"), value); }
        var expected = new Dictionary<string, string>(StringComparer.OrdinalIgnoreCase);
        try
        {
            lock (HeadlessGate)
            {
                using (var portal = new TiaPortal(TiaPortalMode.WithoutUserInterface))
                {
                    var project = portal.Projects.Create(output.CreateSubdirectory("project"), "SclOffline");
                    try
                    {
                        project.Devices.CreateWithItem((string)state["cpu"]!, "OfflineCPU", "OfflineStation");
                        var plc = FindPlc(project, "OfflineCPU", "OfflineStation");
                        state["before"] = Snapshot(project, plc);
                        Stage("generate SCL blocks");
                        var source = plc.ExternalSourceGroup.ExternalSources.CreateFromFile(staged.Name, staged.FullName);
                        PlcBlock[] generated;
                        try { generated = source.GenerateBlocksFromSource(GenerateBlockOption.None).OfType<PlcBlock>().ToArray(); }
                        finally { source.Delete(); }
                        if (generated.Length == 0 || generated.Length > 64) throw new InvalidDataException("Expected 1..64 generated program blocks.");
                        state["generated"] = generated.Select(b => new { b.Name, b.Number, language = b.ProgrammingLanguage.ToString() }).ToArray();
                        Stage("compile software");
                        var compiled = PlcNavigator.Compile(plc);
                        state["softwareCompile"] = CompilerReports.Capture(compiled);
                        if (compiled.ErrorCount != 0 || compiled.State.ToString() == "Error") throw new InvalidDataException("SCL software compile failed.");
                        Stage("export source readback");
                        var evidence = new List<object>();
                        foreach (var block in generated)
                        {
                            if (block is not IGenerateSource readable) throw new InvalidDataException("Generated block cannot be exported as source.");
                            // Fixed sequential filenames prevent block names from becoming filesystem paths.
                            var file = new FileInfo(Path.Combine(exports.FullName, expected.Count.ToString("D3") + ".scl"));
                            plc.ExternalSourceGroup.GenerateSource(new[] { readable }, file, GenerateOptions.None);
                            evidence.Add(SourceEvidence(file, block.Name, false));
                            expected.Add(block.Name, file.FullName);
                        }
                        state["exports"] = evidence;
                        state["after"] = Snapshot(project, plc);
                        Stage("save project");
                        project.Save();
                        projectPath = project.Path.FullName;
                    }
                    finally { project.Close(); }
                }
                Stage("reopen in independent worker and compare sources");
                var request = new SclReopenRequest { Exports = expected.ToDictionary(x => x.Key, x => Path.GetFileName(x.Value)) };
                File.WriteAllText(Path.Combine(output.FullName, "reopen-request.json"), ToolHost.Json(request), new UTF8Encoding(false));
                var runtime = typeof(LadderProject).Assembly.Location;
                var reopenedJson = RunLogicProcess(runtime,
                    $"--plc-scl-readback \"{output.FullName.TrimEnd(Path.DirectorySeparatorChar)}\"",
                    "SCL independent native readback", timeoutMilliseconds: 120_000);
                using var observed = JsonDocument.Parse(reopenedJson);
                state["reopen"] = observed.RootElement.GetProperty("blocks").Clone();
                var creatorPid = System.Diagnostics.Process.GetCurrentProcess().Id;
                var readerPid = observed.RootElement.GetProperty("process").GetInt32();
                if (creatorPid == readerPid) throw new InvalidDataException("Expected an independent native readback process.");
                state["creatorPid"] = creatorPid;
                state["readerPid"] = readerPid;
                state["independentReadbackProcess"] = true;
            }
            state["project"] = projectPath;
            state["status"] = "saved";
        }
        catch (Exception error) { state["phase"] = phase; state["error"] = Text.Describe(error); }
        var report = Path.Combine(output.FullName, "report.json");
        File.WriteAllText(report, ToolHost.Json(state), new UTF8Encoding(false));
        if (!Equals(state["status"], "saved")) throw new InvalidOperationException("SCL build failed at " + phase + ": " + state["error"] + " | Report: " + report);
        return ToolHost.Json(new { status = "saved", project = projectPath, report, generated = expected.Keys,
            savedReopened = true, independentReadbackProcess = true, nativeCompile = true, runtimeVerified = false });
    }

    private sealed class SclReopenRequest
    {
        public SclReopenRequest() { }
        public Dictionary<string, string> Exports { get; set; } = new();
    }

    internal static string ReadbackScl(string outputDirectory)
    {
        if (!AbsoluteLocalPath(outputDirectory)) throw new ArgumentException("Expected a local SCL build directory.");
        var output = new DirectoryInfo(Path.GetFullPath(outputDirectory));
        for (var parent = output; parent != null; parent = parent.Parent)
            if (parent.Exists && parent.Attributes.HasFlag(FileAttributes.ReparsePoint))
                throw new IOException("Readback parent cannot be a reparse point.");
        var file = new FileInfo(Path.Combine(output.FullName, "reopen-request.json"));
        if (!file.Exists || file.Length > 1024 * 1024 || !File.Exists(Path.Combine(output.FullName, ".lad-build")))
            throw new InvalidDataException("Expected a bounded generated SCL readback request.");
        var request = JsonSerializer.Deserialize<SclReopenRequest>(File.ReadAllText(file.FullName))
            ?? throw new InvalidDataException("Missing readback request.");
        if (request.Exports.Count == 0 || request.Exports.Count > 64
            || request.Exports.Values.Any(name => !Regex.IsMatch(name, @"^\d{3}\.scl$")))
            throw new InvalidDataException("Invalid source export manifest.");
        var destination = new DirectoryInfo(Path.Combine(output.FullName, "reopened"));
        if (!destination.Exists || destination.EnumerateFileSystemInfos().Any())
            throw new IOException("Readback output must be the empty generated reopened directory.");
        var projectPath = new FileInfo(Path.Combine(output.FullName, "project", "SclOffline", "SclOffline.ap21"));
        var readback = new List<object>();
        using (var portal = new TiaPortal(TiaPortalMode.WithoutUserInterface))
        {
            var project = portal.Projects.Open(projectPath);
            try
            {
                var plc = FindPlc(project, "OfflineCPU", "OfflineStation");
                foreach (var pair in request.Exports)
                {
                    var original = Path.Combine(output.FullName, "exports", pair.Value);
                    var block = PlcNavigator.AllBlocks(plc).Single(b => b.Block.Name == pair.Key).Block;
                    var actual = new FileInfo(Path.Combine(destination.FullName, readback.Count.ToString("D3") + ".scl"));
                    plc.ExternalSourceGroup.GenerateSource(new[] { (IGenerateSource)block }, actual, GenerateOptions.None);
                    SourceEvidence(actual, block.Name, false);
                    bool matches = NormalSource(actual.FullName) == NormalSource(original);
                    readback.Add(new { name = block.Name, file = actual.FullName, sha256 = Hash(actual.FullName), sourceMatches = matches });
                    if (!matches) throw new InvalidDataException("Saved/reopened source differs: " + block.Name);
                }
            }
            finally { project.Close(); }
        }
        return ToolHost.Json(new { blocks = readback, process = System.Diagnostics.Process.GetCurrentProcess().Id });
    }

}
