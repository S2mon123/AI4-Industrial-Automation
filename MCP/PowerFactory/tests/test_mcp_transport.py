import asyncio
import os
import sys
from pathlib import Path

import pytest


def test_mcp_stdio_handshake_contracts_and_structured_error(tmp_path):
    pytest.importorskip("mcp")
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client

    script = Path(__file__).resolve().parents[1] / "scripts" / "launch.py"
    config = tmp_path / "config.json"
    config.write_text('{"artifact_root":"runs"}', encoding="utf-8")
    env = os.environ.copy()
    env["PYTHONIOENCODING"] = "utf-8"

    async def run():
        params = StdioServerParameters(
            command=sys.executable, args=[str(script), "mcp", "--config", str(config)], env=env
        )
        async with stdio_client(params) as (read, write), ClientSession(read, write) as session:
            await session.initialize()
            tools = (await session.list_tools()).tools
            assert any(t.name == "pf_run_load_flow" for t in tools)
            response = await session.call_tool("pf_list_projects", {})
            assert response.isError
            assert response.structuredContent["error"]["code"] == "NOT_CONNECTED"
            response = await session.call_tool("pf_health", {"unexpected": True})
            assert response.isError
            assert response.structuredContent["error"]["code"] == "INVALID_ARGUMENT"

    asyncio.run(run())
