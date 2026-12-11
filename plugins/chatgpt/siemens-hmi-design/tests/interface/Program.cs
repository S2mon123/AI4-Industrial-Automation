using System;
using System.IO;
using System.Linq;
using System.Security.Cryptography;
using Siemens.Engineering;

namespace Siemens.Engineering {
    public enum TiaPortalMode { WithoutUserInterface }
    public class Session { public FileInfo? ProjectPath {get;set;} }
    public class TiaPortal : IDisposable {
        public TiaPortal(TiaPortalMode mode) {}
        public static Session[] GetProcesses() => Array.Empty<Session>();
        public Projects Projects {get;} = new();
        public void Dispose() {}
    }
    public class Projects {
        public Project Open(FileInfo path) => new Project(path);
    }
    public class Project {
        public FileInfo File;
        public static int Saves;
        public Project(FileInfo file) { File=file; }
        public void Save() { Saves++; }
        public void Close() {}
    }
}
namespace TiaHmiMcp {
    static class TiaSdk {
        public static bool SamePath(string a,string b) => Path.GetFullPath(a)==Path.GetFullPath(b);
    }
    static class Program {
        static void Main() {
            var root=Directory.CreateTempSubdirectory();
            var source=Path.Combine(root.FullName,"Test.ap21");
            File.WriteAllText(source,"original");
            var digest=SHA256.HashData(File.ReadAllBytes(source));
            try {
                foreach (var test in new[]{"default","wrong","failed","success"}) {
                    Environment.SetEnvironmentVariable("SIEMENS_HMI_TEST_PROJECT",test=="default"?null:test=="wrong"?source+"x":source);
                    string? copy=null;
                    int imports=0;
                    Project.Saves=0;
                    bool success=false;
                    try {
                        OfflineProject.Run(source,p=>{
                            imports++;
                            copy=p.File.FullName;
                            if(copy==source) throw new Exception("Original opened");
                            File.WriteAllText(copy,"imported");
                            return "Screen";
                        },p=>test=="failed"?"state=Error errors=1 warnings=0":"state=Success errors=0 warnings=0");
                        success=true;
                    } catch(InvalidOperationException) {}
                    if(success!=(test=="success") || Project.Saves!=(success?1:0) ||
                       imports!=((test=="success"||test=="failed")?1:0) ||
                       !digest.SequenceEqual(SHA256.HashData(File.ReadAllBytes(source))) ||
                       (copy!=null && File.Exists(copy)!=success)) throw new Exception(test);
                    Console.WriteLine("PASS "+test+" imports="+imports+" saves="+Project.Saves+" source hash unchanged");
                    if(success) Directory.Delete(Path.GetDirectoryName(copy!)!,true);
                }
            } finally { root.Delete(true); }
        }
    }
}
