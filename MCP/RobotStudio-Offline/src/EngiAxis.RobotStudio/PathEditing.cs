using System;
using System.Collections;
using System.Collections.Generic;
using System.Linq;
using ABB.Robotics.Math;
using ABB.Robotics.RobotStudio;
using ABB.Robotics.RobotStudio.Stations;

namespace EngiAxis.RobotStudio
{
    internal static partial class Native
    {
        private static object UpdatePathPoints(Dictionary<string, object> arguments)
        {
            var path = Find<RsPathProcedure>(Text(arguments, "name"));
            var previous = path.Instructions.Cast<RsMoveInstruction>().ToArray();
            if (previous.Any(move => move.ProcessDefinitionName != "Move" || move.ProcessTemplateName != "Default" ||
                (move.GetInstructionDescription().Name != "MoveJ" && move.GetInstructionDescription().Name != "MoveL")))
                throw new Fault("UNSUPPORTED_PATH_PROFILE", "Point updates support only default MoveJ/MoveL instructions.");
            if (previous.Select(move => move.GetToRobTarget().UniqueId).Distinct().Count() != previous.Length)
                throw new Fault("ALIASED_TARGETS_UNSUPPORTED", "Each edited point must have its own native target.");
            var points = ((IEnumerable)arguments["points"]).Cast<Dictionary<string, object>>().ToArray();
            if (previous.Length != points.Length)
                throw new Fault("POINT_COUNT_MISMATCH", "Update requires the existing instruction count.");
            var poses = new List<Matrix4>();
            var replacements = new List<RsMoveInstruction>();
            for (int i = 0; i < points.Length; i++)
            {
                var point = points[i];
                var xyz = ((IEnumerable)point["xyz_mm"]).Cast<object>().Select(Convert.ToDouble).ToArray();
                if (xyz.Length != 3 || xyz.Any(value => Double.IsNaN(value) || Double.IsInfinity(value) || System.Math.Abs(value) > 10000))
                    throw new Fault("INVALID_ARGUMENT", "Expected finite XYZ within +/-10000 mm.");
                poses.Add(Pose(new Dictionary<string, object> { { "x_mm", xyz[0] }, { "y_mm", xyz[1] }, { "z_mm", xyz[2] }, { "quaternion_wxyz", arguments["quaternion_wxyz"] } }));
                string motion = Text(point, "motion");
                if (motion != "MoveJ" && motion != "MoveL")
                    throw new Fault("INVALID_ARGUMENT", "Only MoveJ and MoveL are supported.");
                var old = previous[i];
                var target = TaskOf().Targets.Cast<RsTarget>().Single(t => t.RobTarget == old.GetToRobTarget() && t.WorkObject == old.GetWorkObject());
                var replacement = new RsMoveInstruction(TaskOf(), "Move", "Default", motion == "MoveJ" ? MotionType.Joint : MotionType.Linear,
                    old.GetWorkObject().Name, target.Name, old.GetToolData().Name);
                replacement.InstructionArguments["Speed"].Value = old.InstructionArguments["Speed"].Value;
                replacement.InstructionArguments["Zone"].Value = old.InstructionArguments["Zone"].Value;
                replacements.Add(replacement);
            }
            Project.UndoContext.BeginUndoStep("EngiAxis update native motion points");
            try
            {
                for (int i = 0; i < poses.Count; i++)
                {
                    previous[i].GetToRobTarget().Frame.Matrix = poses[i];
                    path.Instructions[i] = replacements[i];
                }
                validatedSignature = null;
                syncedSignature = null;
                return new
                {
                    name = path.Name,
                    updated = poses.Count,
                    motion_updated = true,
                    requires_validation = true,
                    pen_down_annotation = "planning_only; measured ink requires explicit render_ink and height-window settings"
                };
            }
            catch { Project.UndoContext.CancelUndoStep(CancelUndoStepType.Rollback); throw; }
            finally { Project.UndoContext.EndUndoStep(); }
        }
    }
}
