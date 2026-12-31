using System;
using System.IO;
using System.Reflection;
public static class EngiAxisOfflineBootstrap03
{
    public static void AddinMain()
    {
        string path = File.ReadAllText(Path.ChangeExtension(typeof(EngiAxisOfflineBootstrap03).Assembly.Location, ".path")).Trim();
        Assembly.LoadFrom(Path.Combine(path, "prebuilt", "EngiAxis.RobotStudio03.dll"))
            .GetType("EngiAxis.RobotStudio.Entry", true).GetMethod("AddinMain").Invoke(null, null);
    }
}
