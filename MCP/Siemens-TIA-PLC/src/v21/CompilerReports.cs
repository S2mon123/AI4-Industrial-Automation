using System;
using System.Collections.Generic;
using Siemens.Engineering.Compiler;

namespace SiemensPlcMcp;

// Original report adapter over the documented V21 Openness message tree.
internal static class CompilerReports
{
    internal static object Capture(CompilerResult result)
    {
        var messages = new List<object>();
        bool truncated = false;
        void Walk(IEnumerable<CompilerResultMessage> nodes, int? parent, int depth)
        {
            foreach (var node in nodes)
            {
                if (messages.Count >= 10000 || depth > 64) { truncated = true; return; }
                int index = messages.Count;
                messages.Add(new { index, parent, depth, path = node.Path, state = node.State.ToString(),
                    description = node.Description, errors = node.ErrorCount, warnings = node.WarningCount });
                Walk(node.Messages, index, depth + 1);
            }
        }
        Walk(result.Messages, null, 0);
        return new { status = result.ErrorCount == 0 && result.State.ToString() != "Error" ? "COMPILED" : "COMPILE_FAILED",
            state = result.State.ToString(), errors = result.ErrorCount, warnings = result.WarningCount,
            messages, truncated, runtimeVerified = false };
    }
}
