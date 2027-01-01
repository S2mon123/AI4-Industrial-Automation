"""Read-only probe using the official MCP Python client (developer dependency)."""

import json
import sys
from pathlib import Path

import anyio
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


async def main() -> None:
    root = Path(__file__).resolve().parents[1]
    async with stdio_client(
        StdioServerParameters(
            command=sys.executable, args=["-u", str(root / "start_mcp.py")], cwd=str(root.parent)
        )
    ) as streams:
        async with ClientSession(*streams) as session:
            await session.initialize()
            tools = await session.list_tools()
            result = await session.call_tool("rs_plan_text", {"text": "EngiAxis"})
            assert not result.is_error
            value = json.loads(result.content[0].text)
            assert value["ok"] and not value["result"]["validation"]["abb_compiled"]
            print(
                json.dumps(
                    {
                        "status": "PASS",
                        "tool_count": len(tools.tools),
                        "source": "official_mcp_client",
                        "native_run": False,
                    }
                )
            )


if __name__ == "__main__":
    anyio.run(main)
