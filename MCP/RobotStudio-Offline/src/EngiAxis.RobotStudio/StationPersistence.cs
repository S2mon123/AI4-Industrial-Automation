using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Security.Cryptography;
using System.Web.Script.Serialization;
using ABB.Robotics.RobotStudio;
using ABB.Robotics.RobotStudio.Stations;

namespace EngiAxis.RobotStudio
{
    internal static partial class Native
    {
        private static string FileDigest(string path)
        {
            using (var sha = SHA256.Create())
            using (var stream = File.Open(path, FileMode.Open, FileAccess.Read, FileShare.ReadWrite))
                return BitConverter.ToString(sha.ComputeHash(stream));
        }

        private static object SaveStation(Dictionary<string, object> arguments)
        {
            Station station = Own();
            string path = PathIn(Text(arguments, "path"));
            if (!String.Equals(Path.GetExtension(path), ".rsstn", StringComparison.OrdinalIgnoreCase))
                throw new Fault("INVALID_ARGUMENT", "Native station output must use .rsstn.");
            if (File.Exists(path) || File.Exists(path + ".proof.json"))
                throw new Fault("OUTPUT_EXISTS", "Refusing to overwrite a station or its ownership proof.");
            foreach (RsIrc5Controller controller in station.Irc5Controllers)
            {
                string absolute = Path.GetFullPath(controller.SystemPath);
                if (!absolute.StartsWith(RuntimeWorkspace.TrimEnd('\\') + "\\", StringComparison.OrdinalIgnoreCase))
                    throw new Fault("CONTROLLER_NOT_OWNED", "Station contains an external runtime.");
                ControllerPathIn(absolute.Substring(RuntimeWorkspace.TrimEnd('\\').Length + 1));
                VerifyControllerReceipt(absolute);
            }
            Directory.CreateDirectory(Path.GetDirectoryName(path));
            station.SaveAs(path, ProjectFormat.SingleFile);
            var proof = new
            {
                scope = "local_virtual_only",
                sha256 = FileDigest(path),
                version = "0.3.1",
                controllers = station.Irc5Controllers.Cast<RsIrc5Controller>().Select(c => c.SystemPath).ToArray()
            };
            File.WriteAllText(path + ".proof.json", new JavaScriptSerializer().Serialize(proof));
            return new
            {
                path,
                bytes = new FileInfo(path).Length,
                summary = Summary(station)
            };
        }

        private static void VerifyStationBeforeLoad(string path)
        {
            string marker = PathIn((path + ".proof.json").Substring(Workspace.TrimEnd('\\').Length + 1));
            if (!File.Exists(marker))
                throw new Fault("STATION_NOT_OWNED", "Only module-saved stations with an intact proof may load.");
            var proof = new JavaScriptSerializer().Deserialize<Dictionary<string, object>>(File.ReadAllText(marker));
            if (Convert.ToString(proof["scope"]) != "local_virtual_only" || Convert.ToString(proof["sha256"]) != FileDigest(path))
                throw new Fault("STATION_PROOF_MISMATCH", "Station bytes no longer match their ownership proof.");
            foreach (object value in (System.Collections.IEnumerable)proof["controllers"])
            {
                string absolute = Path.GetFullPath(Convert.ToString(value));
                if (!absolute.StartsWith(RuntimeWorkspace.TrimEnd('\\') + "\\", StringComparison.OrdinalIgnoreCase))
                    throw new Fault("CONTROLLER_NOT_OWNED", "Station references an external runtime.");
                ControllerPathIn(absolute.Substring(RuntimeWorkspace.TrimEnd('\\').Length + 1));
                VerifyControllerReceipt(absolute);
            }
        }

        private static void VerifyControllerReceipt(string path)
        {
            var proof = new JavaScriptSerializer().Deserialize<Dictionary<string, object>>(
                File.ReadAllText(Path.Combine(path, ".engiaxis-vc.json")));
            Guid actual = ABB.Robotics.Controllers.VirtualController.GetSystemId(path);
            if (Convert.ToString(proof["scope"]) != "local_virtual_only" ||
                !Guid.TryParse(Convert.ToString(proof["system_id"]), out Guid expected) || expected != actual)
                throw new Fault("CONTROLLER_ID_MISMATCH", "Provisioning receipt does not match the local system.");
        }
    }
}
