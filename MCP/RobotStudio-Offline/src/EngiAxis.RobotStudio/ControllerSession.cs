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
        static PC.Controller RequireController()
        {
            var s = Own();
            if (s.Irc5Controllers.Count != 1)
                throw new Fault("NO_VALID_VIRTUAL_CONTROLLER", "Exactly one dedicated virtual controller required.");
            var c = s.Irc5Controllers[0];
            string p = Path.GetFullPath(c.SystemPath);
            if (!p.StartsWith(RuntimeWorkspace.TrimEnd('\\') + "\\", StringComparison.OrdinalIgnoreCase) || !File.Exists(Path.Combine(p, ".engiaxis-vc.json")))
                throw new Fault("CONTROLLER_NOT_OWNED", "Controller is outside the pinned runtime or has no provisioning receipt.");
            if (c.SystemState.ToString() != "Started")
                throw new Fault("CONTROLLER_NOT_READY", c.SystemState.ToString());
            VerifyControllerReceipt(p);
            Guid id = PC.VirtualController.GetSystemId(p);
            if (pc != null && (!pc.Connected || pc.SystemId != id))
            {
                try
                {
                    pc.Logoff();
                }
                catch { }
                pc.Dispose();
                pc = null;
                localVc?.Detach();
                localVc = null;
            }
            if (pc == null)
            {
                localVc = PC.VirtualController.Attach(id);
                var info = localVc.Info;
                if (!info.IsVirtual || !System.Net.IPAddress.IsLoopback(info.IPAddress))
                    throw new Fault("CONTROLLER_TYPE_REJECTED", "Only a positively identified loopback VC can connect.");
                pc = PC.Controller.Connect(info, PC.ConnectionType.RobotStudio, false);
                pc.Logon(PC.UserInfo.DefaultLocalUser);
            }
            if (!pc.IsVirtual || pc.SystemId != id || !System.Net.IPAddress.IsLoopback(pc.IPAddress))
                throw new Fault("CONTROLLER_TYPE_REJECTED", "Controller identity/type changed.");
            return pc;
        }
        static string Fingerprint(RsPathProcedure path)
        {
            var s = Own();
            var robot = s.GetAllObjects().OfType<Mechanism>().Single(r => r.UniqueId == validatedRobotId);
            var data = new
            {
                path = path.UniqueId,
                task = TaskOf().UniqueId,
                task_frame = TaskOf().Frame.Elements,
                robot = robot.UniqueId,
                model = robot.ModelName,
                joints = robot.GetJointValues(),
                system = s.Irc5Controllers[0].SystemId,
                components = s.GraphicComponents.Cast<GraphicComponent>().OrderBy(c => c.UniqueId).Select(c => new { id = c.UniqueId, parent = c.Parent?.UniqueId, matrix = c.Transform.Matrix.Elements }),
                attachments = s.Attachments.Cast<Attachment>().OrderBy(a => a.UniqueId).Select(a => new { parent = a.AttachmentParent.UniqueId, child = a.AttachmentChild.UniqueId, offset = a.Offset.Elements }),
                geometry = s.GetAllObjects().OfType<Body>().OrderBy(b => b.UniqueId).Select(b => new { id = b.UniqueId, volume = b.Volume, size = b.PrimitiveSize.ToArray(), matrix = b.Transform.Matrix.Elements }),
                instructions = path.Instructions.Cast<RsMoveInstruction>().Select(m => new { instruction = m.GetInstructionDescription().Name, process = m.ProcessDefinitionName, template = m.ProcessTemplateName, pose = m.GetToRobTarget().Frame.Matrix.Elements, cfg = m.GetToRobTarget().ConfigurationData.ToString(), tool = m.GetToolData().UniqueId, robot_hold = m.GetToolData().RobotHold, tcp = m.GetToolData().Frame.Matrix.Elements, mass = m.GetToolData().LoadData.Mass, cog = m.GetToolData().LoadData.Cog.ToArray(), inertia = m.GetToolData().LoadData.Inertia.ToArray(), aom = m.GetToolData().LoadData.Aom.ToString(), wobj = m.GetWorkObject().UniqueId, wobj_robot_hold = m.GetWorkObject().RobotHold, user_programmed = m.GetWorkObject().UserFrameProgrammed, user_mechanism = m.GetWorkObject().UserFrameMechanicalUnit, user = m.GetWorkObject().UserFrame.Matrix.Elements, obj = m.GetWorkObject().ObjectFrame.Matrix.Elements, args = m.InstructionArguments.Cast<RsInstructionArgument>().Select(v => new { value = v.Value, enabled = v.Enabled }) })
            };
            using (var sha = SHA256.Create())
                return BitConverter.ToString(sha.ComputeHash(Encoding.UTF8.GetBytes(new JavaScriptSerializer().Serialize(data))));
        }
        static async Task<object> SyncRapid(Dictionary<string, object> a)
        {
            var c = RequireController();
            var path = Find<RsPathProcedure>(Text(a, "name"));
            if (path.Name != validatedName || validatedSignature != Fingerprint(path))
                throw new Fault("VALIDATION_REQUIRED", "Validate unchanged native targets/geometry first.");
            var messages = new List<SyncLogMessage>();
            bool ok = await TaskOf().SyncToControllerAsync(messages, null);
            var logs = messages.Select(m => new { id = m.Id.ToString(), severity = m.Severity.ToString(), arguments = m.StringArguments.Cast<string>().ToArray() }).ToArray();
            if (!ok)
                throw new Fault("RAPID_SYNC_FAILED", new JavaScriptSerializer().Serialize(logs));
            var task = c.Rapid.GetTask(TaskOf().Name);
            var module = task.GetModule(Module);
            if (module == null)
                throw new Fault("RAPID_READBACK_FAILED", "Native module not found after sync.");
            PC.RapidDomain.CheckProgramResult check;
            using (var mastership = PC.Mastership.Request(c.Rapid))
            {
                check = task.CheckProgram();
            }
            if (check.Errors.Count != 0)
                throw new Fault("RAPID_PROGRAM_CHECK_FAILED", new JavaScriptSerializer().Serialize(check.Errors.Select(e => new { task = e.TaskName, module = e.ModuleName, line = e.Line, column = e.Column })));
            syncedSignature = validatedSignature;
            return new
            {
                synchronized = true,
                module = module.Name,
                compile_errors = check.Errors.Count,
                routines = module.GetRoutines().Select(r => r.Name).ToArray(),
                logs
            };
        }
    }
}
