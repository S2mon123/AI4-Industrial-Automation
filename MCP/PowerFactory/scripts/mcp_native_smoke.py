"""Test real MCP stdio calls against a licensed native read-only session."""

import argparse
import asyncio
import json
import os
import sys
from pathlib import Path


async def run(output):
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client

    root = Path(__file__).resolve().parents[1]
    output = Path(output).resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    config = output.with_suffix(".config.json")
    config.write_text(
        json.dumps({"artifact_root": str(output.parent / "mcp-artifacts")}), encoding="utf-8"
    )
    environment = os.environ.copy()
    environment["PYTHONIOENCODING"] = "utf-8"
    params = StdioServerParameters(
        command=sys.executable,
        args=[str(root / "scripts" / "launch.py"), "mcp", "--config", str(config)],
        env=environment,
    )
    checks = []
    async with stdio_client(params) as (read, write), ClientSession(read, write) as session:
        initialized = await session.initialize()
        checks.append(
            {"check": "initialize", "status": "PASS", "protocol": initialized.protocolVersion}
        )
        names = [tool.name for tool in (await session.list_tools()).tools]
        checks.append({"check": "tool_discovery", "status": "PASS", "tools": names})
        for name in ["pf_health", "pf_connect", "pf_context", "pf_list_projects", "pf_disconnect"]:
            response = await session.call_tool(name, {})
            checks.append(
                {
                    "check": name,
                    "status": "FAIL" if response.isError else "PASS",
                    "response": response.structuredContent,
                }
            )
            if response.isError:
                break
    output.write_text(
        json.dumps(
            {"evidence": "real-mcp-and-native-api", "checks": checks}, ensure_ascii=False, indent=2
        ),
        encoding="utf-8",
    )
    print(
        json.dumps({"output": str(output), "checks": [(c["check"], c["status"]) for c in checks]})
    )
    return int(any(c["status"] == "FAIL" for c in checks))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", default="runs/mcp-native-smoke.json")
    args = parser.parse_args()
    raise SystemExit(asyncio.run(run(args.output)))
