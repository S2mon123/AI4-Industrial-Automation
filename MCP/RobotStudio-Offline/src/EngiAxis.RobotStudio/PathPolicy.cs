using System;
using System.IO;

namespace EngiAxis.RobotStudio
{
    internal static class PathPolicy
    {
        internal static string Under(string root, string relative)
        {
            if (String.IsNullOrWhiteSpace(relative) || Path.IsPathRooted(relative) || relative.Contains(":"))
                throw new Fault("PATH_OUTSIDE_WORKSPACE", "Expected a relative local workspace path.");
            string fullRoot = Path.GetFullPath(root).TrimEnd(Path.DirectorySeparatorChar);
            if (fullRoot.StartsWith(@"\\", StringComparison.Ordinal))
                throw new Fault("NETWORK_PATH_REJECTED", "Only local paths are permitted.");
            string path = Path.GetFullPath(Path.Combine(fullRoot, relative));
            if (!path.StartsWith(fullRoot + Path.DirectorySeparatorChar, StringComparison.OrdinalIgnoreCase))
                throw new Fault("PATH_OUTSIDE_WORKSPACE", "Path escapes the pinned workspace.");
            for (string cursor = path; cursor != null; cursor = Path.GetDirectoryName(cursor))
            {
                if ((File.Exists(cursor) || Directory.Exists(cursor)) &&
                    (File.GetAttributes(cursor) & FileAttributes.ReparsePoint) != 0)
                    throw new Fault("PATH_REPARSE_REJECTED", "Reparse points are not supported.");
            }
            return path;
        }
    }
}
