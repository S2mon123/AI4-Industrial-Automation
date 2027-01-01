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
        static async Task<object> StartSimulation(Dictionary<string, object> a)
        {
            if (StopUnconfirmed)
                throw new Fault("STOP_UNCONFIRMED", "Reconnect and confirm stop before any new run; automatic resume is disabled.");
            var c = RequireController();
            if (c.Rapid.ExecutionStatus.ToString() != "Stopped")
                throw new Fault("CONTROLLER_PROGRAM_ALREADY_RUNNING", "The dedicated controller already has a running program; no automatic takeover or resume.");
            if (IsRunActive())
                throw new Fault("RUN_ALREADY_ACTIVE", "Stop the current owned simulation first.");
            var path = Find<RsPathProcedure>(Text(a, "name"));
            if (syncedSignature == null || syncedSignature != Fingerprint(path))
                throw new Fault("RAPID_SYNC_REQUIRED", "Validate and synchronize the unchanged native path first.");
            renderInk = a.ContainsKey("render_ink") && a["render_ink"] is bool inkRequested && inkRequested;
            inkPlaneZMm = Number(a, "ink_plane_z_mm", 0);
            EnsureView();
            timeoutSeconds = Number(a, "timeout_s", 120);
            if (timeoutSeconds < 1 || timeoutSeconds > 600)
                throw new Fault("INVALID_ARGUMENT", "timeout_s must be in [1,600].");
            runRobot = Find<Mechanism>(Text(a, "robot"));
            if (runRobot.UniqueId != validatedRobotId || TaskOf().Mechanism != runRobot)
                throw new Fault("ROBOT_TASK_MISMATCH", "Validation belongs to a different robot.");
            var first = path.Instructions.Cast<RsMoveInstruction>().First();
            runTool = first.GetToolData();
            runWobj = first.GetWorkObject();
            var referenceTarget = TaskOf().Targets.Cast<RsTarget>().Single(t => t.RobTarget == first.GetToRobTarget() && t.WorkObject == runWobj);
            runWorldFromWobj = referenceTarget.Transform.GlobalMatrix.Multiply(first.GetToRobTarget().Frame.Matrix.InverseRigid());
            TaskOf().ActiveTool = runTool;
            TaskOf().ActiveWorkObject = runWobj;
            TaskOf().EntryPoint = path.Name;
            TaskOf().Simulate = true;
            var s = Own();
            var config = s.SimulationConfigurations[0];
            foreach (var obj in config.SimulatedObjects.Cast<ProjectObject>().ToArray())
                config.SimulatedObjects.Remove(obj);
            config.SimulatedObjects.Add(s.Irc5Controllers[0]);
            var cc = config.ControllerConfigurations[s.Irc5Controllers[0]];
            cc.RunMode = 1;
            cc.AutoStartProgram = true;
            cc.AutoStopSimulation = true;
            cc.TaskConfigurations[TaskOf()].EntryPoint = path.Name;
            cc.TaskConfigurations[TaskOf()].Active = true;
            Simulator.ActiveConfiguration = config;
            Simulator.FullSpeed = false;
            Simulator.SimulationSpeed = 1;
            runStartSequence = c.EventLog.GetAllMessages(0, 500).Select(m => m.SequenceNumber).DefaultIfEmpty(0).Max();
            runEvents = new object[0];
            runId = DateTime.UtcNow.ToString("yyyyMMddHHmmssfff");
            runPath = path.Name;
            ink = new Part { Name = "EAInk_" + runId, Color = Color.Black };
            s.GraphicComponents.Add(ink);
            samples = new List<object>();
            previousInk = null;
            lastTcp = null;
            runReason = "";
            runRobot.TraceTCP = true;
            runRobot.TraceColor = Color.Blue;
            path.Visible = false;
            foreach (var target in TaskOf().Targets.Cast<RsTarget>())
                target.Visible = false;
            runState = "starting";
            cancelRequested = false;
            endingTask = null;
            try
            {
                await Simulator.StartAsync();
                if (cancelRequested)
                    return await EndRun("cancelled");
            }
            catch { await EndRun("start_failed"); throw; }
            runState = "running";
            runWatch = Stopwatch.StartNew();
            if (sampleTimer == null)
            {
                sampleTimer = new System.Windows.Forms.Timer { Interval = 25 };
                sampleTimer.Tick += async (o, e) => { try { await Sample(); } catch (Exception error) { runState = "failed"; StopUnconfirmed = true; runReason = "sample_handler_failed: " + error.Message; sampleTimer.Stop(); Entry.Log("sample_failure", new { message = error.Message }); } };
            }
            sampleTimer.Start();
            return new
            {
                run_id = runId,
                state = runState,
                native_state = Simulator.State.ToString(),
                system_id = c.SystemId.ToString()
            };
        }
        static async Task Sample()
        {
            if (sampling || runState != "running")
                return;
            sampling = true;
            try
            {
                var c = RequireController();
                var task = c.Rapid.GetTask(TaskOf().Name);
                lastRapidState = c.Rapid.ExecutionStatus.ToString();
                var rt = task.GetRobTarget(runTool.Name, runWobj.Name);
                var pos = rt.Trans;
                double[] xyz = { pos.X, pos.Y, pos.Z };
                lastTcp = xyz;
                bool down = renderInk && System.Math.Abs(pos.Z - inkPlaneZMm) < 0.25;
                var world = runWorldFromWobj.MultiplyPoint(new Vector3(pos.X / 1000.0, pos.Y / 1000.0, pos.Z / 1000.0));
                if (down && previousInk.HasValue && (world - previousInk.Value).Length() > 0.00005)
                {
                    var z = (world - previousInk.Value).Normalized();
                    var x = System.Math.Abs(z.Dot(new Vector3(0, 0, 1))) < 0.99 ? new Vector3(0, 0, 1).Cross(z).Normalized() : new Vector3(1, 0, 0).Cross(z).Normalized();
                    var y = z.Cross(x);
                    var origin = previousInk.Value + runWorldFromWobj.MultiplyVector(new Vector3(0, 0, 0.0002));
                    var frame = new Matrix4(x, y, z, origin);
                    var line = Body.CreateSolidCylinder(frame, 0.00035, (world - previousInk.Value).Length());
                    line.Color = Color.Black;
                    ink.Bodies.Add(line);
                }
                previousInk = down ? (Vector3?)world : null;
                samples.Add(new
                {
                    sim_time_s = Simulator.CurrentTime / 1000.0,
                    wall_s = runWatch.Elapsed.TotalSeconds,
                    tcp_workobject_mm = xyz,
                    tcp_world_mm = world.Multiply(1000).ToArray(),
                    pen_down = down,
                    rapid_state = c.Rapid.ExecutionStatus.ToString(),
                    native_joints_rad = runRobot.GetJointValues(),
                    program_pointer = new
                    {
                        module = task.ProgramPointer.Module,
                        routine = task.ProgramPointer.Routine,
                        line = task.ProgramPointer.Range.ToString()
                    }
                });
                if (runWatch.Elapsed.TotalSeconds > timeoutSeconds)
                {
                    await EndRun("timeout");
                    return;
                }
                if (c.Rapid.ExecutionStatus.ToString() == "Stopped" && runWatch.Elapsed.TotalSeconds > 1)
                {
                    var last = Find<RsPathProcedure>(runPath).Instructions.Cast<RsMoveInstruction>().Last().GetToRobTarget().Frame.Translation;
                    double error = (new Vector3(pos.X / 1000.0, pos.Y / 1000.0, pos.Z / 1000.0) - last).Length() * 1000;
                    await EndRun(samples.Count > 10 && error < 1 ? "completed" : "stopped_before_final_target");
                }
            }
            catch (Exception e) { runReason = e.Message; await EndRun("fault"); }
            finally { sampling = false; }
        }
        static Task<object> EndRun(string reason)
        {
            cancelRequested = true;
            if (endingTask != null && !endingTask.IsCompleted)
                return endingTask;
            endingTask = EndRunCore(reason);
            return endingTask;
        }
        static async Task<object> EndRunCore(string reason)
        {
            ending = true;
            sampleTimer?.Stop();
            var faults = new List<string>();
            bool stopped = false;
            try
            {
                try
                {
                    await Simulator.StopAsync();
                }
                catch (Exception error) { faults.Add("native_stop: " + error.Message); }
                try
                {
                    lastRapidState = pc == null ? "unknown" : pc.Rapid.ExecutionStatus.ToString();
                    stopped = lastRapidState == "Stopped";
                }
                catch (Exception error) { lastRapidState = "unknown"; faults.Add("rapid_state: " + error.Message); }
                try
                {
                    var events = pc.EventLog.GetAllMessages(runStartSequence + 1, 500);
                    runEvents = events.Select(m => (object)new { sequence = m.SequenceNumber, number = m.Number, title = m.Title, body = m.Body, type = m.Type.ToString(), timestamp_vendor = m.Timestamp.ToString("O") }).ToArray();
                    if (events.Any(e => e.Type.ToString() == "Error") && reason == "completed")
                        reason = "controller_error";
                }
                catch (Exception error) { faults.Add("event_read: " + error.Message); }
                StopUnconfirmed = !stopped;
                if (!stopped)
                    reason = "stop_unconfirmed";
                if (faults.Count > 0 && reason == "completed")
                    reason = "evidence_incomplete";
                runState = reason == "completed" ? "completed" : reason == "cancelled" ? "cancelled" : "failed";
                runReason = reason + (faults.Count > 0 ? "; " + String.Join("; ", faults) : "");
                runWatch?.Stop();
                try
                {
                    string directory = PathIn(Path.Combine("runs", runId));
                    Directory.CreateDirectory(directory);
                    File.WriteAllText(Path.Combine(directory, "samples.json"), new JavaScriptSerializer { MaxJsonLength = 64 * 1024 * 1024 }.Serialize(samples));
                    File.WriteAllText(Path.Combine(directory, "result.json"), new JavaScriptSerializer().Serialize(RunStatus()));
                }
                catch (Exception error) { runState = "failed"; runReason += "; persistence_failed: " + error.Message; Entry.Log("persistence_failed", new { run_id = runId, message = error.Message }); }
                return RunStatus();
            }
            finally { ending = false; sampleTimer?.Stop(); }
        }
        static object RunStatus()
        {
            return new
            {
                run_id = runId,
                state = runState,
                reason = runReason,
                stop_confirmed = runId != null && !StopUnconfirmed && lastRapidState == "Stopped",
                render_ink = renderInk,
                ink_plane_z_mm = inkPlaneZMm,
                native_state = Simulator.State.ToString(),
                sim_time_s = Simulator.CurrentTime / 1000.0,
                wall_s = runWatch?.Elapsed.TotalSeconds,
                sample_count = samples.Count,
                ink_segments = ink?.Bodies.Count,
                tcp_workobject_mm = lastTcp,
                world_from_workobject_matrix_m = runWorldFromWobj.Elements,
                rapid_state = lastRapidState,
                source = "ABB virtual controller GetRobTarget; native joint readback",
                ink_render_radius_mm = 0.35,
                ink_render_offset_mm = 0.2,
                path = runPath,
                events = runEvents
            };
        }
        static async Task<object> PauseRun()
        {
            if (runState != "running")
                throw new Fault("NO_OWNED_RUN", "No running simulation.");
            await Simulator.PauseAsync();
            runState = "paused";
            return RunStatus();
        }
        static async Task<object> ResumeRun()
        {
            if (runState != "paused")
                throw new Fault("NO_PAUSED_RUN", "No paused simulation.");
            await Simulator.ResumeAsync();
            runState = "running";
            return RunStatus();
        }
    }
}
