"""Real MCP client CLI; semantic native failures return nonzero shell exit codes."""

import argparse
import asyncio
import json
import os
from pathlib import Path
import sys
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


async def run(args):
    if args.out.exists():
        raise SystemExit("Choose a NEW output JSON")
    module = Path(__file__).resolve().parent
    tool = (
        "autoshop_synthetic_native_workflow"
        if args.kind == "st"
        else "autoshop_cpu_ladder_demo"
    )
    params = (
        {"fault": "missing_symbol" if args.fault else "none"}
        if args.kind == "st"
        else {"model": args.model, "fault": "invalid_operand" if args.fault else "none"}
    )
    async with stdio_client(
        StdioServerParameters(
            command=sys.executable,
            args=[str(module / "start_mcp.py")],
            env=dict(os.environ),
        )
    ) as streams:
        async with ClientSession(*streams) as client:
            await client.initialize()
            response = await client.call_tool(tool, params)
            data = response.structuredContent or json.loads(response.content[0].text)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("x", encoding="utf-8") as out:
        json.dump(data, out, ensure_ascii=False, indent=2)
    print(json.dumps(data, ensure_ascii=True))
    return 0 if data.get("native_compile") is True else 1


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--kind", choices=("ladder", "st"), default="ladder")
    parser.add_argument(
        "--model", choices=("H5U", "H3U", "H3U-XA", "H2U-XP", "H1U-XP"), default="H5U"
    )
    parser.add_argument("--fault", action="store_true")
    parser.add_argument("--out", required=True, type=Path)
    raise SystemExit(asyncio.run(run(parser.parse_args())))
