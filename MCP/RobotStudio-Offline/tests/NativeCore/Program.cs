using System;
using System.IO;
using EngiAxis.RobotStudio;

class Program
{
    static void Expect(string code, Action work)
    {
        try { work(); throw new Exception("Expected " + code); }
        catch (Fault fault) { if (fault.Code != code) throw; }
    }

    static int Main()
    {
        var ledger = new RequestLedger(2);
        ledger.Begin("a", "first");
        Expect("REQUEST_PENDING", () => ledger.Query("a"));
        object result = new object();
        ledger.Complete("a", result);
        if (!Object.ReferenceEquals(result, ledger.Begin("a", "first"))) throw new Exception("Replay changed");
        Expect("REQUEST_ID_CONFLICT", () => ledger.Begin("a", "changed"));
        ledger.Begin("b", "second");
        ledger.Complete("b", "done");
        Expect("SESSION_LIMIT", () => ledger.Begin("c", "third"));
        for (int i = 0; i < 300; i++)
            if (!Object.ReferenceEquals(result, ledger.Query("a"))) throw new Exception("Query budget blocked");
        string root = Path.GetTempPath();
        Expect("PATH_OUTSIDE_WORKSPACE", () => PathPolicy.Under(root, "../escape"));
        Expect("PATH_OUTSIDE_WORKSPACE", () => PathPolicy.Under(root, @"C:\outside"));
        if (!PathPolicy.Under(root, "中文/path.json").StartsWith(root)) throw new Exception("Chinese path failed");
        Console.WriteLine("PASS: mutation replay, conflict, pending, capacity, unbudgeted query and paths");
        return 0;
    }
}
