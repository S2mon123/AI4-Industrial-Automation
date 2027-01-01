using System;
using System.IO;
using System.Reflection;
using System.Web.Script.Serialization;
using System.Collections.Generic;
public static class EngiAxisOfflineBootstrap031
{
    public static void AddinMain()
    {
        string marker = Path.ChangeExtension(typeof(EngiAxisOfflineBootstrap031).Assembly.Location, ".path");
        var config = new JavaScriptSerializer().Deserialize<Dictionary<string, object>>(File.ReadAllText(marker));
        string module = Path.GetFullPath((string)config["module_root"]);
        string settings = Path.GetFullPath((string)config["settings_path"]);
        Assembly.LoadFrom(Path.Combine(module, "prebuilt", "EngiAxis.RobotStudio031.dll"))
            .GetType("EngiAxis.RobotStudio.Entry", true).GetMethod("Initialize").Invoke(null, new object[] { settings });
    }
}
