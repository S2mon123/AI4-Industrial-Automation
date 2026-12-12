using System;
using System.Collections.Generic;
using System.ComponentModel;
using System.IO;
using System.Linq;
using System.Text.Json;
using ModelContextProtocol.Server;
using Siemens.Engineering;
using Siemens.Engineering.Hmi;
using Siemens.Engineering.Hmi.Screen;

namespace TiaHmiMcp;

[McpServerToolType]
public sealed class ClassicHmi
{
    private static bool Same(string first, string second) => string.Equals(first, second, StringComparison.OrdinalIgnoreCase);

    private static string Work(string? project, int? pid, Func<Project, string> work)
    {
        try { return TiaSdk.InProject(project,pid,work); }
        catch (Exception error) { return "ERROR\n" + error.Message; }
    }

    private static HmiTarget Panel(Project project, string? name) =>
        TiaSdk.Pick(TiaSdk.SoftwareIn(project).Select(row=>row.Software).OfType<HmiTarget>()
            .Where(panel=>name==null || Same(panel.Name,name)), "Select a single classic WinCC HMI target.");

    private static IEnumerable<(string Path, Screen Screen)> Screens(IEnumerable<Screen> screens,
        IEnumerable<ScreenFolder> folders, string prefix="")
    {
        foreach (var screen in screens) yield return (prefix+screen.Name,screen);
        foreach(var folder in folders)
            foreach(var item in Screens(folder.Screens,folder.Folders,prefix+folder.Name+"/")) yield return item;
    }

    private static ScreenComposition ScreenFolderFor(HmiTarget panel, string? path)
    {
        if(string.IsNullOrWhiteSpace(path)) return panel.ScreenFolder.Screens;
        var folders=panel.ScreenFolder.Folders.AsEnumerable();
        ScreenFolder? selected=null;
        foreach(var part in path!.Split(new[]{'/'},StringSplitOptions.RemoveEmptyEntries))
        {
            selected=TiaSdk.Pick(folders.Where(folder=>Same(folder.Name,part)), "Screen group not found: "+part);
            folders=selected.Folders;
        }
        return selected?.Screens ?? panel.ScreenFolder.Screens;
    }

    [McpServerTool(Name="Hmi_List"), Description("List classic HMI targets, screens, templates, popups and tag tables.")]
    public string Hmi_List(int? portalId=null) => Work(null,portalId,project=>
        JsonSerializer.Serialize(new { project=project.Name, path=project.Path.FullName,
        targets=TiaSdk.SoftwareIn(project).Select(s=>s.Software).OfType<HmiTarget>().Select(panel=>new
        {
            name=panel.Name, screens=Screens(panel.ScreenFolder.Screens,panel.ScreenFolder.Folders).Select(x=>x.Path),
            templates=panel.ScreenTemplateFolder.ScreenTemplates.Select(t=>t.Name),
            popups=panel.ScreenPopupFolder.ScreenPopups.Select(t=>t.Name),
            tags=panel.TagFolder.TagTables.Select(t=>t.Name)
        }) }));

    [McpServerTool(Name="Hmi_ExportScreen"), Description("Export a classic screen, template, popup or global screen elements to SimaticML.")]
    public string Hmi_ExportScreen(string kind,string name,string exportPath,string? hmiName=null,int? portalId=null) =>
        Work(null,portalId,project=>
    {
        var panel=Panel(project,hmiName);
        var destination=TiaSdk.Output(exportPath);
        switch(kind.Trim().ToLowerInvariant())
        {
            case "screen":
                TiaSdk.Pick(Screens(panel.ScreenFolder.Screens,panel.ScreenFolder.Folders)
                    .Where(s=>Same(s.Path,name)||Same(s.Screen.Name,name)), "Choose one screen name or group path.")
                    .Screen.Export(destination,ExportOptions.WithDefaults);
                break;
            case "template":
                TiaSdk.Pick(panel.ScreenTemplateFolder.ScreenTemplates.Where(t=>Same(t.Name,name)), "Template not found.")
                    .Export(destination,ExportOptions.WithDefaults);
                break;
            case "popup":
                TiaSdk.Pick(panel.ScreenPopupFolder.ScreenPopups.Where(t=>Same(t.Name,name)), "Popup not found.")
                    .Export(destination,ExportOptions.WithDefaults);
                break;
            case "global": panel.ScreenGlobalElements.Export(destination,ExportOptions.WithDefaults); break;
            default: throw new ArgumentException("Use screen, template, popup or global.");
        }
        return destination.FullName;
    });

    [McpServerTool(Name="Hmi_ImportScreen"), Description("Import into a new isolated copy of the selected closed test project, compile and save the copy.")]
    public string Hmi_ImportScreen(string kind,string importPath,string projectPath,bool overwrite=false,
        string? hmiName=null,int? portalId=null,string? screenFolder=null) 
    {
        try
        {
            if (portalId != null) throw new ArgumentException("Use a closed offline test project.");
            return OfflineProject.Run(projectPath, project => Import(project,kind,importPath,overwrite,hmiName,screenFolder),
                project => TiaSdk.Compile(Panel(project,hmiName)));
        }
        catch(Exception e) { return "ERROR\n"+e.Message; }
    }

    private static string Import(Project project,string kind,string importPath,bool overwrite,string? hmiName,string? screenFolder)
    {
        var panel=Panel(project,hmiName);
        var source=new FileInfo(Path.GetFullPath(importPath));
        if(!source.Exists) throw new FileNotFoundException("HMI import file unavailable.",source.FullName);
        var mode=overwrite?ImportOptions.Override:ImportOptions.None;
        switch(kind.Trim().ToLowerInvariant())
        {
            case "screen": return JsonSerializer.Serialize(ScreenFolderFor(panel,screenFolder).Import(source,mode).Select(x=>x.Name));
            case "template": return JsonSerializer.Serialize(panel.ScreenTemplateFolder.ScreenTemplates.Import(source,mode).Select(x=>x.Name));
            case "popup": return JsonSerializer.Serialize(panel.ScreenPopupFolder.ScreenPopups.Import(source,mode).Select(x=>x.Name));
            case "global": panel.ImportScreenGlobalElements(source,mode); return "Imported global screen elements.";
            default: throw new ArgumentException("Use screen, template, popup or global.");
        }
    }

    [McpServerTool(Name="Hmi_ExportTagTable"), Description("Export one HMI tag table for inspection.")]
    public string Hmi_ExportTagTable(string tableName,string exportPath,string? hmiName=null,int? portalId=null) =>
        Work(null,portalId,project=>
    {
        var path=TiaSdk.Output(exportPath);
        TiaSdk.Pick(Panel(project,hmiName).TagFolder.TagTables.Where(x=>Same(x.Name,tableName)), "Tag table not found.")
            .Export(path,ExportOptions.WithDefaults);
        return path.FullName;
    });

    [McpServerTool(Name="Hmi_Compile"), Description("Compile one HMI in the exact open project.")]
    public string Hmi_Compile(string projectPath,string? hmiName=null,int? portalId=null) =>
        OfflineProject.Authorized(projectPath) ? Work(projectPath,portalId,project=>TiaSdk.Compile(Panel(project,hmiName))) : "ERROR\nExplicit test project access required.";

    [McpServerTool(Name="Hmi_SaveProject"), Description("Compile and save a fresh isolated copy of the selected closed test project.")]
    public string Hmi_SaveProject(string projectPath,int? portalId=null) 
    {
        try
        {
            if (portalId != null) throw new ArgumentException("Select a closed test project.");
            return OfflineProject.Run(projectPath, _ => "No import", project => TiaSdk.Compile(Panel(project,null)));
        }
        catch(Exception e) { return "ERROR\n"+e.Message; }
    }
}
