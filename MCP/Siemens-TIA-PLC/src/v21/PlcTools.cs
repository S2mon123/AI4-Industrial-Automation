using System;
using System.Collections.Generic;
using System.ComponentModel;
using System.IO;
using System.Linq;
using System.Xml.Linq;
using ModelContextProtocol.Server;
using Siemens.Engineering;
using Siemens.Engineering.SW;
using Siemens.Engineering.SW.Blocks;
using Siemens.Engineering.SW.ExternalSources;
using Siemens.Engineering.SW.Tags;

namespace SiemensPlcMcp;

[McpServerToolType]
public sealed class PlcTools(ToolHost backend)
{
    private static bool Same(string first, string second) => string.Equals(first, second, StringComparison.OrdinalIgnoreCase);
    private static string Selection(string path) => path.Trim().Trim('/');
    private static PlcBlock Block(PlcSoftware plc, string path) => TiaSdk.Pick(
        PlcNavigator.AllBlocks(plc).Where(b=>Same(b.Path,Selection(path)) || Same(b.Block.Name,path)).Select(b=>b.Block),
        "Choose one exact PLC block path.");
    private static PlcTagTable Table(PlcSoftware plc, string path) => TiaSdk.Pick(
        PlcNavigator.AllTagTables(plc).Where(t=>Same(t.Path,Selection(path))).Select(t=>t.Table),
        "Choose one exact tag table path.");
    private static PlcTag Tag(PlcSoftware plc, string path, string name) =>
        Table(plc,path).Tags.Find(name) ?? throw new InvalidOperationException("Tag not found: " + name);
    private static PlcBlockGroup Group(PlcSoftware plc, string path)
    {
        PlcBlockGroup current=plc.BlockGroup;
        foreach (var component in Selection(path).Split(new[]{'/'},StringSplitOptions.RemoveEmptyEntries))
            current = TiaSdk.Pick(current.Groups.Where(x=>Same(x.Name,component)), "Program group unavailable: "+component);
        return current;
    }
    private static bool InGroup(string path, string group) =>
        group.Length==0 || Same(path,group) || path.StartsWith(group+"/",StringComparison.OrdinalIgnoreCase);

    [McpServerTool, Description("Report V21 SDK and available Portal sessions.")]
    public string plc_health() => ToolHost.Run(() => ToolHost.Json(new
    {
        ready=TiaSdk.Find()!=null, mode=backend.Writable?"write":"read-only",
        instances=TiaPortal.GetProcesses().Select(x=>new{x.Id, project=x.ProjectPath?.Name})
    }));

    [McpServerTool, Description("List PLC program, data type and tag table counts.")]
    public string plc_software_summary(string? softwarePath=null) => ToolHost.Run(()=>backend.Read(softwarePath,plc=>
        ToolHost.Json(new { name=plc.Name, blocks=PlcNavigator.AllBlocks(plc).Count(),
            types=PlcNavigator.AllTypes(plc).Count(), tagTables=PlcNavigator.AllTagTables(plc).Count(),
            tags=PlcNavigator.AllTags(plc).Count() })));

    [McpServerTool, Description("List blocks with group path, number and language.")]
    public string plc_list_blocks(string groupPath="", string? softwarePath=null) => ToolHost.Run(()=>backend.Read(softwarePath,plc=>
        ToolHost.Json(PlcNavigator.AllBlocks(plc).Where(b=>InGroup(b.GroupPath,Selection(groupPath))).Select(b=>
            new { path=b.Path,name=b.Block.Name,number=b.Block.Number,language=b.Block.ProgrammingLanguage.ToString() }))));

    [McpServerTool, Description("Read PLC tags and their declarative addresses.")]
    public string plc_list_tags(string tagTablePath="", string? namePattern=null, string? softwarePath=null) => ToolHost.Run(()=>
        backend.Read(softwarePath,plc=>ToolHost.Json(PlcNavigator.AllTags(plc)
            .Where(t=>InGroup(t.Path,Selection(tagTablePath)) &&
                (namePattern==null || System.Text.RegularExpressions.Regex.IsMatch(
                    t.Tag.Name,namePattern,System.Text.RegularExpressions.RegexOptions.IgnoreCase,TimeSpan.FromMilliseconds(200))))
            .Select(t=>new{path=t.Path,name=t.Tag.Name,dataType=t.Tag.DataTypeName,address=t.Tag.LogicalAddress}))));

    private static XDocument DecodeBlock(PlcBlock block)
    {
        var file=new FileInfo(Path.Combine(Path.GetTempPath(),"plc-interface-"+Guid.NewGuid().ToString("N")+".xml"));
        try { block.Export(file,ExportOptions.WithDefaults); return XDocument.Load(file.FullName); }
        finally { if(File.Exists(file.FullName)) File.Delete(file.FullName); }
    }

    [McpServerTool, Description("Read block declaration sections and member types.")]
    public string plc_block_interface(string blockPath,string? softwarePath=null) => ToolHost.Run(()=>backend.Read(softwarePath,plc=>
        ToolHost.Json(DecodeBlock(Block(plc,blockPath)).Descendants().Where(n=>n.Name.LocalName=="Section")
            .Select(n=>new{section=(string?)n.Attribute("Name"),members=n.Elements().Where(x=>x.Name.LocalName=="Member")
                .Select(x=>new{name=(string?)x.Attribute("Name"),type=(string?)x.Attribute("Datatype")})}))));

    [McpServerTool, Description("Compile one PLC block in the selected offline project.")]
    public string plc_compile_block(string blockPath,string? softwarePath=null) =>
        ToolHost.Run(()=>backend.Write(softwarePath,plc=>TiaSdk.Compile(Block(plc,blockPath))));

    [McpServerTool, Description("Compile the selected PLC software.")]
    public string plc_compile(string? softwarePath=null) => ToolHost.Run(()=>backend.Write(softwarePath,TiaSdk.Compile));

    [McpServerTool, Description("Compile offline PLC software or one block and retain structured diagnostic paths, severity and message ancestry. Requires the exact authorized test project; does not save or connect to devices.")]
    public string plc_compile_report(string? blockPath = null, string? softwarePath = null) =>
        ToolHost.Run(() => backend.Write(softwarePath, plc => ToolHost.Json(CompilerReports.Capture(
            PlcNavigator.Compile(blockPath == null ? plc : (IEngineeringServiceProvider)Block(plc, blockPath))))));

    [McpServerTool, Description("Export a textual source for one exact SCL block, optionally including referenced blocks/types. Writes only a new directory and verifies nonempty output with SHA-256. No protected-block bypass.")]
    public string plc_export_source_bundle(string blockPath, string outputDirectory, bool withDependencies = false,
        string? softwarePath = null) => ToolHost.Run(() => backend.Read(softwarePath, plc =>
    {
        var block = Block(plc, blockPath);
        if (!Same(block.ProgrammingLanguage.ToString(), "SCL"))
            throw new InvalidOperationException("Source bundles currently require an SCL block; use native XML/document export for other languages.");
        if (block is not IGenerateSource readable)
            throw new InvalidOperationException("Selected block cannot generate textual source; use its native XML/document export.");
        var folder = LadderProject.FreshArtifacts(outputDirectory);
        var file = new FileInfo(Path.Combine(folder.FullName, "source.scl"));
        plc.ExternalSourceGroup.GenerateSource(new[] { readable }, file,
            withDependencies ? GenerateOptions.WithDependencies : GenerateOptions.None);
        return ToolHost.Json(LadderProject.SourceEvidence(file, block.Name, withDependencies));
    }));

    [McpServerTool, Description("Create a PLC tag with its address and data type.")]
    public string plc_create_tag(string tagTablePath,string name,string dataType,string logicalAddress="",string? softwarePath=null) =>
        ToolHost.Run(()=>backend.Write(softwarePath,plc=>Table(plc,tagTablePath).Tags.Create(name,dataType,logicalAddress).Name));

    [McpServerTool, Description("Update the supplied fields of a PLC tag.")]
    public string plc_update_tag(string tagTablePath,string name,string? newName=null,string? dataType=null,
        string? logicalAddress=null,string? softwarePath=null) => ToolHost.Run(()=>backend.Write(softwarePath,plc=>
    {
        var tag=Tag(plc,tagTablePath,name);
        if(dataType!=null)tag.DataTypeName=dataType;
        if(logicalAddress!=null)tag.LogicalAddress=logicalAddress;
        if(newName!=null)tag.Name=newName;
        return tag.Name;
    }));

    [McpServerTool, Description("Delete one selected PLC tag.")]
    public string plc_delete_tag(string tagTablePath,string name,string? softwarePath=null) => ToolHost.Run(()=>backend.Write(softwarePath,plc=>
    {
        Tag(plc,tagTablePath,name).Delete();
        return "Deleted " + name;
    }));

    [McpServerTool, Description("Export a PLC block to native XML.")]
    public string plc_export_block_xml(string blockPath,string exportPath,string? softwarePath=null) => ToolHost.Run(()=>backend.Read(softwarePath,plc=>
    {
        var dest=TiaSdk.Output(exportPath);
        Block(plc,blockPath).Export(dest,ExportOptions.WithDefaults);
        return dest.FullName;
    }));

    [McpServerTool, Description("Export a PLC block as a textual Siemens source.")]
    public string plc_export_block_source(string blockPath,string exportPath,string? softwarePath=null) => ToolHost.Run(()=>backend.Read(softwarePath,plc=>
    {
        var dest=TiaSdk.Output(exportPath);
        var readable=Block(plc,blockPath) as IGenerateSource ??
            throw new InvalidOperationException("This block does not expose source generation.");
        plc.ExternalSourceGroup.GenerateSource(new[]{readable},dest);
        return dest.FullName;
    }));

    [McpServerTool, Description("Export a PLC block as SIMATIC SD documents.")]
    public string plc_export_block_documents(string blockPath,string exportPath,string? softwarePath=null) =>
        ToolHost.Run(()=>backend.Read(softwarePath,plc=>
    {
        if (Directory.Exists(exportPath)) throw new IOException("Use a new export directory.");
        var folder=Directory.CreateDirectory(Path.GetFullPath(exportPath));
        var block=Block(plc,blockPath);
        block.ExportAsDocuments(folder,block.Name);
        return folder.FullName;
    }));

    [McpServerTool, Description("Export one PLC tag table.")]
    public string plc_export_tag_table(string tagTablePath,string exportPath,string? softwarePath=null) =>
        ToolHost.Run(()=>backend.Read(softwarePath,plc=>
    {
        var dest=TiaSdk.Output(exportPath);
        Table(plc,tagTablePath).Export(dest,ExportOptions.WithDefaults);
        return dest.FullName;
    }));

    [McpServerTool, Description("Import or replace a block from native XML.")]
    public string plc_import_block_xml(string groupPath,string importPath,string? softwarePath=null) =>
        ToolHost.Run(()=>backend.Write(softwarePath,plc=>
            ToolHost.Json(Group(plc,groupPath).Blocks.Import(new FileInfo(importPath),ImportOptions.Override).Select(b=>b.Name))));

    [McpServerTool, Description("Generate blocks from a Siemens source or import a SIMATIC SD document.")]
    public string plc_import_block_source(string groupPath,string importPath,string? softwarePath=null) =>
        ToolHost.Run(()=>backend.Write(softwarePath,plc=>
    {
        var file=new FileInfo(Path.GetFullPath(importPath));
        if(!file.Exists) throw new FileNotFoundException("Source file unavailable.",file.FullName);
        var group=Group(plc,groupPath);
        if(file.Extension.Equals(".s7dcl",StringComparison.OrdinalIgnoreCase))
        {
            var report=group.Blocks.ImportFromDocuments(file.Directory!,Path.GetFileNameWithoutExtension(file.Name),
                ImportDocumentOptions.Override);
            return report.State.ToString();
        }
        var input=plc.ExternalSourceGroup.ExternalSources.CreateFromFile(file.Name,file.FullName);
        try
        {
            var generated=group is PlcBlockUserGroup folder
                ? input.GenerateBlocksFromSource(folder,GenerateBlockOption.None)
                : input.GenerateBlocksFromSource(GenerateBlockOption.None);
            return ToolHost.Json(generated.Select(b=>b.ToString()));
        }
        finally {input.Delete();}
    }));

    [McpServerTool, Description("Import a native PLC tag-table file into the current PLC.")]
    public string plc_import_tag_table(string importPath,string? softwarePath=null) => ToolHost.Run(()=>backend.Write(softwarePath,plc=>
        ToolHost.Json(plc.TagTableGroup.TagTables.Import(new FileInfo(importPath),ImportOptions.Override).Select(t=>t.Name))));

    [McpServerTool, Description("Save the selected TIA engineering project.")]
    public string plc_save_project(string? softwarePath=null) => ToolHost.Run(()=>
    {
        backend.Require(AccessMode.Write);
        return TiaSdk.InProject(backend.ProjectPath,backend.PortalId,project=>
        {
            if(softwarePath!=null && !TiaSdk.SoftwareIn(project).Any(x=> Same(x.Software.Name,softwarePath)
                || Same(x.Device+"/"+x.Software.Name,softwarePath))) throw new InvalidOperationException("PLC selection was not found.");
            project.Save();
            return project.Name;
        });
    });

    [McpServerTool, Description("Find blocks referencing a PLC symbol or block name.")]
    public string plc_where_used(string name,string? softwarePath=null) => ToolHost.Run(()=>backend.Read(softwarePath,plc=>
    {
        var uses=new List<string>();
        var skipped=new List<string>();
        foreach(var row in PlcNavigator.AllBlocks(plc))
        {
            try
            {
                if(DecodeBlock(row.Block).Descendants().Any(x=>
                    x.Name.LocalName is "Component" or "CallInfo" && Same((string?)x.Attribute("Name")??"",name)))
                    uses.Add(row.Path);
            }
            catch(Siemens.Engineering.EngineeringException) { skipped.Add(row.Path); }
        }
        return ToolHost.Json(new{uses,skipped});
    }));
}
