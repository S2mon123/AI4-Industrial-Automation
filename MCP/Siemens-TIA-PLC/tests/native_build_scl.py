"""Real packaged MCP SCL build acceptance. Requires licensed local V21, no field I/O.
Usage: set SIEMENS_TIA_V21_ROOT, then python tests/native_build_scl.py --out NEW_FOLDER
"""

import argparse
import asyncio
import hashlib
import json
import os
from pathlib import Path
import sys
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


async def run(out):
    module = Path(__file__).resolve().parents[1]
    if not os.getenv("SIEMENS_TIA_V21_ROOT"):
        raise SystemExit("Set SIEMENS_TIA_V21_ROOT to the installed V21 root")
    out.mkdir(parents=True, exist_ok=False)
    env = dict(os.environ, SIEMENS_PLC_MODE="create")
    env.pop("SIEMENS_PLC_TEST_PROJECT", None)
    records = {"calls": []}
    source = module / "examples/scl-offline/humidity.scl"
    original = hashlib.sha256(source.read_bytes()).hexdigest()
    bad = out / "bad.scl"
    bad.write_text(
        'FUNCTION "BadProof" : Bool\nBEGIN\n #MissingProof := TRUE;\nEND_FUNCTION',
        encoding="utf-8",
    )
    async with stdio_client(
        StdioServerParameters(
            command=sys.executable, args=[str(module / "start_mcp.py")], env=env
        )
    ) as streams:
        async with ClientSession(*streams) as client:
            init = await client.initialize()
            records["version"] = init.serverInfo.version
            records["tool_count"] = len((await client.list_tools()).tools)
            health = await client.call_tool("plc_bridge_health", {})
            assert health.structuredContent["status"] == "API_LOADED", health
            for name, input_file in (("positive", source), ("negative", bad)):
                target = out / name
                response = await client.call_tool(
                    "plc_build_scl_offline",
                    {
                        "sourcePath": str(input_file.resolve()),
                        "outputDirectory": str(target.resolve()),
                    },
                )
                data = response.structuredContent or json.loads(
                    response.content[0].text
                )
                records["calls"].append(
                    dict(case=name, isError=response.isError, result=data)
                )
                (out / "calls.json").write_text(
                    json.dumps(records, ensure_ascii=False, indent=2), encoding="utf-8"
                )
                print(name, "isError", response.isError, flush=True)
                report = json.loads(
                    (target / "report.json").read_text(encoding="utf-8-sig")
                )
                if name == "positive":
                    assert (
                        not response.isError
                        and data["savedReopened"]
                        and data["nativeCompile"]
                    ), data
                    assert (
                        report["softwareCompile"]["errors"] == 0
                        and len(report["generated"]) == 2
                    )
                    assert all(x["sourceMatches"] for x in report["reopen"])
                    assert (
                        report["independentReadbackProcess"]
                        and report["creatorPid"] != report["readerPid"]
                    )
                else:
                    assert response.isError and report["status"] == "failed"
                    assert report["softwareCompile"]["errors"] > 0
                    assert report["softwareCompile"]["status"] == "COMPILE_FAILED"
    assert hashlib.sha256(source.read_bytes()).hexdigest() == original
    records["input_unchanged"] = True
    records["status"] = "PASS"
    (out / "calls.json").write_text(
        json.dumps(records, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(
        "PASS native SCL generated/compiled/saved/reopened and deliberate compiler diagnostic"
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    asyncio.run(run(parser.parse_args().out.resolve()))
