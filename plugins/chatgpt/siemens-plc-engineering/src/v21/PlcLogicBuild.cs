using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Text;
using System.Xml.Linq;
using Siemens.Engineering;
using Siemens.Engineering.SW.Tags;

namespace SiemensPlcMcp;

internal static partial class LadderProject
{
    internal static string AnalyzeLogic(string manifestPath, string planPath)
    {
        var plan = Path.GetFullPath(planPath);
        RunLogicGenerator("analyze", Path.GetFullPath(manifestPath), plan);
        return plan;
    }

    internal static string BuildLogic(string planPath, string outputDirectory)
    {
        var output = Fresh(outputDirectory);
        var documents = Path.Combine(output.FullName, "logic-materials");
        RunLogicGenerator("generate", Path.GetFullPath(planPath), documents);
        return RebuildFromAssets(Path.Combine(documents, "rebuild.json"), Path.Combine(output.FullName, "engineering"),
            generatedLogic: true);
    }

    internal static string BuildLogicFromMcp(string planPath, string outputDirectory)
    {
        // Use the same entry point as the console build. The Openness process
        // starts in its own worker and inherits no MCP transport streams.
        var runtime = typeof(LadderProject).Assembly.Location;
        return RunLogicProcess(runtime,
            $"--plc-build-logic \"{Path.GetFullPath(planPath)}\" \"{Path.GetFullPath(outputDirectory).TrimEnd(Path.DirectorySeparatorChar)}\"",
            "Offline PLC build");
    }

    private static void RunLogicGenerator(string command, string input, string output)
    {
        var script = Path.Combine(AppDomain.CurrentDomain.BaseDirectory, "plc_logic_plan.py");
        if (!File.Exists(script))
            throw new FileNotFoundException("The PLC plan generator must be installed beside the MCP executable.", script);
        if (!File.Exists(input))
            throw new FileNotFoundException("PLC logic input was not found.", input);
        var python = Environment.GetEnvironmentVariable("SIEMENS_PLC_PLAN_PYTHON") ?? "python.exe";
        RunLogicProcess(python, $"\"{script}\" {command} \"{input}\" \"{output.TrimEnd(Path.DirectorySeparatorChar)}\"",
            "PLC plan " + command, timeoutMilliseconds: 120_000);
    }

    private static string RunLogicProcess(string executable, string arguments, string operation,
        int? timeoutMilliseconds = null)
    {
        var start = new ProcessStartInfo
        {
            FileName = executable,
            Arguments = arguments,
            UseShellExecute = false,
            CreateNoWindow = true,
            RedirectStandardInput = true,
            RedirectStandardOutput = true,
            RedirectStandardError = true,
            StandardOutputEncoding = Encoding.UTF8,
            StandardErrorEncoding = Encoding.UTF8
        };
        start.EnvironmentVariables["PYTHONIOENCODING"] = "utf-8";
        using var worker = Process.Start(start) ?? throw new InvalidOperationException("Could not start " + executable);
        worker.StandardInput.Close();
        var outputText = worker.StandardOutput.ReadToEndAsync();
        var errors = worker.StandardError.ReadToEndAsync();
        if (!worker.WaitForExit(timeoutMilliseconds ?? System.Threading.Timeout.Infinite))
        {
            worker.Kill();
            worker.WaitForExit();
            throw new TimeoutException(operation + " did not finish before its timeout.");
        }
        var stdout = outputText.GetAwaiter().GetResult().Trim();
        if (worker.ExitCode != 0)
        {
            var detail = errors.GetAwaiter().GetResult();
            if (string.IsNullOrWhiteSpace(detail)) detail = stdout;
            throw new InvalidDataException(operation + " failed: " + detail.Trim());
        }
        return stdout;
    }

    private static void CreateGeneratedTags(Project project, PlcTagTableGroup group, string name, FileInfo file,
        List<string> operations)
    {
        var model = XDocument.Load(file.FullName).Root!.Element("SW.Tags.PlcTagTable") ??
            throw new InvalidDataException("Missing generated tag table " + name);
        var actual = group.TagTables.Find(name);
        if (actual != null && actual.Tags.Any())
            throw new InvalidOperationException("Generated tag table must initially be empty: " + name);
        var table = actual ?? group.TagTables.Create(name);
        operations.Add("Prepared tag table " + name);
        foreach (var element in model.Element("ObjectList")!.Elements("SW.Tags.PlcTag"))
        {
            var props = element.Element("AttributeList")!;
            var tag = table.Tags.Create(props.Element("Name")!.Value, props.Element("DataTypeName")!.Value,
                props.Element("LogicalAddress")!.Value);
            bool accessible = bool.Parse(props.Element("ExternalAccessible")!.Value);
            bool visible = bool.Parse(props.Element("ExternalVisible")!.Value);
            bool writable = bool.Parse(props.Element("ExternalWritable")!.Value);
            if (tag.ExternalAccessible != accessible)
                tag.ExternalAccessible = accessible;
            if (tag.ExternalVisible != visible)
                tag.ExternalVisible = visible;
            if (tag.ExternalWritable != writable)
                tag.ExternalWritable = writable;
            foreach (var comment in element.Descendants("MultilingualTextItem").Select(x => x.Element("AttributeList")!))
            {
                var text = comment.Element("Text")!.Value;
                if (text.Length == 0) continue;
                var culture = CultureInfo.GetCultureInfo(comment.Element("Culture")!.Value);
                var language = project.LanguageSettings.ActiveLanguages.Find(culture) ??
                    throw new InvalidDataException("Tag language not active: " + culture.Name);
                tag.Comment.Items.Find(language).Text = text;
            }
            operations.Add($"Created PLC tag {name}/{tag.Name} : {tag.DataTypeName} @ {tag.LogicalAddress}");
        }
    }
}
