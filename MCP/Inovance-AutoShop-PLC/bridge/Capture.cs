using System;
using System.IO;
using System.Reflection;
using Siemens.Engineering;
using Siemens.Engineering.HW;
using Siemens.Engineering.HW.Features;
using Siemens.Engineering.SW;
using Siemens.Engineering.SW.Blocks;
using Siemens.Engineering.SW.Tags;
using Siemens.Engineering.Hmi;
class Capture {
 static int n;
 static string folder;
 static void Export(string kind,string name,Action<FileInfo> a){
 var f=new FileInfo(Path.Combine(folder,kind+(++n)+".xml"));
 try{a(f);Console.WriteLine(f.Name+" "+name);}catch(Exception e){Console.WriteLine("SKIP "+name+" "+e.Message);}
 }
 static void Blocks(PlcBlockGroup g){
 foreach(var b in g.Blocks)Export("block",b.Name,f=>b.Export(f,ExportOptions.WithDefaults));
 foreach(var sub in g.Groups)Blocks(sub);
 }
 static void Tags(PlcTagTableGroup g){
 foreach(var b in g.TagTables)Export("tags",b.Name,f=>b.Export(f,ExportOptions.WithDefaults));
 foreach(var sub in g.Groups)Tags(sub);
 }
 static void Item(DeviceItem i){
 Console.WriteLine("item "+i.Name);
 var c=i.GetService<SoftwareContainer>();
 if(c!=null){
 var plc=c.Software as PlcSoftware;
 if(plc!=null){Blocks(plc.BlockGroup);Tags(plc.TagTableGroup);}
 var h=c.Software as HmiTarget;
 if(h!=null){
 foreach(var s in h.ScreenFolder.Screens)Export("screen",s.Name,f=>s.Export(f,ExportOptions.WithDefaults));
 foreach(var t in h.TagFolder.TagTables)Export("panel",t.Name,f=>t.Export(f,ExportOptions.WithDefaults));
 }}
 foreach(var j in i.DeviceItems)Item(j);
 }
 static void Run(string path){
 using(var portal=new TiaPortal(TiaPortalMode.WithoutUserInterface)){
 var project=portal.Projects.Open(new FileInfo(path));
 foreach(var d in project.Devices){Console.WriteLine("device "+d.Name);foreach(var i in d.DeviceItems)Item(i);}
 project.Close();
 }}
 static int Main(string[] args){
 AppDomain.CurrentDomain.AssemblyResolve+=(s,e)=>{var f=Path.Combine(Environment.GetEnvironmentVariable("TIA_API"),new AssemblyName(e.Name).Name+".dll");return File.Exists(f)?Assembly.LoadFrom(f):null;};
 try{folder=args[1];if(Directory.Exists(folder))return 2;Directory.CreateDirectory(folder);Run(args[0]);return 0;}catch(Exception e){Console.WriteLine(e);return 1;}
 }}
