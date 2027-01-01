using System;
using System.Collections.Generic;

namespace EngiAxis.RobotStudio
{
    internal static partial class Native
    {
        internal static bool AllowOfflineWrites;
        internal static bool StopUnconfirmed;
        private static readonly HashSet<string> reads = new HashSet<string>
        {
            "rs_health", "rs_request_status", "rs_simulation_status", "rs_simulation_stop", "rs_controller_disconnect",
            "rs_station_summary", "rs_path_read", "rs_component_read", "rs_controller_status",
            "rs_runtime_diagnostics", "rs_frame_diagnostics", "rs_library_list", "rs_diagnostics", "rs_collision_check"
        };
        private static readonly HashSet<string> duringRun = new HashSet<string>
        {
            "rs_health", "rs_request_status", "rs_simulation_status", "rs_simulation_stop", "rs_controller_disconnect",
            "rs_simulation_pause", "rs_simulation_resume", "rs_path_read", "rs_component_read",
            "rs_controller_status", "rs_runtime_diagnostics", "rs_station_summary"
        };

        internal static bool IsRunActive() => StopUnconfirmed || ending || runState == "starting" ||
            runState == "running" || runState == "paused";

        internal static void GuardOperation(string operation)
        {
            if (!AllowOfflineWrites && !reads.Contains(operation))
                throw new Fault("ACCESS_DENIED", "Offline writes are disabled in the selected private settings.");
            if (IsRunActive() && !duringRun.Contains(operation))
                throw new Fault("RUN_ACTIVE", "Stop the owned run before changing its scene or configuration.");
        }

        internal static void ReleaseResources()
        {
            sampleTimer?.Stop();
            sampleTimer?.Dispose();
            sampleTimer = null;
            try
            {
                pc?.Logoff();
            }
            catch (Exception error) { Entry.Log("logoff_failed", new { message = error.Message }); }
            pc?.Dispose();
            pc = null;
            try
            {
                localVc?.Detach();
            }
            catch (Exception error) { Entry.Log("detach_failed", new { message = error.Message }); }
            localVc = null;
        }
    }
}
