using System;
using System.Collections;
using System.Collections.Generic;
using System.Drawing;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Text.RegularExpressions;
using ABB.Robotics.Math;
using ABB.Robotics.RobotStudio;
using ABB.Robotics.RobotStudio.Stations;

namespace EngiAxis.RobotStudio
{
    internal static partial class Native
    {
        const string Module = "EAOffline";
        static string RapidName(Dictionary<string, object> a, string key)
        {
            string name = Text(a, key);
            if (!Regex.IsMatch(name, @"^[A-Za-z][A-Za-z0-9_]{0,30}$"))
                throw new Fault("INVALID_ARGUMENT", "Invalid RAPID name: " + name);
            return name;
        }
        static RsTask TaskOf()
        {
            var s = Own();
            return s.ActiveTask ?? s.DefaultTask;
        }
        static T Find<T>(string name) where T : ProjectObject
        {
            var items = Own().GetAllObjects().OfType<T>().Where(x => x.Name == name).ToArray();
            if (items.Length != 1)
                throw new Fault("OBJECT_NOT_FOUND_OR_AMBIGUOUS", name);
            return items[0];
        }
        static void Unique(string name)
        {
            if (Own().GetAllObjects().Any(x => x.Name == name))
                throw new Fault("NAME_EXISTS", name);
        }
        static Matrix4 Pose(Dictionary<string, object> a)
        {
            double[] q = { 1, 0, 0, 0 };
            if (a.ContainsKey("quaternion_wxyz"))
            {
                var arr = (IEnumerable)a["quaternion_wxyz"];
                q = arr.Cast<object>().Select(Convert.ToDouble).ToArray();
            }
            if (q.Length != 4 || q.Any(v => Double.IsNaN(v) || Double.IsInfinity(v)) || System.Math.Abs(q.Sum(v => v * v) - 1) > 1e-6)
                throw new Fault("INVALID_FRAME", "quaternion_wxyz must be normalized w,x,y,z.");
            return new Matrix4(new Vector3(Number(a, "x_mm") / 1000, Number(a, "y_mm") / 1000, Number(a, "z_mm") / 1000), new Quaternion(q));
        }
        static object Extended(string op, Dictionary<string, object> a)
        {
            switch (op)
            {
                case "rs_library_list":
                    {
                        string query = a.ContainsKey("query") ? Convert.ToString(a["query"]) : "IRB6700";
                        if (query.Length < 3)
                            throw new Fault("INVALID_ARGUMENT", "Use at least 3 characters.");
                        var roots = new[] { Path.Combine(System.Environment.GetFolderPath(System.Environment.SpecialFolder.CommonApplicationData), "ABB", "DistributionPackages2"), Path.Combine(System.Environment.GetFolderPath(System.Environment.SpecialFolder.CommonApplicationData), "ABB", "DistributionPackages") };
                        return new
                        {
                            files = roots.Where(Directory.Exists).SelectMany(r => Directory.EnumerateFiles(r, "*.rslib", SearchOption.AllDirectories)).Where(p => Path.GetFileName(p).IndexOf(query, StringComparison.OrdinalIgnoreCase) >= 0).Take(250).ToArray(),
                            source = "installed_official_library",
                            controller_scan = false
                        };
                    }
                case "rs_library_import":
                    {
                        var s = Own();
                        string file = Path.GetFullPath(Text(a, "library_path"));
                        var roots = new[] { Path.Combine(System.Environment.GetFolderPath(System.Environment.SpecialFolder.CommonApplicationData), "ABB", "DistributionPackages2") + Path.DirectorySeparatorChar, Path.Combine(System.Environment.GetFolderPath(System.Environment.SpecialFolder.CommonApplicationData), "ABB", "DistributionPackages") + Path.DirectorySeparatorChar };
                        if (!roots.Any(root => file.StartsWith(root, StringComparison.OrdinalIgnoreCase)) || !String.Equals(Path.GetExtension(file), ".rslib", StringComparison.OrdinalIgnoreCase) || !File.Exists(file))
                            throw new Fault("INVALID_LIBRARY", "Select an installed official .rslib from rs_library_list.");
                        string name = Text(a, "name");
                        Unique(name);
                        var component = s.GraphicComponents.AddLibraryComponent(file);
                        component.Name = name;
                        component.Transform.Matrix = Pose(a);
                        return new
                        {
                            id = component.UniqueId,
                            name = component.Name,
                            type = component.GetType().Name,
                            model = (component as Mechanism)?.ModelName,
                            source = file
                        };
                    }
                case "rs_cad_import":
                    {
                        var s = Own();
                        string path = PathIn(Text(a, "path"));
                        if (!File.Exists(path))
                            throw new Fault("NOT_FOUND", path);
                        if (!new[] { ".sat", ".step", ".stp", ".iges", ".igs" }.Contains(Path.GetExtension(path).ToLowerInvariant()))
                            throw new Fault("INVALID_ARGUMENT", "Supported CAD extensions: SAT/STEP/IGES; license dependent.");
                        string name = Text(a, "name");
                        Unique(name);
                        var p = Part.Load(path);
                        p.Name = name;
                        p.Transform.Matrix = Pose(a);
                        s.GraphicComponents.Add(p);
                        return new
                        {
                            id = p.UniqueId,
                            name = p.Name,
                            source = path
                        };
                    }
                case "rs_component_transform":
                    {
                        var c = Find<GraphicComponent>(Text(a, "name"));
                        c.Transform.Matrix = Pose(a);
                        return new
                        {
                            id = c.UniqueId,
                            matrix = c.Transform.Matrix.Elements,
                            units = "metres"
                        };
                    }
                case "rs_tool_create":
                    {
                        string name = RapidName(a, "name");
                        Unique(name);
                        var t = new RsToolData { Name = name, ModuleName = Module, RobotHold = true, StorageType = RapidStorageType.Persistent };
                        t.Frame.Matrix = Pose(a);
                        double mass = Number(a, "mass_kg", 1);
                        if (mass <= 0 || mass > 100)
                            throw new Fault("INVALID_ARGUMENT", "mass_kg must be in (0,100].");
                        t.LoadData = new RsLoadData(mass, new Vector3(0, 0, 0.1), new Quaternion(1, 0, 0, 0), new Vector3(0.003333, 0.003333, 0.000003));
                        TaskOf().DataDeclarations.Add(t);
                        TaskOf().ActiveTool = t;
                        return new
                        {
                            id = t.UniqueId,
                            name = t.Name,
                            tcp_matrix_m = t.Frame.Matrix.Elements
                        };
                    }
                case "rs_tool_attach":
                    {
                        var robot = Find<Mechanism>(Text(a, "robot"));
                        var part = Find<Part>(Text(a, "component"));
                        bool result = robot.AttachToFlange(part, true, Pose(a));
                        if (!result)
                            throw new Fault("ATTACH_FAILED", "ABB rejected flange attachment.");
                        return new
                        {
                            attached = true,
                            robot = robot.Name,
                            component = part.Name
                        };
                    }
                case "rs_workobject_create":
                    {
                        string name = RapidName(a, "name");
                        Unique(name);
                        var w = new RsWorkObject { Name = name, ModuleName = Module, RobotHold = false, UserFrameProgrammed = true };
                        w.UserFrame.Matrix = Pose(a);
                        w.ObjectFrame.Matrix = Matrix4.Identity;
                        TaskOf().DataDeclarations.Add(w);
                        TaskOf().ActiveWorkObject = w;
                        return new
                        {
                            id = w.UniqueId,
                            name = w.Name,
                            user_matrix_m = w.UserFrame.Matrix.Elements
                        };
                    }
                case "rs_tool_update_load":
                    {
                        var t = Find<RsToolData>(Text(a, "name"));
                        double mass = Number(a, "mass_kg", 1);
                        var cog = new Vector3(Number(a, "cog_x_mm") / 1000, Number(a, "cog_y_mm") / 1000, Number(a, "cog_z_mm", 100) / 1000);
                        if (mass <= 0 || mass > 100 || cog.Length() < 0.000001)
                            throw new Fault("INVALID_TOOL_LOAD", "Positive mass and non-zero defined load CoG are required.");
                        t.LoadData = new RsLoadData(mass, cog, new Quaternion(1, 0, 0, 0), new Vector3(0.003333, 0.003333, 0.000003));
                        validatedSignature = null;
                        syncedSignature = null;
                        return new
                        {
                            name = t.Name,
                            mass_kg = mass,
                            cog_mm = new[] { cog[0] * 1000, cog[1] * 1000, cog[2] * 1000 },
                            scope = "simplified_virtual_pen_load"
                        };
                    }
                case "rs_path_create":
                    return CreatePath(a);
                case "rs_path_update_points":
                    {
                        var path = Find<RsPathProcedure>(Text(a, "name"));
                        var moves = path.Instructions.Cast<RsMoveInstruction>().ToArray();
                        var points = ((IEnumerable)a["points"]).Cast<Dictionary<string, object>>().ToArray();
                        if (moves.Length != points.Length)
                            throw new Fault("POINT_COUNT_MISMATCH", "Update requires the existing instruction count.");
                        var poses = points.Select(p => { var xyz = ((IEnumerable)p["xyz_mm"]).Cast<object>().Select(Convert.ToDouble).ToArray(); if (xyz.Length != 3) throw new Fault("INVALID_ARGUMENT", "Expected XYZ."); return Pose(new Dictionary<string, object> { { "x_mm", xyz[0] }, { "y_mm", xyz[1] }, { "z_mm", xyz[2] }, { "quaternion_wxyz", a["quaternion_wxyz"] } }); }).ToArray();
                        for (int i = 0; i < moves.Length; i++)
                            moves[i].GetToRobTarget().Frame.Matrix = poses[i];
                        validatedSignature = null;
                        syncedSignature = null;
                        return new
                        {
                            name = path.Name,
                            updated = poses.Length,
                            requires_validation = true
                        };
                    }
                case "rs_path_read":
                    {
                        var p = Find<RsPathProcedure>(Text(a, "name"));
                        return new
                        {
                            name = p.Name,
                            module = p.ModuleName,
                            instructions = p.Instructions.Cast<RsInstruction>().Select(x => new { type = x.GetType().Name, arguments = x.InstructionArguments.Cast<RsInstructionArgument>().Select(v => new { name = v.Name, value = v.Value, enabled = v.Enabled }).ToArray() }).ToArray()
                        };
                    }
                case "rs_path_validate":
                    return ValidatePath(a);
                case "rs_collision_check":
                    {
                        var s = Own();
                        var first = Find<GraphicComponent>(Text(a, "first"));
                        var second = Find<GraphicComponent>(Text(a, "second"));
                        double clearance = Number(a, "clearance_mm", 1);
                        if (clearance < 0 || clearance > 100)
                            throw new Fault("INVALID_ARGUMENT", "clearance_mm must be in [0,100].");
                        var result = CollisionDetector.CheckCollision(first, second, clearance / 1000);
                        return new
                        {
                            first = first.Name,
                            second = second.Name,
                            state = result.ToString(),
                            scope = "current_pose_only",
                            entire_path_checked = false
                        };
                    }
                case "rs_trace_set":
                    {
                        var r = Find<Mechanism>(Text(a, "robot"));
                        if (!a.ContainsKey("enabled") || !(a["enabled"] is bool))
                            throw new Fault("INVALID_ARGUMENT", "enabled must be boolean.");
                        r.TraceTCP = (bool)a["enabled"];
                        return new
                        {
                            robot = r.Name,
                            enabled = r.TraceTCP,
                            type = "native_tcp_trace",
                            segmented_ink = false
                        };
                    }
                case "rs_trace_clear":
                    {
                        var r = Find<Mechanism>(Text(a, "robot"));
                        r.TraceTCP = false;
                        r.ClearTrace();
                        foreach (var part in Own().GraphicComponents.OfType<Part>().Where(p => p.Name.StartsWith("EAInk_")))
                            part.Color = Color.Black;
                        return new
                        {
                            robot = r.Name,
                            cleared = true,
                            measured_ink_preserved = true
                        };
                    }
                case "rs_frames_set":
                    {
                        bool visible = (bool)a["enabled"];
                        var all = Own().GetAllObjects();
                        foreach (var t in all.OfType<RsToolData>())
                            t.Visible = visible;
                        foreach (var w in all.OfType<RsWorkObject>())
                            w.Visible = visible;
                        foreach (var t in all.OfType<RsTarget>())
                            t.Visible = visible;
                        return new
                        {
                            enabled = visible,
                            poses_changed = false
                        };
                    }
                case "rs_controller_status":
                    return LocalControllerStatus();
                case "rs_controller_attach":
                    return AttachController(a);
                case "rs_component_read":
                    {
                        var c = Find<GraphicComponent>(Text(a, "name"));
                        var r = c as Mechanism;
                        return new
                        {
                            name = c.Name,
                            type = c.GetType().Name,
                            global_matrix_m = c.Transform.GlobalMatrix.Elements,
                            local_matrix_m = c.Transform.Matrix.Elements,
                            joints_radians = r?.GetJointValues(),
                            model = r?.ModelName,
                            task = r?.Task?.Name
                        };
                    }
                case "rs_rapid_sync":
                    return SyncRapid(a);
                case "rs_rapid_readback":
                    return RapidReadback(a);
                case "rs_screenshot":
                    return Screenshot(a);
                case "rs_runtime_diagnostics":
                    return RuntimeDiagnostics();
                case "rs_result_reset":
                    return ResetResults();
                case "rs_frame_diagnostics":
                    return FrameDiagnostics();
                case "rs_simulation_start":
                    return StartSimulation(a);
                case "rs_simulation_status":
                    Own();
                    return RunStatus();
                case "rs_simulation_stop":
                    if (!IsRunActive())
                        throw new Fault("NO_OWNED_RUN", "No active owned simulation.");
                    return EndRun("cancelled");
                case "rs_simulation_pause":
                    return PauseRun();
                case "rs_simulation_resume":
                    return ResumeRun();
                case "rs_pack_and_go":
                    {
                        var s = Own();
                        string path = PathIn(Text(a, "path"));
                        if (File.Exists(path))
                            throw new Fault("OUTPUT_EXISTS", path);
                        Directory.CreateDirectory(Path.GetDirectoryName(path));
                        var result = StationServices.PackAndGo(s, path);
                        if (!result.Success)
                            throw new Fault("PACK_FAILED", result.ToString());
                        return new
                        {
                            path,
                            success = result.Success,
                            bytes = new FileInfo(path).Length
                        };
                    }
                default:
                    throw new Fault("UNSUPPORTED_OPERATION", op);
            }
        }
        static object CreatePath(Dictionary<string, object> a)
        {
            var task = TaskOf();
            string name = RapidName(a, "name");
            Unique(name);
            var tool = Find<RsToolData>(Text(a, "tool"));
            var wobj = Find<RsWorkObject>(Text(a, "workobject"));
            if (tool.Parent != task || wobj.Parent != task)
                throw new Fault("INVALID_FRAME", "Tool/workobject must belong to the active task.");
            var points = ((IEnumerable)a["points"]).Cast<Dictionary<string, object>>().ToArray();
            if (points.Length < 2 || points.Length > 5000)
                throw new Fault("INVALID_ARGUMENT", "2-5000 points required.");
            double speed = Number(a, "speed_mm_s", 50);
            if (speed < 1 || speed > 500)
                throw new Fault("INVALID_ARGUMENT", "speed_mm_s must be in [1,500].");
            // Validate the entire request and names before creating any native objects.
            var poses = new List<Matrix4>();
            var motions = new List<MotionType>();
            for (int i = 0; i < points.Length; i++)
            {
                var p = points[i];
                var xyz = ((IEnumerable)p["xyz_mm"]).Cast<object>().Select(Convert.ToDouble).ToArray();
                if (xyz.Length != 3 || xyz.Any(v => Double.IsNaN(v) || Double.IsInfinity(v) || System.Math.Abs(v) > 10000))
                    throw new Fault("INVALID_ARGUMENT", "Invalid xyz_mm.");
                var args = new Dictionary<string, object> { { "x_mm", xyz[0] }, { "y_mm", xyz[1] }, { "z_mm", xyz[2] }, { "quaternion_wxyz", a["quaternion_wxyz"] } };
                poses.Add(Pose(args));
                string motion = Text(p, "motion");
                if (motion != "MoveL" && motion != "MoveJ")
                    throw new Fault("INVALID_ARGUMENT", "Use MoveL or MoveJ.");
                motions.Add(motion == "MoveL" ? MotionType.Linear : MotionType.Joint);
                Unique(name + "P" + i.ToString("D4"));
            }
            Project.UndoContext.BeginUndoStep("EngiAxis Create Path");
            try
            {
                var path = new RsPathProcedure(name) { ModuleName = Module, Synchronize = true, Visible = true };
                task.PathProcedures.Add(path);
                for (int i = 0; i < poses.Count; i++)
                {
                    var rt = new RsRobTarget { Name = name + "P" + i.ToString("D4"), ModuleName = Module };
                    rt.Frame.Matrix = poses[i];
                    task.DataDeclarations.Add(rt);
                    var target = new RsTarget(wobj, rt) { Name = rt.Name };
                    task.Targets.Add(target);
                    var move = new RsMoveInstruction(task, "Move", "Default", motions[i], wobj.Name, target.Name, tool.Name);
                    move.InstructionArguments["Speed"].Value = "[" + speed.ToString(CultureInfo.InvariantCulture) + ",100,100,100]";
                    move.InstructionArguments["Zone"].Value = "fine";
                    path.Instructions.Add(move);
                }
                return new
                {
                    id = path.UniqueId,
                    name = path.Name,
                    target_count = poses.Count,
                    rapid_synchronized = false,
                    reachability = "NOT RUN",
                    collision = "NOT RUN"
                };
            }
            catch { Project.UndoContext.CancelUndoStep(CancelUndoStepType.Rollback); throw; }
            finally { Project.UndoContext.EndUndoStep(); }
        }
        static object LocalControllerStatus()
        {
            var s = Own();
            if (s.Irc5Controllers.Count != 1)
                throw new Fault("NO_VALID_VIRTUAL_CONTROLLER", "Exactly one workspace-local virtual controller required.");
            var c = s.Irc5Controllers[0];
            string path = Path.GetFullPath(c.SystemPath);
            if (!path.StartsWith(RuntimeWorkspace.TrimEnd('\\') + "\\", StringComparison.OrdinalIgnoreCase))
                throw new Fault("CONTROLLER_OUTSIDE_WORKSPACE", "Controller system must be inside this isolated runtime workspace.");
            var verified = RequireController();
            return new
            {
                system_id = verified.SystemId.ToString(),
                name = verified.SystemName,
                is_virtual = verified.IsVirtual,
                ip = verified.IPAddress.ToString(),
                version = verified.RobotWareVersion.ToString(),
                state = c.SystemState.ToString(),
                path,
                connected = true,
                network_scan = false
            };
        }
        static async System.Threading.Tasks.Task<object> AttachController(Dictionary<string, object> a)
        {
            var s = Own();
            if (s.Irc5Controllers.Count != 0)
                throw new Fault("CONTROLLER_EXISTS", "Only one dedicated controller is allowed.");
            string path = ControllerPathIn(Text(a, "system_directory"));
            string proof = Path.Combine(path, ".engiaxis-vc.json");
            if (!File.Exists(proof))
                throw new Fault("CONTROLLER_NOT_OWNED", "Missing successful native provisioner receipt.");
            var receipt = new System.Web.Script.Serialization.JavaScriptSerializer().Deserialize<Dictionary<string, object>>(File.ReadAllText(proof));
            Guid systemId = ABB.Robotics.Controllers.VirtualController.GetSystemId(path);
            if (!String.Equals(Convert.ToString(receipt["scope"]), "local_virtual_only", StringComparison.Ordinal))
                throw new Fault("CONTROLLER_TYPE_REJECTED", "Invalid provisioning scope.");
            if (receipt["system_id"] != null && systemId != new Guid((string)receipt["system_id"]))
                throw new Fault("CONTROLLER_ID_MISMATCH", "System identity differs from provisioner receipt.");
            var robot = Find<Mechanism>(Text(a, "robot"));
            var controller = new RsIrc5Controller(path);
            s.Irc5Controllers.Add(controller);
            await controller.StartAsync(VirtualControllerRestartMode.WarmStart, new[] { robot }, false, false);
            if (controller.SystemId != systemId.ToString() && new Guid(controller.SystemId) != systemId)
                throw new Fault("CONTROLLER_ID_MISMATCH", "Station controller identity changed.");
            if (controller.Tasks.Count != 1 || controller.Tasks[0].Mechanism != robot)
                throw new Fault("MAPPING_FAILED", "Controller/task/mechanism association was not verified.");
            s.ActiveTask = controller.Tasks[0];
            return new
            {
                system_id = controller.SystemId,
                path = controller.SystemPath,
                state = controller.SystemState.ToString(),
                mapping = controller.MappingState.ToString(),
                task = s.ActiveTask.Name,
                robot = robot.Name
            };
        }
    }
}
