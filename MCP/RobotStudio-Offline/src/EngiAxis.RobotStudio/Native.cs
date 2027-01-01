using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Diagnostics;
using ABB.Robotics.Math;
using ABB.Robotics.RobotStudio;
using ABB.Robotics.RobotStudio.Stations;
namespace EngiAxis.RobotStudio
{
    internal static partial class Native
    {
        internal static string Workspace;
        internal static string RuntimeWorkspace;
        static string ControllerPathIn(string relative) => PathPolicy.Under(RuntimeWorkspace, relative);
        static Station owned;
        static bool stationInitialized;
        internal static string Text(Dictionary<string, object> a, string k)
        {
            if (!a.ContainsKey(k) || !(a[k] is string) || String.IsNullOrWhiteSpace((string)a[k]))
                throw new Fault("INVALID_ARGUMENT", k + " is required.");
            return (string)a[k];
        }
        static Station Own()
        {
            if (owned == null || Station.ActiveStation != owned)
                throw new Fault("SESSION_REQUIRED", "Create or open an isolated plugin station first.");
            return owned;
        }
        internal static string PathIn(string relative) => PathPolicy.Under(Workspace, relative);
        internal static double Number(Dictionary<string, object> a, string k, double fallback = 0)
        {
            double n = a.ContainsKey(k) ? Convert.ToDouble(a[k]) : fallback;
            if (Double.IsNaN(n) || Double.IsInfinity(n))
                throw new Fault("INVALID_ARGUMENT", k + " must be finite.");
            return n;
        }
        internal static object Invoke(string op, Dictionary<string, object> a)
        {
            GuardOperation(op);
            switch (op)
            {
                case "rs_diagnostics":
                    return ABB.Robotics.RobotStudio.Environment.UIEnvironment.CommandBarControls.Cast<ABB.Robotics.RobotStudio.Environment.CommandBarControl>().Where(x => x.Id.IndexOf("Station", StringComparison.OrdinalIgnoreCase) >= 0 || x.Id.IndexOf("Addin", StringComparison.OrdinalIgnoreCase) >= 0).Select(x => new { id = x.Id, type = x.GetType().Name }).ToArray();
                case "rs_health":
                    return new
                    {
                        pid = Process.GetCurrentProcess().Id,
                        plugin_version = typeof(Entry).Assembly.GetName().Version.ToString(),
                        offline_writes_enabled = AllowOfflineWrites,
                        mutation_budget_remaining = Entry.MutationBudgetRemaining,
                        build = typeof(Station).Assembly.GetName().Version.ToString(),
                        framework = System.Runtime.InteropServices.RuntimeEnvironment.GetSystemVersion(),
                        x64 = System.Environment.Is64BitProcess,
                        workspace = Workspace,
                        runtime_workspace = RuntimeWorkspace,
                        license_initialized = LicenseValidator.Initialized,
                        licenses = LicenseValidator.GetInstalledLicenses().Select(x => new { valid = x.IsValid }).ToArray()
                    };
                case "rs_station_create":
                    return CreateStation();
                case "rs_station_summary":
                    return Summary(Own());
                case "rs_station_save":
                    return SaveStation(a);
                case "rs_station_open":
                    return OpenStation(a);
                case "rs_station_close":
                    return CloseStation(a);
                case "rs_geometry_create":
                    return Geometry(a);
                default:
                    return Extended(op, a);
            }
        }
        static async System.Threading.Tasks.Task InitializeStation()
        {
            if (stationInitialized)
                return;
            LicenseValidator.AcquireLicense("Premium");
            var command = ABB.Robotics.RobotStudio.Environment.CommandBarButton.FromID("FileNewStation");
            if (command == null)
                throw new Fault("STATION_COMMAND_MISSING", "Native empty-station entry is not registered.");
            await command.ExecuteAsync(default(ABB.Robotics.RobotStudio.Environment.ExecuteCommandReason));
            for (int i = 0; Station.ActiveStation == null && i < 200; i++)
                await System.Threading.Tasks.Task.Delay(50);
            var bootstrap = Station.ActiveStation;
            if (bootstrap == null)
                throw new Fault("STATION_CREATE_FAILED", "Station subsystem did not initialize.");
            bootstrap.Close();
            if (bootstrap.ClosingTask != null)
                await bootstrap.ClosingTask;
            stationInitialized = true;
        }
        static async System.Threading.Tasks.Task<object> CreateStation()
        {
            if (owned != null)
                throw new Fault("SESSION_EXISTS", "Close the owned station first.");
            if (Project.ActiveProject != null)
                throw new Fault("ACTIVE_PROJECT_EXISTS", "Existing active project is preserved.");
            await InitializeStation();
            owned = new Station(true);
            Project.ActiveProject = owned;
            return Summary(owned);
        }
        static async System.Threading.Tasks.Task<object> OpenStation(Dictionary<string, object> a)
        {
            if (owned != null || Project.ActiveProject != null)
                throw new Fault("ACTIVE_PROJECT_EXISTS", "Close the owned station first.");
            string path = PathIn(Text(a, "path"));
            if (!File.Exists(path))
                throw new Fault("NOT_FOUND", path);
            VerifyStationBeforeLoad(path);
            await InitializeStation();
            owned = Station.Load(path, true);
            Project.ActiveProject = owned;
            for (int i = 0; owned.Irc5Controllers.Cast<RsIrc5Controller>().Any(c => c.SystemState.ToString() != "Started") && i < 500; i++)
                await System.Threading.Tasks.Task.Delay(50);
            return Summary(owned);
        }
        static async System.Threading.Tasks.Task<object> CloseStation(Dictionary<string, object> a)
        {
            var s = Own();
            if (IsRunActive())
                throw new Fault("RUN_ACTIVE", "Stop the owned simulation first.");
            bool saved = a.ContainsKey("save_path");
            if (saved)
                Invoke("rs_station_save", new Dictionary<string, object> { { "path", Text(a, "save_path") } });
            if (s.IsDirty && !saved)
                throw new Fault("UNSAVED_CHANGES", "Provide a new save_path for atomic snapshot-and-close.");
            nativeWindow?.Close();
            nativeWindow = null;
            nativeView = null;
            if (pc != null)
            {
                try
                {
                    pc.Logoff();
                }
                catch { }
                pc.Dispose();
                pc = null;
            }
            localVc?.Detach();
            localVc = null;
            s.Close();
            if (s.ClosingTask != null)
                await s.ClosingTask;
            owned = null;
            validatedSignature = null;
            syncedSignature = null;
            runState = "idle";
            ink = null;
            return new
            {
                closed = true,
                snapshot_saved = saved
            };
        }
        static object Summary(Station s)
        {
            return new
            {
                id = s.UniqueId,
                name = s.Name,
                path = s.FileInfo?.FullName,
                dirty = s.IsDirty,
                components = s.GraphicComponents.Cast<GraphicComponent>().Select(x => new { id = x.UniqueId, name = x.Name, type = x.GetType().Name }).ToArray(),
                controllers = s.Irc5Controllers.Cast<RsIrc5Controller>().Select(x => new { id = x.SystemId, path = x.SystemPath, state = x.SystemState.ToString() }).ToArray(),
                object_count = s.GetAllObjects().Length,
                objects = s.GetAllObjects().Where(x => x is Part || x is Mechanism || x is RsToolData || x is RsWorkObject || x is RsPathProcedure || x is RsTarget || x is RsTask).Select(x => new { id = x.UniqueId, name = x.Name, type = x.GetType().Name }).ToArray()
            };
        }
        static object Geometry(Dictionary<string, object> a)
        {
            var s = Own();
            string name = Text(a, "name"), kind = Text(a, "kind");
            if (s.GetAllObjects().Any(item => item.Name == name))
                throw new Fault("NAME_EXISTS", name);
            double x = Number(a, "x_mm"), y = Number(a, "y_mm"), z = Number(a, "z_mm"), sx = Number(a, "size_x_mm", 100), sy = Number(a, "size_y_mm", 100), sz = Number(a, "size_z_mm", 100);
            if (sx <= 0 || sy <= 0 || sz <= 0 || new[] { sx, sy, sz }.Max() > 10000)
                throw new Fault("INVALID_ARGUMENT", "Dimensions must be in (0,10000] mm.");
            var m = new Matrix4(new Vector3(x / 1000, y / 1000, z / 1000));
            Body b;
            switch (kind)
            {
                case "box":
                    b = Body.CreateSolidBox(m, new Vector3(sx / 1000, sy / 1000, sz / 1000));
                    break;
                case "cylinder":
                    b = Body.CreateSolidCylinder(m, sx / 2000, sz / 1000);
                    break;
                default:
                    throw new Fault("INVALID_ARGUMENT", "kind must be box or cylinder.");
            }
            var part = new Part { Name = name };
            b.Name = name + "_body";
            if (a.ContainsKey("color"))
            {
                var color = System.Drawing.ColorTranslator.FromHtml(Text(a, "color"));
                part.Color = color;
                b.Color = color;
            }
            part.Bodies.Add(b);
            s.GraphicComponents.Add(part);
            return new
            {
                id = part.UniqueId,
                name = part.Name,
                body = b.UniqueId,
                volume_m3 = b.Volume
            };
        }
    }
}
