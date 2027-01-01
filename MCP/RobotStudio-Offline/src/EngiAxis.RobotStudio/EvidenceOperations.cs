using System;
using System.Collections;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.Linq;
using System.Security.Cryptography;
using System.Text;
using System.Threading.Tasks;
using System.Web.Script.Serialization;
using ABB.Robotics.Math;
using ABB.Robotics.RobotStudio;
using ABB.Robotics.RobotStudio.Stations;
using PC = ABB.Robotics.Controllers;

namespace EngiAxis.RobotStudio
{
    internal static partial class Native
    {
        static void EnsureView()
        {
            var s = Own();
            if (nativeView != null && nativeView.RootObject == s)
                return;
            nativeWindow?.Close();
            nativeView = new ABB.Robotics.RobotStudio.Stations.Forms.GraphicControl { RootObject = s };
            nativeView.Camera = new Camera { LookFrom = new Vector3(4, -6, 4), LookAt = new Vector3(1.1, 0, 0.8) };
            nativeWindow = new ABB.Robotics.RobotStudio.Environment.DocumentWindow("EngiAxis.NativeView." + s.UniqueId, nativeView, "EngiAxis — RobotStudio native simulation");
            ABB.Robotics.RobotStudio.Environment.UIEnvironment.Windows.Add(nativeWindow);
            nativeWindow.Visible = true;
            nativeWindow.ActiveTab = true;
            ABB.Robotics.RobotStudio.Environment.UIEnvironment.BackstageVisible = false;
        }
        static object ResetResults()
        {
            if (IsRunActive())
                throw new Fault("RUN_ACTIVE", "Stop the current owned simulation before clearing its ink.");
            var s = Own();
            var parts = s.GraphicComponents.Cast<GraphicComponent>().Where(c => System.Text.RegularExpressions.Regex.IsMatch(c.Name ?? "", @"^EAInk_[0-9]{17}$")).ToArray();
            foreach (var p in parts)
                s.GraphicComponents.Remove(p);
            foreach (var robot in s.GraphicComponents.OfType<Mechanism>())
                robot.ClearTrace();
            runState = "idle";
            ink = null;
            return new
            {
                cleared_ink_parts = parts.Length,
                trace_cleared = true,
                previous_evidence_preserved = true
            };
        }
        static object FrameDiagnostics()
        {
            var path = TaskOf().PathProcedures.Cast<RsPathProcedure>().Single();
            var first = path.Instructions.Cast<RsMoveInstruction>().First();
            var t = TaskOf().Targets.Cast<RsTarget>().Single(v => v.RobTarget == first.GetToRobTarget() && v.WorkObject == first.GetWorkObject());
            return new
            {
                user = first.GetWorkObject().UserFrame.GlobalMatrix.Elements,
                obj = first.GetWorkObject().ObjectFrame.GlobalMatrix.Elements,
                target = t.Transform.GlobalMatrix.Elements,
                derived = t.Transform.GlobalMatrix.Multiply(first.GetToRobTarget().Frame.Matrix.InverseRigid()).Elements,
                ink = Own().GraphicComponents.OfType<Part>().Where(p => p.Name.StartsWith("EAInk_")).Select(p => new { name = p.Name, segments = p.Bodies.Count, bounds_mm = p.GetBoundingBox(true).Corners().Select(v => v.Multiply(1000).ToArray()) })
            };
        }
        static object RapidReadback(Dictionary<string, object> a)
        {
            var c = RequireController();
            string path = PathIn(Text(a, "path"));
            if (File.Exists(path))
                throw new Fault("OUTPUT_EXISTS", path);
            Directory.CreateDirectory(Path.GetDirectoryName(path));
            string remote = Path.Combine(Own().Irc5Controllers[0].SystemPath, "HOME", "EAExport_" + DateTime.UtcNow.ToString("yyyyMMddHHmmssfff"));
            Directory.CreateDirectory(remote);
            c.Rapid.GetTask(TaskOf().Name).GetModule(Module).SaveToFile(remote);
            File.Copy(Path.Combine(remote, "EAOffline.mod"), path, false);
            return new
            {
                path,
                bytes = new FileInfo(path).Length,
                source = "ABB virtual controller module export",
                sha256 = BitConverter.ToString(SHA256.Create().ComputeHash(File.ReadAllBytes(path)))
            };
        }
        static object RuntimeDiagnostics()
        {
            var c = RequireController();
            var task = c.Rapid.GetTask(TaskOf().Name);
            var cc = Own().SimulationConfigurations[0].ControllerConfigurations[Own().Irc5Controllers[0]];
            return new
            {
                controller_state = c.State.ToString(),
                mode = c.OperatingMode.ToString(),
                rapid = c.Rapid.ExecutionStatus.ToString(),
                enabled = task.Enabled,
                cc_runmode = cc.RunMode,
                cc_auto = cc.AutoStartProgram,
                entry = cc.TaskConfigurations[TaskOf()].EntryPoint,
                pointer = new
                {
                    module = task.ProgramPointer.Module,
                    routine = task.ProgramPointer.Routine
                },
                events = c.EventLog.GetAllMessages(0, 100).Select(m => new { sequence = m.SequenceNumber, number = m.Number, title = m.Title, body = m.Body, type = m.Type.ToString(), timestamp_vendor = m.Timestamp.ToString("O") }).ToArray()
            };
        }
        static object Screenshot(Dictionary<string, object> a)
        {
            Own();
            EnsureView();
            string path = PathIn(Text(a, "path"));
            if (File.Exists(path))
                throw new Fault("OUTPUT_EXISTS", path);
            Directory.CreateDirectory(Path.GetDirectoryName(path));
            var graphic = nativeView;
            string view = a.ContainsKey("view") ? Text(a, "view") : "overview";
            graphic.LookAt = new Vector3(1.45, -0.05, view == "board" ? 0.9 : 1);
            graphic.LookFrom = view == "board" ? new Vector3(1.45, -1.5, 3) : new Vector3(4, -6, 4);
            using (var bitmap = graphic.ScreenShot(1600, 1000, default(ScreenshotOptions)))
                bitmap.Save(path, System.Drawing.Imaging.ImageFormat.Png);
            return new
            {
                path,
                source = "ABB native GraphicControl.ScreenShot"
            };
        }
    }
}
