using System;
using System.Collections.Concurrent;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Net;
using System.Net.Sockets;
using System.Text;
using System.Threading;
using System.Threading.Tasks;
using System.Web.Script.Serialization;
using ABB.Robotics.RobotStudio;

namespace EngiAxis.RobotStudio
{
    public static class Entry
    {
        internal static string Root;
        internal static string InstallationRoot;
        private static TcpListener listener;
        private static System.Windows.Forms.Timer timer;
        private static readonly ConcurrentQueue<Job> work = new ConcurrentQueue<Job>();
        private static readonly ConcurrentQueue<Job> controls = new ConcurrentQueue<Job>();
        private static readonly SemaphoreSlim connections = new SemaphoreSlim(16);
        private static readonly SemaphoreSlim workSlots = new SemaphoreSlim(6);
        private static readonly SemaphoreSlim controlSlots = new SemaphoreSlim(2);
        private static readonly RequestLedger ledger = new RequestLedger();
        internal static int MutationBudgetRemaining => ledger.Remaining;
        private static readonly object logLock = new object();
        private static bool busy;
        private static bool controlBusy;
        private static string token;

        private sealed class Job
        {
            internal string Id;
            internal string Operation;
            internal Dictionary<string, object> Arguments;
            internal DateTime Deadline = DateTime.UtcNow.AddSeconds(30);
            internal readonly TaskCompletionSource<object> Done = new TaskCompletionSource<object>();
            internal int State;
        }

        internal static bool IsControl(string op) => op == "rs_health" || op == "rs_request_status" ||
            op == "rs_simulation_status" || op == "rs_simulation_stop" || op == "rs_controller_disconnect";

        private static readonly HashSet<string> reads = new HashSet<string>
        {
            "rs_diagnostics", "rs_station_summary", "rs_path_read", "rs_component_read",
            "rs_controller_status", "rs_runtime_diagnostics", "rs_frame_diagnostics",
            "rs_library_list", "rs_collision_check"
        };

        private static JavaScriptSerializer Json() => new JavaScriptSerializer
        {
            MaxJsonLength = 4 * 1024 * 1024,
            RecursionLimit = 64
        };

        public static void AddinMain() => Initialize(null);

        public static void Initialize(string settingsPath)
        {
            if (listener != null)
                return;
            Root = Path.GetFullPath(Path.Combine(Path.GetDirectoryName(typeof(Entry).Assembly.Location), ".."));
            try
            {
                var config = Json().Deserialize<Dictionary<string, object>>(
                    File.ReadAllText(settingsPath ?? Path.Combine(Root, "local-settings.json")));
                token = Native.Text(config, "token");
                if (token.Length < 32)
                    throw new Fault("INVALID_CONFIG", "Credential is too short.");
                InstallationRoot = Path.GetFullPath(Native.Text(config, "robotstudio_root"));
                if (!String.Equals(FileVersionInfo.GetVersionInfo(Process.GetCurrentProcess().MainModule.FileName)
                    .FileVersion, "25.3.11371.0", StringComparison.Ordinal))
                    throw new Fault("SDK_MISMATCH", "Requires RobotStudio 25.3.11371.0.");
                Native.AllowOfflineWrites = config.ContainsKey("allow_offline_writes") && config["allow_offline_writes"] is bool permission && permission;
                Native.Workspace = Path.GetFullPath(Native.Text(config, "workspace"));
                Native.RuntimeWorkspace = Path.GetFullPath(Native.Text(config, "runtime_workspace"));
                PathPolicy.Under(Native.Workspace, "logs");
                PathPolicy.Under(Native.RuntimeWorkspace, "controllers");
                Directory.CreateDirectory(Path.Combine(Native.Workspace, "logs"));
                listener = new TcpListener(IPAddress.Loopback, Convert.ToInt32(config["port"]));
                listener.Start(8);
                timer = new System.Windows.Forms.Timer { Interval = 25 };
                timer.Tick += Tick;
                timer.Start();
                new Thread(Accept) { IsBackground = true, Name = "EngiAxis RS 0.3 IPC" }.Start();
                AppDomain.CurrentDomain.ProcessExit += (s, e) => Shutdown();
                Log("loaded", new
                {
                    version = "0.3.1",
                    pid = Process.GetCurrentProcess().Id
                });
            }
            catch (Exception error)
            {
                Log("load_failed", new
                {
                    type = error.GetType().Name,
                    message = error.Message
                });
                Shutdown();
            }
        }

        internal static bool Log(string name, object data)
        {
            try
            {
                lock (logLock)
                    File.AppendAllText(Path.Combine(Native.Workspace, "logs", "native.jsonl"),
                        Json().Serialize(new
                        {
                            utc = DateTime.UtcNow.ToString("O"),
                            name,
                            data
                        }) + "\n", Encoding.UTF8);
                return true;
            }
            catch { return false; }
        }

        private static object Error(string id, string op, string code, string message) =>
            new
            {
                ok = false,
                request_id = id,
                operation = op,
                error = new
                {
                    code,
                    message,
                    retryable = false
                }
            };

        private static void Accept()
        {
            while (listener != null)
            {
                try
                {
                    TcpClient client = listener.AcceptTcpClient();
                    if (!connections.Wait(0))
                    {
                        client.Dispose();
                        continue;
                    }
                    ThreadPool.QueueUserWorkItem(async _ =>
                    {
                        try
                        {
                            await Handle(client).ConfigureAwait(false);
                        }
                        catch (Exception error) { Log("ipc_failure", new { message = error.Message }); }
                        finally { client.Dispose(); connections.Release(); }
                    });
                }
                catch (SocketException) { return; }
                catch (ObjectDisposedException) { return; }
            }
        }

        private static async Task Handle(TcpClient client)
        {
            client.ReceiveTimeout = 5000;
            client.SendTimeout = 5000;
            using (NetworkStream stream = client.GetStream())
            {
                string id = "unsubmitted", op = "unknown";
                SemaphoreSlim lane = null;
                object response;
                try
                {
                    var data = new List<byte>();
                    int b;
                    while ((b = stream.ReadByte()) >= 0 && b != 10)
                    {
                        if (data.Count >= 1024 * 1024)
                            throw new Fault("REQUEST_TOO_LARGE", "Maximum 1 MiB.");
                        data.Add((byte)b);
                    }
                    var request = Json().Deserialize<Dictionary<string, object>>(Encoding.UTF8.GetString(data.ToArray()));
                    if (!request.TryGetValue("token", out object credential) ||
                        !String.Equals(Convert.ToString(credential), token, StringComparison.Ordinal))
                        throw new Fault("UNAUTHORIZED", "Invalid local credential.");
                    id = Native.Text(request, "request_id");
                    op = Native.Text(request, "operation");
                    if (!System.Text.RegularExpressions.Regex.IsMatch(id, @"^[A-Za-z0-9_-]{1,64}$"))
                        throw new Fault("INVALID_REQUEST_ID", "Invalid request ID.");
                    lane = IsControl(op) ? controlSlots : workSlots;
                    if (!lane.Wait(0))
                    {
                        lane = null;
                        throw new Fault("SERVER_BUSY", "Request lane is full; no operation was queued.");
                    }
                    var job = new Job
                    {
                        Id = id,
                        Operation = op,
                        Arguments = (Dictionary<string, object>)request["arguments"]
                    };
                    (IsControl(op) ? controls : work).Enqueue(job);
                    if (await Task.WhenAny(job.Done.Task, Task.Delay(31000)).ConfigureAwait(false) != job.Done.Task)
                    {
                        bool expired = Interlocked.CompareExchange(ref job.State, 2, 0) == 0;
                        response = Error(id, op, expired ? "EXPIRED" : "OUTCOME_UNKNOWN",
                            expired ? "Expired before native execution." : "Query this request ID before retrying.");
                    }
                    else
                        response = await job.Done.Task.ConfigureAwait(false);
                }
                catch (Exception error) { response = Error(id, op, (error as Fault)?.Code ?? "IPC_ERROR", error.Message); }
                finally { lane?.Release(); }
                byte[] bytes = Encoding.UTF8.GetBytes(Json().Serialize(response) + "\n");
                await stream.WriteAsync(bytes, 0, bytes.Length).ConfigureAwait(false);
            }
        }

        private static void Tick(object sender, EventArgs args)
        {
            if (!controlBusy && controls.TryDequeue(out Job control))
                Run(control, true);
            if (!busy && work.TryDequeue(out Job job))
                Run(job, false);
        }

        private static async void Run(Job job, bool control)
        {
            bool registered = false;
            object result = null;
            if (DateTime.UtcNow > job.Deadline || Interlocked.CompareExchange(ref job.State, 1, 0) != 0)
            {
                job.Done.TrySetResult(Error(job.Id, job.Operation, "EXPIRED", "Expired before execution."));
                return;
            }
            if (control)
                controlBusy = true;
            else
                busy = true;
            try
            {
                if (job.Operation == "rs_request_status")
                    result = ledger.Query(Native.Text(job.Arguments, "request_id"));
                else
                {
                    if (!control && !reads.Contains(job.Operation))
                    {
                        result = ledger.Begin(job.Id, Json().Serialize(new
                        {
                            op = job.Operation,
                            args = job.Arguments
                        }));
                        if (result != null)
                            return;
                        registered = true;
                    }
                    Native.GuardOperation(job.Operation);
                    if (!Log("started", new
                    {
                        request_id = job.Id,
                        operation = job.Operation,
                        arguments = job.Arguments
                    }) && !control)
                        throw new Fault("EVIDENCE_LOG_UNAVAILABLE", "No operation attempted: request log unavailable.");
                    object value = Native.Invoke(job.Operation, job.Arguments);
                    if (value is Task<object> pending)
                        value = await pending;
                    result = new
                    {
                        ok = true,
                        request_id = job.Id,
                        operation = job.Operation,
                        scope = "local_virtual_only",
                        result = value
                    };
                }
            }
            catch (Exception error)
            {
                result = Error(job.Id, job.Operation, (error as Fault)?.Code ??
                    (LicenseValidator.IsNotLicensedException(error) ? "LICENSE_REQUIRED" : "NATIVE_ERROR"), error.Message);
                Log("exception", new
                {
                    request_id = job.Id,
                    type = error.GetType().FullName,
                    stack = error.StackTrace
                });
            }
            finally
            {
                if (registered)
                    ledger.Complete(job.Id, result);
                Log("completed", result);
                if (control)
                    controlBusy = false;
                else
                    busy = false;
                job.Done.TrySetResult(result);
            }
        }

        private static void Shutdown()
        {
            timer?.Stop();
            timer?.Dispose();
            listener?.Stop();
            listener = null;
            Native.ReleaseResources();
        }
    }
}
