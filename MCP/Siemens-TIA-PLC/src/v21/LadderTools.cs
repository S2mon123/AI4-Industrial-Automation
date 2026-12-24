using System.ComponentModel;
using System.Text.Json;
using ModelContextProtocol.Server;

namespace SiemensPlcMcp;

[McpServerToolType]
public sealed class LadDesignTools(ToolHost backend)
{
    [McpServerTool, Description("Check a PLC design plan and its verification scenarios.")]
    public string plc_check_lad_design(string designPath, string outputDirectory) =>
        ToolHost.Run(() => LadderProject.CheckDesign(designPath, outputDirectory));

    [McpServerTool, Description("Build an offline AP21 and compile the authored ladder design.")]
    public string plc_build_lad_design(string designPath, string outputDirectory) => ToolHost.Run(() =>
    {
        backend.Require(AccessMode.Create);
        return LadderProject.BuildDesignFromMcp(designPath, outputDirectory);
    });

    [McpServerTool, Description("Create a NEW offline AP21 from a UTF-8 .scl file, generate program blocks, vendor-compile, export sources, save, close and reopen in a new headless Portal for exact source readback. Uses a synthetic S7-1214C V4.2 target; no I/O connection or download. Requires create mode.")]
    public string plc_build_scl_offline(string sourcePath, string outputDirectory) => ToolHost.Run(() =>
    {
        backend.Require(AccessMode.Create);
        return LadderProject.BuildScl(sourcePath, outputDirectory);
    });

    [McpServerTool, Description("Build and verify a PLC from a graph-based logic plan.")]
    public string plc_build_logic_plan(string planPath, string outputDirectory) => ToolHost.Run(() =>
    {
        backend.Require(AccessMode.Create);
        return LadderProject.BuildLogicFromMcp(planPath, outputDirectory);
    });
}

[McpServerToolType]
public sealed class LadderTools(ToolHost backend)
{
    [McpServerTool, Description("Render the ladder plan to local SIMATIC SD files.")]
    public string plc_lad_render_plan(string planPath, string outputDirectory) =>
        ToolHost.Run(() => LadderProject.Render(planPath, outputDirectory));

    [McpServerTool, Description("Compile and verify an offline ladder project.")]
    public string plc_lad_build_offline(string planPath, string outputDirectory, string? seedProject = null) => ToolHost.Run(() =>
    {
        backend.Require(AccessMode.Create);
        return LadderProject.Build(planPath, outputDirectory, seedProject);
    });

    [McpServerTool, Description("Read commissioned project topology from the offline engineering model.")]
    public string plc_lad_inspect_topology(string? softwarePath = null, string? projectPath = null) =>
        ToolHost.Run(() => backend.Read(softwarePath, plc =>
        {
            var ancestor = (Siemens.Engineering.IEngineeringObject)plc;
            while (ancestor is not Siemens.Engineering.Project) ancestor = (Siemens.Engineering.IEngineeringObject)ancestor.Parent;
            return ToolHost.Json(LadderProject.Snapshot((Siemens.Engineering.Project)ancestor, plc));
        }, projectPath));

    [McpServerTool, Description("Capture an offline AP21 baseline into a new local directory.")]
    public string plc_capture_rebuild_baseline(string referenceProject, string plc, string station, string outputDirectory) =>
        ToolHost.Run(() => LadderProject.CaptureBaseline(referenceProject, plc, station, outputDirectory));

    [McpServerTool, Description("Rebuild an offline PLC and compile its blocks.")]
    public string plc_rebuild_blank(string manifestPath, string outputDirectory) => ToolHost.Run(() =>
    {
        backend.Require(AccessMode.Create);
        return LadderProject.RebuildFromAssets(manifestPath, outputDirectory);
    });

    [McpServerTool, Description("Create editable logic from a previously captured offline baseline.")]
    public string plc_analyze_logic_plan(string manifestPath, string planPath) =>
        ToolHost.Run(() => LadderProject.AnalyzeLogic(manifestPath, planPath));

    [McpServerTool, Description("Populate the specified empty, saved AP21 in an open TIA instance.")]
    public string plc_rebuild_open_project(string manifestPath, string outputDirectory, int portalId, string projectPath) => ToolHost.Run(() =>
    {
        backend.Require(AccessMode.Write, projectPath);
        if (portalId <= 0 || (backend.PortalId.HasValue && backend.PortalId != portalId)) throw new System.ArgumentException("Wrong Portal PID.");
        return LadderProject.RebuildFromAssets(manifestPath,outputDirectory,portalId:portalId,targetProjectPath:projectPath);
    });
}
