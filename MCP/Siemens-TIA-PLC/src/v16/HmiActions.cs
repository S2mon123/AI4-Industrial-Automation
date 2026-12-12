// Classic WinCC V16 isolated authoring; public API only, no runtime/download.
using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using Siemens.Engineering;
using Siemens.Engineering.HW;
using Siemens.Engineering.HW.Features;
using Siemens.Engineering.Hmi;

internal sealed partial class V16Engine
{
    private static object HmiModel(IEngineeringObject node, int depth)
    {
        var attributes = new List<object>();
        foreach (var info in node.GetAttributeInfos())
        {
            object value = null; string error = null;
            try { var v = node.GetAttribute(info.Name); value = v == null ? null : v.ToString(); }
            catch (Exception ex) { error = ex.Message; }
            attributes.Add(new { name = info.Name, access = info.AccessMode.ToString(), value = value, error = error });
        }
        var compositions = new List<object>();
        if (depth > 0) foreach (var info in node.GetCompositionInfos())
        {
            try
            {
                var raw = node.GetComposition(info.Name);
                if (raw is IEngineeringObject) { compositions.Add(new { name = info.Name, child = HmiModel((IEngineeringObject)raw, depth - 1) }); continue; }
                var composition = (IEngineeringComposition)raw;
                var creation = composition.GetCreationInfos().Select(c => new { type = c.Type.FullName,
                    parameters = c.ParameterInfos.Select(p => p.Name).ToArray() }).ToArray();
                var children = new List<object>();
                foreach (var item in (System.Collections.IEnumerable)composition)
                    if (children.Count < 32 && item is IEngineeringObject) children.Add(HmiModel((IEngineeringObject)item, depth - 1));
                compositions.Add(new { name = info.Name, creation = creation, children = children });
            }
            catch (Exception ex) { compositions.Add(new { name = info.Name, error = ex.Message }); }
        }
        return new { type = node.GetType().FullName, attributes = attributes, compositions = compositions };
    }
    private static HmiTarget HmiWalk(DeviceItem item)
    {
        var c = item.GetService<SoftwareContainer>();
        if (c != null && c.Software is HmiTarget) return (HmiTarget)c.Software;
        foreach (var child in item.DeviceItems) { var h = HmiWalk(child); if (h != null) return h; }
        return null;
    }
    private List<HmiTarget> HmiTargets()
    {
        var found = new List<HmiTarget>();
        foreach (var d in Project().Devices)
            foreach (var i in d.DeviceItems) { var h = HmiWalk(i); if (h != null) found.Add(h); }
        return found;
    }
    private HmiTarget Hmi()
    {
        var found = HmiTargets();
        if (found.Count != 1) throw new InvalidOperationException("Expected exactly one classic HmiTarget, found " + found.Count);
        return found[0];
    }
    private object HmiSummary()
    {
        var targets = HmiTargets();
        if (targets.Count != 1) return new { project_path = _projectPath, portal_pid = _portal.GetCurrentProcess().Id,
            target_count = targets.Count, devices = Project().Devices.Select(d => d.Name).ToArray() };
        var h = targets[0];
        return new { project_path = _projectPath, portal_pid = _portal.GetCurrentProcess().Id, hmi_name = h.Name,
            screens = h.ScreenFolder.Screens.Select(s => s.Name).ToArray(),
            tables = h.TagFolder.TagTables.Select(t => new { name = t.Name, tags = t.Tags.Select(x => x.Name).ToArray() }).ToArray(),
            connections = h.Connections.Select(c => c.Name).ToArray(), runtime_started = false, downloaded = false };
    }
    private object HmiHandle(Dictionary<string, object> req, string action)
    {
        string folder = Bounded(Str(req, "artifact_directory", Path.Combine(_root, "hmi-artifacts")));
        Directory.CreateDirectory(folder);
        if (action == "hmi_create")
        {
            if (_portal != null) throw new InvalidOperationException("Host already connected; do not replace its project");
            string name = Str(req, "name", "HMI_Motor_Test");
            if (!System.Text.RegularExpressions.Regex.IsMatch(name, "^[A-Za-z][A-Za-z0-9_]{0,47}$")) throw new ArgumentException("Invalid name");
            if (Directory.Exists(Path.Combine(_root, name))) throw new IOException("Project exists; use hmi_open");
            Phase("HMI_START_PORTAL_AUTHORIZATION_MAY_BE_REQUIRED");
            _portal = new TiaPortal(TiaPortalMode.WithUserInterface);
            Phase("HMI_PORTAL_READY pid=" + _portal.GetCurrentProcess().Id);
            var p = _portal.Projects.Create(new DirectoryInfo(_root), name);
            _projectPath = p.Path.FullName; p.Save();
            Phase("HMI_PROJECT_CREATED " + _projectPath);
            p.Devices.CreateWithItem(Str(req, "device_type", "OrderNumber:6AV2 124-0GC01-0AX0/16.0.0.0"), "HMI_Motor", null);
            Phase("HMI_DEVICE_CREATED"); p.Save();
            foreach (var screen in Hmi().ScreenFolder.Screens)
                screen.Export(new FileInfo(Path.Combine(folder, "baseline_" + screen.Name + ".xml")), ExportOptions.WithDefaults);
            return HmiSummary();
        }
        if (action == "hmi_open")
        {
            string path = Bounded(Str(req, "project_path", ""));
            if (!File.Exists(path) || !path.EndsWith(".ap16", StringComparison.OrdinalIgnoreCase)) throw new FileNotFoundException("V16 project missing", path);
            if (_portal != null && !String.Equals(path, _projectPath, StringComparison.OrdinalIgnoreCase)) throw new InvalidOperationException("Different project already connected");
            if (_portal == null)
            {
                var running = TiaPortal.GetProcesses().Where(p => p.ProjectPath != null && String.Equals(p.ProjectPath.FullName, path, StringComparison.OrdinalIgnoreCase)).ToArray();
                if (running.Length > 1) throw new InvalidOperationException("Ambiguous portal");
                if (running.Length == 1) _portal = running[0].Attach();
                else { _portal = new TiaPortal(TiaPortalMode.WithUserInterface); _portal.Projects.Open(new FileInfo(path)); }
                _projectPath = path;
            }
            return HmiSummary();
        }
        if (action == "hmi_device")
        {
            if (Project().Devices.Count != 0) throw new InvalidOperationException("Device already present; inspect it first");
            Project().Devices.CreateWithItem(Str(req, "device_type", ""), "HMI_Motor", null); Project().Save();
            return HmiSummary();
        }
        if (action == "hmi_status") return HmiSummary();
        if (action == "hmi_show")
        {
            var screen = Hmi().ScreenFolder.Screens.Find("Motor_Control");
            if (screen == null) throw new InvalidOperationException("Motor_Control missing");
            var show = (screen as object) as IShowable;
            if (show == null) throw new NotSupportedException("V16 Screen exposes no IShowable service");
            show.ShowInEditor();
            Phase("HMI_SCREEN_SHOWN Motor_Control");
            return new { project_path = _projectPath, portal_pid = _portal.GetCurrentProcess().Id,
                screen_name = screen.Name, shown_in_editor = true, method = "IShowable.ShowInEditor", runtime_started = false };
        }
        if (action == "hmi_metadata")
        {
            var screen = Hmi().ScreenFolder.Screens.Find("Motor_Control");
            if (screen == null) throw new InvalidOperationException("Screen missing");
            return new { target = HmiModel((IEngineeringObject)Hmi(), 2),
                overview = HmiModel((IEngineeringObject)Hmi().ScreenOverview, 2),
                screen = HmiModel((IEngineeringObject)screen, 3) };
        }
        if (action == "hmi_import")
        {
            string file = Bounded(Str(req, "xml", ""));
            if (!File.Exists(file)) throw new FileNotFoundException("Import XML missing", file);
            string kind = Str(req, "kind", "screen"); var h = Hmi();
            Phase("HMI_IMPORT_BEGIN " + kind);
            if (kind == "screen") h.ScreenFolder.Screens.Import(new FileInfo(file), ImportOptions.Override);
            else if (kind == "tags") h.TagFolder.TagTables.Import(new FileInfo(file), ImportOptions.Override);
            else if (kind == "connection") h.Connections.Import(new FileInfo(file), ImportOptions.Override);
            else throw new ArgumentException("Supported kinds: screen, tags, connection");
            Phase("HMI_IMPORT_FINISHED " + kind);
        }
        if (action == "hmi_import" || action == "hmi_export" || action == "hmi_compile")
        {
            var h = Hmi();
            h.ScreenOverview.Export(new FileInfo(Path.Combine(folder, "ScreenOverview.xml")), ExportOptions.WithDefaults);
            foreach (var s in h.ScreenFolder.Screens) s.Export(new FileInfo(Path.Combine(folder, "screen_" + s.Name + ".xml")), ExportOptions.WithDefaults);
            foreach (var t in h.TagFolder.TagTables) t.Export(new FileInfo(Path.Combine(folder, "tags_" + t.Name + ".xml")), ExportOptions.WithDefaults);
            foreach (var c in h.Connections) c.Export(new FileInfo(Path.Combine(folder, "connection_" + c.Name + ".xml")), ExportOptions.WithDefaults);
            if (action == "hmi_compile")
            {
                Phase("HMI_COMPILE_BEGIN");
                var result = Compile((IEngineeringServiceProvider)h);
                if (result.errors == 0) Project().Save();
                Phase("HMI_COMPILE_FINISHED errors=" + result.errors + " warnings=" + result.warnings);
                return new { summary = HmiSummary(), compile = result, saved = result.errors == 0, export_directory = folder, runtime_verified = false };
            }
            return new { summary = HmiSummary(), export_directory = folder };
        }
        if (action == "hmi_save") { Project().Save(); return HmiSummary(); }
        throw new ArgumentException("Unknown fixed HMI action");
    }
}
