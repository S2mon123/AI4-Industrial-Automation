using System.Threading.Tasks;

namespace EngiAxis.RobotStudio
{
    internal static partial class Native
    {
        private static async Task<object> DisconnectControllerClient()
        {
            bool hadOwnedRun = IsRunActive();
            if (hadOwnedRun)
            {
                await EndRun("cancelled");
                if (StopUnconfirmed)
                    throw new Fault("STOP_UNCONFIRMED", "Owned run stop is unconfirmed; keep the client for explicit status/stop recovery.");
            }
            sampleTimer?.Stop();
            if (pc != null)
            {
                try
                {
                    pc.Logoff();
                }
                finally { pc.Dispose(); pc = null; }
            }
            if (localVc != null)
            {
                try
                {
                    localVc.Detach();
                }
                finally { localVc = null; }
            }
            validatedSignature = null;
            syncedSignature = null;
            return new
            {
                connected = false,
                owned_run_stopped_before_disconnect = hadOwnedRun,
                requires_revalidation = true,
                controller_shutdown_requested = false,
                note = "Client release does not establish stopped state for unrelated programs; reconnect is read-only and never resumes execution."
            };
        }
    }
}
