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
        static async Task<object> ValidatePath(Dictionary<string, object> a)
        {
            var controller = RequireController();
            if (controller.Rapid.ExecutionStatus.ToString() != "Stopped")
                throw new Fault("CONTROLLER_PROGRAM_ALREADY_RUNNING", "Stop the existing virtual program before offline configuration checks.");
            var path = Find<RsPathProcedure>(Text(a, "name"));
            var robot = Find<Mechanism>(Text(a, "robot"));
            if (TaskOf().Mechanism != robot)
                throw new Fault("ROBOT_TASK_MISMATCH", "Robot does not own this active task.");
            validatedRobotId = robot.UniqueId;
            var obstacles = a.ContainsKey("obstacles") ? ((IEnumerable)a["obstacles"]).Cast<object>().Select(Convert.ToString).ToArray() : new string[0];
            if (obstacles.Length == 0)
                throw new Fault("COLLISION_SET_REQUIRED", "Explicit environment obstacles are required.");
            var bodies = obstacles.Select(Find<GraphicComponent>).ToArray();
            double step = Number(a, "step_mm", 10);
            if (step < 1 || step > 20)
                throw new Fault("INVALID_ARGUMENT", "step_mm must be in [1,20].");
            var moves = path.Instructions.Cast<RsMoveInstruction>().ToArray();
            if (moves.Length < 2)
                throw new Fault("INVALID_PATH", "At least two native motion instructions are required.");
            var firstTool = moves[0].GetToolData();
            var firstWobj = moves[0].GetWorkObject();
            if (moves.Any(move => move.GetToolData() != firstTool || move.GetWorkObject() != firstWobj))
                throw new Fault("MIXED_FRAME_PATH_UNSUPPORTED", "Use a single tool/workobject pair per sampled run.");
            if (robot.NumActiveJoints != 6 || TaskOf().MechanismMovingTaskFrame != null || Own().Irc5Controllers[0].MechanicalUnits.Count > 1)
                throw new Fault("UNSUPPORTED_TOPOLOGY", "This validated candidate supports six-axis fixed-base robots without external axes.");
            if (!firstTool.RobotHold || firstWobj.RobotHold || !firstWobj.UserFrameProgrammed || !String.IsNullOrEmpty(firstWobj.UserFrameMechanicalUnit))
                throw new Fault("UNSUPPORTED_FRAME_MODE", "Only robot-held tools and stationary programmed workobjects are supported.");
            var original = robot.GetJointValues();
            var seed = original;
            int checks = 0;
            var rows = new List<object>();
            validatedSignature = null;
            syncedSignature = null;
            try
            {
                foreach (var move in path.Instructions.Cast<RsMoveInstruction>())
                {
                    var rt = move.GetToRobTarget();
                    var target = TaskOf().Targets.Cast<RsTarget>().Single(t => t.RobTarget == rt && t.WorkObject == move.GetWorkObject());
                    var configurations = await robot.GetAllConfigurationsAsync(target, move.GetToolData(), false);
                    if (configurations.Length == 0)
                        throw new Fault("UNREACHABLE_TARGET", rt.Name);
                    var valid = configurations.Where(cfg => robot.InsideLimits(cfg.GetJointValues())).OrderBy(cfg => cfg.GetJointValues().Zip(seed, (x, y) => (x - y) * (x - y)).Sum()).ToArray();
                    if (valid.Length == 0)
                        throw new Fault("JOINT_LIMIT", rt.Name);
                    var chosen = valid[0];
                    var endpoint = chosen.GetJointValues();
                    if (endpoint == null || endpoint.Length != original.Length)
                        throw new Fault("JOINT_LIMIT", rt.Name);
                    var startPose = robot.CalculateForwardKinematics(seed, out var fk).Multiply(move.GetToolData().Frame.Matrix);
                    var endPose = robot.CalculateForwardKinematics(endpoint, out fk).Multiply(move.GetToolData().Frame.Matrix);
                    int count = System.Math.Max(1, (int)System.Math.Ceiling((endPose.Translation - startPose.Translation).Length() * 1000 / step));
                    bool joint = move.GetInstructionDescription().Name == "MoveJ";
                    if (joint)
                        count = System.Math.Max(count, (int)System.Math.Ceiling(endpoint.Zip(seed, (x, y) => System.Math.Abs(x - y)).Max() / 0.04));
                    var before = seed;
                    for (int k = 1; k <= count; k++)
                    {
                        double f = (double)k / count;
                        double[] q;
                        if (joint)
                            q = endpoint.Zip(before, (x, y) => y + (x - y) * f).ToArray();
                        else
                        {
                            var pose = new Matrix4(startPose.Translation + (endPose.Translation - startPose.Translation) * f, startPose.Quaternion.Interpolate(endPose.Quaternion, f));
                            if (!robot.CalculateInverseKinematics(pose, seed, new double[0], move.GetToolData().Frame.Matrix, false, out q))
                                throw new Fault("UNREACHABLE_SEGMENT", rt.Name + " substep " + k);
                        }
                        if (!robot.InsideLimits(q))
                            throw new Fault("JOINT_LIMIT", rt.Name);
                        if (!robot.SetJointValues(q, false))
                            throw new Fault("KINEMATICS_UPDATE_FAILED", rt.Name);
                        foreach (var obstacle in bodies)
                        {
                            var collision = CollisionDetector.CheckCollision(robot, obstacle, 0);
                            if (collision.ToString() != "None" && collision.ToString() != "NoCollision")
                                throw new Fault("COLLISION", rt.Name + " / " + obstacle.Name + " / " + collision);
                        }
                        foreach (var attachment in Own().Attachments.Cast<Attachment>())
                        {
                            if (attachment.AttachmentChild is GraphicComponent child)
                            {
                                foreach (var obstacle in bodies)
                                {
                                    var state = CollisionDetector.CheckCollision(child, obstacle, 0);
                                    if (state.ToString() != "None" && state.ToString() != "NoCollision")
                                        throw new Fault("COLLISION", child.Name + " / " + obstacle.Name);
                                }
                            }
                        }
                        checks++;
                        seed = q;
                    }
                    rt.ConfigurationData = chosen;
                    rows.Add(new
                    {
                        target = rt.Name,
                        configuration = chosen.ToString(),
                        joints_rad = endpoint
                    });
                }
                robot.SetJointValues(original, false);
                validatedName = path.Name;
                validatedObstacles = obstacles;
                validatedSignature = Fingerprint(path);
                return new
                {
                    status = "PASS",
                    targets = rows,
                    sampled_configurations = checks,
                    step_mm = step,
                    joint_limits_checked = true,
                    environment_collision_checked = true,
                    continuous_collision_proof = false,
                    self_collision_certification = false,
                    signature = validatedSignature
                };
            }
            finally { if (!robot.SetJointValues(original, false)) { validatedSignature = null; syncedSignature = null; throw new Fault("RESTORE_FAILED", "Native robot pose could not be restored after validation."); } }
        }
    }
}
