"""MCP stdio transport. Parameter contracts and execution are shared with CLI."""

import argparse
import asyncio
import json
import sys

from . import __version__
from .config import Config
from .contracts import TOOLS
from .controller import Controller


async def serve(config):
    import mcp.types as types
    from mcp.server import Server
    from mcp.server.stdio import stdio_server

    server = Server("powerfactory-bridge", version=__version__)
    controller = Controller(config)

    @server.list_tools()
    async def list_tools():
        return [
            types.Tool(
                name=name,
                description=tool.description,
                inputSchema=tool.schema,
                annotations=types.ToolAnnotations(
                    readOnlyHint=tool.read_only,
                    destructiveHint=not tool.read_only,
                    idempotentHint=tool.read_only,
                    openWorldHint=False,
                ),
            )
            for name, tool in TOOLS.items()
        ]

    @server.call_tool(validate_input=False)
    async def call_tool(name, arguments):
        envelope = await asyncio.to_thread(controller.call, name, arguments)
        return types.CallToolResult(
            content=[types.TextContent(type="text", text=json.dumps(envelope, ensure_ascii=False))],
            structuredContent=envelope,
            isError=not envelope["ok"],
        )

    try:
        async with stdio_server() as (read_stream, write_stream):
            await server.run(read_stream, write_stream, server.create_initialization_options())
    finally:
        await asyncio.to_thread(controller.close)


def main(argv=None):
    parser = argparse.ArgumentParser(prog="pfbridge-mcp")
    parser.add_argument("--config")
    args = parser.parse_args(argv)
    try:
        config = Config.load(args.config)
        asyncio.run(serve(config))
    except KeyboardInterrupt:
        return
    except Exception as exc:
        print(f"PowerFactory bridge startup failed: {exc}", file=sys.stderr)
        raise SystemExit(1) from exc


if __name__ == "__main__":
    main()
