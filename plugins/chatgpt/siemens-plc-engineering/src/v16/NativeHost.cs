// V16-only native host. Fixed offline project actions; no download or online API.
using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Text;
using System.Text.RegularExpressions;
using System.Web.Script.Serialization;
using Siemens.Engineering;
using Siemens.Engineering.Compiler;
using Siemens.Engineering.HW;
using Siemens.Engineering.HW.Features;
using Siemens.Engineering.SW;
using Siemens.Engineering.SW.Blocks;

internal static class Program
{
    [STAThread]
    private static int Main(string[] args)
    {
        Console.InputEncoding = new UTF8Encoding(false);
        Console.OutputEncoding = new UTF8Encoding(false);
        try { return Run(args); }
        catch (Exception ex)
        {
            string message; try { message = ex.Message; } catch { message = "(message unavailable)"; }
            string stack; try { stack = ex.StackTrace; } catch { stack = "(stack unavailable)"; }
            Console.WriteLine(new JavaScriptSerializer().Serialize(new {
                ok = false, phase = "bootstrap", type = ex.GetType().FullName, message = message,
                hresult = ex.HResult, stack = stack }));
            return 1;
        }
    }
    [System.Runtime.CompilerServices.MethodImpl(System.Runtime.CompilerServices.MethodImplOptions.NoInlining)]
    private static int Run(string[] args)
    {
        if (args.Length != 1) return 2;
        var json = new JavaScriptSerializer(); json.MaxJsonLength = 8000000;
        using (var engine = new V16Engine(Path.GetFullPath(args[0])))
        {
            string line;
            while ((line = Console.ReadLine()) != null)
            {
                string requestId = null;
                try
                {
                    var request = json.Deserialize<Dictionary<string, object>>(line);
                    object id; if (request.TryGetValue("request_id", out id)) requestId = Convert.ToString(id);
                    Console.WriteLine(json.Serialize(new { ok = true, request_id = requestId, data = engine.Handle(request) }));
                }
                catch (Exception ex)
                {
                    var chain = new List<string>();
                    for (var current = ex; current != null; current = current.InnerException)
                    {
                        string message;
                        try { message = current.Message; } catch { message = "(vendor message formatter unavailable)"; }
                        chain.Add(current.GetType().FullName + ": " + message);
                    }
                    Console.WriteLine(json.Serialize(new { ok = false, request_id = requestId,
                        type = ex.GetType().FullName, error = chain, hresult = ex.HResult, stack = ex.StackTrace,
                        automatic_retry = false }));
                }
                Console.Out.Flush();
            }
        }
        return 0;
    }
}

internal sealed partial class V16Engine : IDisposable
{
    private readonly string _root;
    private TiaPortal _portal;
    private string _projectPath;
    public V16Engine(string root) { _root = root.TrimEnd(Path.DirectorySeparatorChar); }
    private void Phase(string text)
    {
        Directory.CreateDirectory(_root);
        File.AppendAllText(Path.Combine(_root, "native-phase.log"),
            DateTime.UtcNow.ToString("o") + " " + text + Environment.NewLine);
    }
    private static string Str(Dictionary<string, object> req, string key, string fallback)
    { object value; return req.TryGetValue(key, out value) ? Convert.ToString(value) : fallback; }
    private string Bounded(string path)
    {
        var full = Path.GetFullPath(path);
        if (!full.StartsWith(_root + Path.DirectorySeparatorChar, StringComparison.OrdinalIgnoreCase))
            throw new InvalidOperationException("Path outside the configured demo workspace");
        return full;
    }
    private Project Project()
    {
        if (_portal == null || String.IsNullOrEmpty(_projectPath)) throw new InvalidOperationException("Create a demo first");
        return _portal.Projects.Single(p => String.Equals(p.Path.FullName, _projectPath, StringComparison.OrdinalIgnoreCase));
    }
    private static PlcSoftware Walk(DeviceItem item)
    {
        var container = item.GetService<SoftwareContainer>();
        if (container != null && container.Software is PlcSoftware) return (PlcSoftware)container.Software;
        foreach (var child in item.DeviceItems) { var found = Walk(child); if (found != null) return found; }
        return null;
    }
    private PlcSoftware Plc()
    {
        foreach (var device in Project().Devices)
            foreach (var item in device.DeviceItems) { var found = Walk(item); if (found != null) return found; }
        throw new InvalidOperationException("No PLC software in the owned demo project");
    }
    private PlcBlock MainBlock()
    {
        var blocks = Plc().BlockGroup.Blocks;
        var block = blocks.Find("Main") ?? blocks.FirstOrDefault(b => b.Number == 1);
        if (block == null) throw new InvalidOperationException("The new CPU has no OB1/Main block");
        return block;
    }
    private static object Message(CompilerResultMessage m)
    {
        return new { path = m.Path, date_time_utc = m.DateTime.ToUniversalTime().ToString("o"),
            state = m.State.ToString(), description = m.Description, errors = m.ErrorCount,
            warnings = m.WarningCount, messages = m.Messages.Select(Message).ToArray() };
    }
    private sealed class CompileReport
    {
        public string state; public int errors; public int warnings; public object[] messages;
    }
    private static CompileReport Compile(IEngineeringServiceProvider target)
    {
        var compilable = target.GetService<ICompilable>();
        if (compilable == null) throw new InvalidOperationException("PLC has no compiler service");
        var result = compilable.Compile();
        return new CompileReport { state = result.State.ToString(), errors = result.ErrorCount, warnings = result.WarningCount,
            messages = result.Messages.Select(Message).ToArray() };
    }
    public object Handle(Dictionary<string, object> req)
    {
        string action = Str(req, "action", "probe");
        if (action.StartsWith("hmi_", StringComparison.Ordinal)) return HmiHandle(req, action);
        if (action == "probe")
            return new { api = typeof(TiaPortal).Assembly.FullName,
                processes = TiaPortal.GetProcesses().Select(p => new { id = p.Id, path = p.Path.FullName,
                    project_path = p.ProjectPath == null ? null : p.ProjectPath.FullName, mode = p.Mode.ToString() }).ToArray(),
                project_creation_supported = true, online_operations = false };
        if (action == "open_owned")
        {
            string path = Bounded(Str(req, "project_path", ""));
            if (!File.Exists(path) || !path.EndsWith(".ap16", StringComparison.OrdinalIgnoreCase))
                throw new FileNotFoundException("Owned V16 project is missing", path);
            if (_portal != null && !String.Equals(_projectPath, path, StringComparison.OrdinalIgnoreCase))
                throw new InvalidOperationException("Connected to a different project; refusing to replace it");
            var running = TiaPortal.GetProcesses().Where(p => p.ProjectPath != null &&
                String.Equals(p.ProjectPath.FullName, path, StringComparison.OrdinalIgnoreCase)).ToArray();
            if (running.Length > 1) throw new InvalidOperationException("Ambiguous demo portal");
            Phase("OPEN_OWNED_BEGIN " + path);
            if (_portal == null && running.Length == 1) { Phase("ATTACH_AUTHORIZATION_MAY_BE_REQUIRED"); _portal = running[0].Attach(); }
            else if (_portal == null)
            {
                Phase("START_PORTAL_AUTHORIZATION_MAY_BE_REQUIRED");
                _portal = new TiaPortal(TiaPortalMode.WithUserInterface);
                Phase("PORTAL_READY pid=" + _portal.GetCurrentProcess().Id);
                _portal.Projects.Open(new FileInfo(path));
            }
            _projectPath = path;
            string folder = Bounded(Str(req, "artifact_directory", ""));
            Directory.CreateDirectory(folder);
            string baseline = Path.Combine(folder, "Main_recovery_before_" + DateTime.UtcNow.ToString("yyyyMMddTHHmmssfff") + ".xml");
            MainBlock().Export(new FileInfo(baseline), ExportOptions.WithDefaults);
            Phase("OPEN_OWNED_READY");
            return new { project_path = path, main_export = baseline, portal_pid = _portal.GetCurrentProcess().Id };
        }
        if (action == "create")
        {
            if (_portal != null) throw new InvalidOperationException("This host already owns a portal");
            string name = Str(req, "name", "Motor_SealIn_Reversing");
            if (!Regex.IsMatch(name, "^[A-Za-z][A-Za-z0-9_]{0,47}$")) throw new ArgumentException("Invalid demo name");
            if (Directory.Exists(Path.Combine(_root, name))) throw new IOException("Demo directory exists; refusing overwrite");
            Directory.CreateDirectory(_root);
            bool show; Boolean.TryParse(Str(req, "with_ui", "false"), out show);
            Phase("START_PORTAL requested; with_ui=" + show);
            _portal = new TiaPortal(show ? TiaPortalMode.WithUserInterface : TiaPortalMode.WithoutUserInterface);
            Phase("PORTAL_READY pid=" + _portal.GetCurrentProcess().Id);
            var project = _portal.Projects.Create(new DirectoryInfo(_root), name);
            _projectPath = project.Path.FullName;
            Phase("PROJECT_CREATED " + _projectPath);
            var device = project.Devices.CreateWithItem(Str(req, "cpu_type", "OrderNumber:6ES7 214-1AG40-0XB0/V4.2"),
                "Motor_CPU", "Motor_Station");
            Phase("CPU_CREATED");
            var plc = Plc();
            var table = plc.TagTableGroup.TagTables.Create("Motor_IO_Demo");
            var tags = new[] { new[] { "Forward_Start", "%I0.0" }, new[] { "Reverse_Start", "%I0.1" },
                new[] { "Stop_OK", "%I0.2" }, new[] { "Overload_OK", "%I0.3" },
                new[] { "Forward_Run", "%Q0.0" }, new[] { "Reverse_Run", "%Q0.1" } };
            foreach (var tag in tags) table.Tags.Create(tag[0], "Bool", tag[1]);
            Phase("TAGS_CREATED");
            var compile = Compile(plc);
            Phase("INITIAL_COMPILE_RETURNED");
            string artifacts = Bounded(Path.Combine(_root, "artifacts", name)); Directory.CreateDirectory(artifacts);
            string baseline = Path.Combine(artifacts, "Main_before.xml");
            MainBlock().Export(new FileInfo(baseline), ExportOptions.WithDefaults);
            table.Export(new FileInfo(Path.Combine(artifacts, "Motor_IO_Demo.xml")), ExportOptions.WithDefaults);
            project.Save();
            Phase("BASELINE_EXPORTED_AND_SAVED");
            return new { project_path = _projectPath, main_export = baseline, artifact_directory = artifacts,
                cpu_type = Str(req, "cpu_type", "OrderNumber:6ES7 214-1AG40-0XB0/V4.2"),
                compile = compile, tags = tags, portal_pid = _portal.GetCurrentProcess().Id };
        }
        if (action == "review_show")
        {
            var opening = new Dictionary<string, object> {
                { "action", "open_owned" }, { "project_path", Str(req, "project_path", "") },
                { "artifact_directory", Str(req, "artifact_directory", "") } };
            Handle(opening);
            var project = Project();
            if (project.Devices.Count != 1) throw new InvalidOperationException("Expected the single demo station");
            Phase("REVIEW_DEVICE_COMPILE_BEGIN");
            var compiled = Compile((IEngineeringServiceProvider)project.Devices.First());
            var plc = Plc(); var block = MainBlock();
            string folder = Bounded(Str(req, "artifact_directory", ""));
            string mainFile = Path.Combine(folder, "Main_review.xml");
            block.Export(new FileInfo(mainFile), ExportOptions.WithDefaults);
            var table = plc.TagTableGroup.TagTables.Find("Motor_IO_Demo");
            if (table == null) throw new InvalidOperationException("Motor IO table missing");
            string tagFile = Path.Combine(folder, "Motor_IO_review.xml");
            table.Export(new FileInfo(tagFile), ExportOptions.WithDefaults);
            var tags = table.Tags.Select(t => new { name = t.Name, data_type = t.DataTypeName,
                address = t.LogicalAddress }).ToArray();
            var blocks = plc.BlockGroup.Blocks.Select(b => new { name = b.Name, number = b.Number,
                language = b.ProgrammingLanguage.ToString(), consistent = b.IsConsistent }).ToArray();
            if (_portal.GetCurrentProcess().Mode != TiaPortalMode.WithUserInterface)
                throw new InvalidOperationException("Review requires a Portal with UI");
            block.ShowInEditor();
            Phase("REVIEW_MAIN_SHOWN pid=" + _portal.GetCurrentProcess().Id);
            return new { project_path = _projectPath, portal_pid = _portal.GetCurrentProcess().Id,
                main_export = mainFile, tag_export = tagFile, tags = tags, blocks = blocks,
                compile_scope = "Device hardware and software", compile = compiled,
                shown_in_editor = true, source_imported = false, project_save_requested = false, downloaded = false };
        }
        if (action == "import_compile_export")
        {
            string file = Bounded(Str(req, "xml", ""));
            if (!File.Exists(file)) throw new FileNotFoundException("LAD XML missing", file);
            var plc = Plc();
            Phase("LAD_IMPORT_BEGIN");
            using (var access = _portal.ExclusiveAccess("Import motor demo LAD"))
            using (var transaction = access.Transaction(Project(), "Import motor seal-in LAD"))
            {
                if (access.IsCancellationRequested) throw new OperationCanceledException("Exclusive access cancelled");
                plc.BlockGroup.Blocks.Import(new FileInfo(file), ImportOptions.Override);
                transaction.CommitOnDispose();
            }
            Phase("LAD_IMPORT_FINISHED");
            // Compile and Save are prohibited inside an Openness transaction.
            var compiled = Compile(plc);
            Phase("LAD_COMPILE_RETURNED");
            if (compiled.errors != 0)
                return new { project_path = _projectPath, compile = compiled, saved = false,
                    main_export = (string)null, downloaded = false };
            Project().Save();
            string after = Path.Combine(Path.GetDirectoryName(file), "Main_after.xml");
            MainBlock().Export(new FileInfo(after), ExportOptions.WithDefaults);
            if (Str(req, "show", "false").ToLowerInvariant() == "true" &&
                _portal.GetCurrentProcess().Mode == TiaPortalMode.WithUserInterface) MainBlock().ShowInEditor();
            return new { project_path = _projectPath, main_export = after,
                language = MainBlock().ProgrammingLanguage.ToString(), compile = compiled, saved = true,
                downloaded = false };
        }
        if (action == "save") { Project().Save(); return new { project_path = _projectPath }; }
        throw new ArgumentException("Unknown fixed action");
    }
    public void Dispose() { if (_portal != null) { _portal.Dispose(); _portal = null; } }
}
