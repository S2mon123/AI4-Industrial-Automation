using System;
using System.IO;
using System.Linq;
using System.Reflection;
using System.Runtime.CompilerServices;
using System.Web.Script.Serialization;
using ABB.Robotics.RIM;
class Program
{
    static string installRoot; static string moduleRoot; static System.Collections.Generic.Dictionary<string, object> config;
    static int Main(string[] args)
    {
        try
        {
            Console.OutputEncoding = System.Text.Encoding.UTF8;
            if (args.Length < 2)
                throw new ArgumentException("Expected an absolute settings path and a native worker operation");
            string configPath = Path.GetFullPath(args[0]);
            moduleRoot = Path.GetDirectoryName(configPath);
            config = new JavaScriptSerializer().Deserialize<System.Collections.Generic.Dictionary<string, object>>(File.ReadAllText(configPath));
            installRoot = Path.GetFullPath((string)config["robotstudio_root"]);
            args = args.Skip(1).ToArray();
            AppDomain.CurrentDomain.AssemblyResolve += (s, e) => { string p = Path.Combine(installRoot, "Bin", new AssemblyName(e.Name).Name + ".dll"); return File.Exists(p) ? Assembly.LoadFrom(p) : null; };
            object r = Run(args);
            Console.WriteLine(new JavaScriptSerializer { MaxJsonLength = 4 * 1024 * 1024 }.Serialize(new
            {
                ok = true,
                result = r
            }));
            return 0;
        }
        catch (Exception e) { Console.WriteLine(new JavaScriptSerializer().Serialize(new { ok = false, error = new { type = e.GetType().FullName, message = e.Message, inner = e.InnerException?.Message, stack = e.StackTrace } })); return 1; }
    }
    static void CheckParents(string path)
    {
        if (path.StartsWith(@"\\", StringComparison.Ordinal))
            throw new Exception("Only local runtime paths are permitted.");
        for (string p = path; p != null; p = Path.GetDirectoryName(p))
        {
            if ((File.Exists(p) || Directory.Exists(p)) && (File.GetAttributes(p) & FileAttributes.ReparsePoint) != 0)
                throw new Exception("Reparse paths are not permitted.");
        }
    }
    [MethodImpl(MethodImplOptions.NoInlining)]
    static object Run(string[] args)
    {
        if (args.Length == 0)
            return new
            {
                licensing = Enum.GetNames(typeof(LicensingModel)),
                manager_parameters = typeof(SettingsManager).GetConstructors().Select(c => c.GetParameters().Select(p => new { name = p.Name, type = p.ParameterType.FullName })),
                product_parameters = typeof(ProductInformation).GetConstructors().Select(c => c.GetParameters().Select(p => p.Name))
            };
        PythonEnvironment.PythonModulePaths = new[] { Path.Combine(installRoot, "Python", "script"), Path.Combine(installRoot, "Python", "Lib") };
        string media = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.CommonApplicationData), "ABB", "DistributionPackages", "ABB.RobotWare-6.16.0025", "RobotPackages", "RobotWare_RPK_6.16.0025");
        if (config.ContainsKey("robotware_media") && !String.IsNullOrWhiteSpace(Convert.ToString(config["robotware_media"])))
            media = Path.GetFullPath(Convert.ToString(config["robotware_media"]));
        else if (!Directory.Exists(media))
            media = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.CommonApplicationData), "ABB", "DistributionPackages2", "ABB.RobotWare-6.16.0025", "RobotPackages", "RobotWare_RPK_6.16.0025");
        CheckParents(media);
        string manifest = Path.Combine(media, "abb.robotics.robotware_6.16.0025.rmf");
        if (!File.Exists(manifest))
            throw new FileNotFoundException("ROBOTWARE_MEDIA_MISSING: install RW6.16.0025 or select its official media directory in private settings");
        var product = new ProductInformation(manifest);
        var reader = ProductManifestReader.ProductManifestFileReader(manifest);
        if (args[0] == "catalog")
            return reader.FeaturesInfo.Where(f => f.Id.Contains(".robots.")).Select(f => new { id = f.Id, name = f.DisplayName });
        if (args[0] != "create" || args.Length < 3)
            throw new ArgumentException("Unknown native worker operation or missing output/name");
        if (!config.ContainsKey("allow_offline_writes") || !(config["allow_offline_writes"] is bool allowed) || !allowed)
            throw new UnauthorizedAccessException("Offline writes are disabled in private settings");
        var lic = new LicenseInformation(Path.Combine(media, "virtual.abb.robotics.robotware.rlf"));
        var settings = new SettingsManager(new[] { product }, new[] { lic }, "", default(LicensingModel));
        Action<Feature> select = f => { Console.Error.WriteLine("Selecting " + f.FeatureId); var r = settings.SetFeature(f); if (r.DependencySelections != null && r.DependencySelections.Any()) { var alternatives = r.DependencySelections.ToArray(); if (alternatives.Length != 1) throw new Exception("Ambiguous feature dependencies for " + f.FeatureId); settings.SetFeature(alternatives[0]); } };
        string robotFeature = args.Length > 3 ? args[3] : "abb.robotics.robotware.robots.irb6700.235-2_65";
        if (!reader.FeaturesInfo.Any(f => f.Id == robotFeature && f.Id.Contains(".robots.")))
            throw new Exception("Robot feature is not present in the installed ABB media manifest.");
        select(new Feature(robotFeature, 1));
        select(new Feature("abb.robotics.robotware.base", 1));
        select(new Feature("abb.robotics.robotware.languages.english", 1));
        if (args[0] == "create")
        {
            string root = Path.GetFullPath((string)config["runtime_workspace"]).TrimEnd(Path.DirectorySeparatorChar);
            if (root.Any(ch => ch > 127))
                throw new Exception("RW6 virtual-system runtime requires an ASCII path.");
            string target = Path.GetFullPath(args[1]);
            CheckParents(root);
            CheckParents(target);
            if (!target.StartsWith(root + "\\", StringComparison.OrdinalIgnoreCase) || Directory.Exists(target))
                throw new Exception("Output must be a new directory in the plugin workspace.");
            string name = args[2];
            if (!System.Text.RegularExpressions.Regex.IsMatch(name, @"^[A-Za-z][A-Za-z0-9_]{0,30}$"))
                throw new Exception("Invalid system name");
            var system = new ControllerSystem(name, "EngiAxis isolated offline IRB6700 writing");
            system.AddProduct(product);
            system.AddLicense(lic);
            system.SelectedSettings = settings.GetSettings;
            string cache = Path.Combine(root, "RobotWareCache");
            Directory.CreateDirectory(cache);
            Directory.CreateDirectory(target);
            var created = new RobInstallManager().CreateVirtualController(system, target, cache);
            if (created.ControllerId.CtrlType.ToString() != "VC")
                throw new InvalidOperationException("Native creation did not return a virtual controller");
            string actual = new Uri(created.ControllerId.Uri).IsFile ? new Uri(created.ControllerId.Uri).LocalPath : created.ControllerId.Uri;
            if (!Directory.Exists(actual))
                actual = Directory.EnumerateFiles(target, "RW6system.xml", SearchOption.AllDirectories).Select(Path.GetDirectoryName).Single();
            string id = ABB.Robotics.Controllers.VirtualController.GetSystemId(actual).ToString();
            File.WriteAllText(Path.Combine(actual, ".engiaxis-vc.json"), new JavaScriptSerializer().Serialize(new
            {
                system_id = id,
                scope = "local_virtual_only",
                name
            }));
            return new
            {
                name,
                system_directory = actual,
                system_id = id,
                controller_uri = created.ControllerId.Uri,
                type = created.ControllerId.CtrlType.ToString(),
                selected = system.SelectedSettings.Features.Select(f => new { id = f.FeatureId, robot = f.RobotNumber })
            };
        }
        return new
        {
            selected = settings.GetSettings.Features.Select(f => new { id = f.FeatureId, robot = f.RobotNumber }),
            language = reader.FeaturesInfo.Where(f => f.Id.IndexOf("english", StringComparison.OrdinalIgnoreCase) >= 0).Select(f => new { id = f.Id, classification = f.Classification.ToString() }),
            create_params = typeof(RobInstallManager).GetMethods().Where(m => m.Name == "CreateVirtualController").Select(m => m.GetParameters().Select(p => p.Name))
        };
    }
}
