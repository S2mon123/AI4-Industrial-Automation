"""Verify default read-only behavior through the actual MCP entry point."""

import argparse
import asyncio
import json
import os
import sys
from pathlib import Path


async def run(output):
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client

    module = Path(__file__).resolve().parents[1]
    output = Path(output).resolve()
    output.mkdir(parents=True, exist_ok=False)
    profile = output / "readonly-profile.json"
    profile.write_text(
        json.dumps(
            {
                "allow_write": False,
                "artifact_root": str(output / "artifacts"),
                "temporary_root": str(output / "session-temp"),
            }
        ),
        encoding="utf-8",
    )
    params = StdioServerParameters(
        command=sys.executable,
        args=["-u", str(module / "start_mcp.py"), "--config", str(profile)],
        cwd=str(module),
        env={**os.environ, "PYTHONIOENCODING": "utf-8"},
    )
    records = []
    async with stdio_client(params) as (read, write), ClientSession(read, write) as client:
        initialized = await client.initialize()
        assert initialized.serverInfo.version == "0.2.0", initialized
        for name, arguments in [
            ("pf_connect", {}),
            ("pf_context", {}),
            ("pf_create_demo", {"name": "Must Not Exist", "confirm": True}),
            ("pf_disconnect", {}),
        ]:
            response = await client.call_tool(name, arguments)
            result = response.structuredContent
            records.append(
                {
                    "tool": name,
                    "arguments": arguments,
                    "isError": response.isError,
                    "response": result,
                }
            )
            if name == "pf_create_demo":
                assert response.isError and result["error"]["code"] == "WRITE_DENIED", result
            else:
                assert not response.isError, result
            if name == "pf_context":
                assert result["result"]["mode"] == "read-only"
                assert result["result"]["native_database_read_only"] is True
    report = {
        "status": "PASS",
        "scope": "Original native read-only session plus rejection at the public bridge write boundary. No native database mutation was attempted.",
        "records": records,
    }
    (output / "acceptance.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(json.dumps({"status": "PASS", "output": str(output)}, ensure_ascii=True))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    asyncio.run(run(args.output))
