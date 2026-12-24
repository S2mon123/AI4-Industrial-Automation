"""Opt-in real STDIO + locally licensed vendor integration test. No network/device I/O.
Usage: python tests/native_smoke.py --out <new evidence JSON>; AUTOSHOP_ROOT required.
The workspace is newly created alongside --out. No shipped engineering fixture is used.
"""

import argparse
import asyncio
import json
import os
import sys
from pathlib import Path
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


async def run(out):
    if not os.getenv("AUTOSHOP_ROOT"):
        raise SystemExit("AUTOSHOP_ROOT required: see docs/COMPATIBILITY.zh-CN.md")
    if out.exists():
        raise SystemExit("Choose a NEW evidence path")
    out.parent.mkdir(parents=True, exist_ok=True)
    workspace = out.parent / (out.stem + "-workspace")
    workspace.mkdir()
    module = Path(__file__).resolve().parents[1]
    env = dict(os.environ, AUTOSHOP_MCP_WORKSPACE=str(workspace.resolve()))
    results = {}
    async with stdio_client(
        StdioServerParameters(
            command=sys.executable, args=[str(module / "start_mcp.py")], env=env
        )
    ) as streams:
        async with ClientSession(*streams) as client:
            init = await client.initialize()
            results["server_version"] = init.serverInfo.version
            results["tool_count"] = len((await client.list_tools()).tools)
            assert results["tool_count"] == 31
            health = await client.call_tool("autoshop_health", {})
            status = health.structuredContent or json.loads(health.content[0].text)
            if not status.get("native_compile"):
                out.write_text(
                    json.dumps(dict(status="BLOCKED", health=status), indent=2) + "\n",
                    encoding="utf-8",
                )
                print(
                    "BLOCKED: native backend is unavailable; no native test executed",
                    file=sys.stderr,
                )
                raise SystemExit(2)

            async def call(name, **kw):
                response = await client.call_tool(name, kw)
                body = response.structuredContent or json.loads(
                    response.content[0].text
                )
                results[name + ":" + str(len(results))] = body
                # Always preserve the failing stage before assertions terminate the run.
                raw = json.dumps(results, ensure_ascii=False, indent=2)
                for absolute, token in (
                    (str(workspace.resolve()), "<workspace>"),
                    (os.environ["AUTOSHOP_ROOT"], "<autoshop>"),
                ):
                    raw = raw.replace(absolute.replace("\\", "\\\\"), token).replace(
                        absolute, token
                    )
                out.write_text(raw + "\n", encoding="utf-8")
                print(
                    name,
                    kw.get("model", kw.get("fault", "")),
                    body.get("status"),
                    flush=True,
                )
                return body

            catalog = await call("autoshop_list_cpu_models")
            assert catalog["count"] >= 5 and all(
                x["status"] == "CATALOG_ONLY_NOT_NATIVE_SUPPORT"
                for x in catalog["models"]
            )
            for model in ("H5U", "H3U", "H3U-XA", "H2U-XP", "H1U-XP"):
                r = await call("autoshop_cpu_ladder_demo", model=model)
                assert (
                    r["status"] == "CPU_DEMO_NATIVE_VERIFIED"
                    and r["readback_matches"]
                    and r["output_stable"]
                ), r
            networks = [
                dict(
                    any_of=["M20", "M21"], all_of=["M22"], none_of=["M23"], coil="M30"
                ),
                dict(any_of=["M30"], all_of=[], none_of=["M24"], coil="M31"),
            ]
            for model in ("H5U", "H3U"):
                r = await call(
                    "autoshop_build_cpu_ladder", model=model, networks=networks
                )
                assert r["native_compile"] and r["network_count"] == 2, r
            r = await call(
                "autoshop_cpu_ladder_demo", model="H3U", fault="invalid_operand"
            )
            assert (
                r["status"] == "NATIVE_WRITE_REJECTED" and "符号未定义" in r["error"]
            ), r
            r = await call("autoshop_synthetic_native_workflow", fault="missing_symbol")
            assert (
                r["status"] == "NATIVE_COMPILE_FAILED"
                and r["error_count"] > 0
                and r["exit_code"] != 0
            ), r
            r = await call("autoshop_synthetic_native_workflow")
            assert (
                r["status"] == "NATIVE_COMPILED"
                and r["readback_exact"]
                and r["main_call_verified"]
            ), r
    print(
        "PASS: five CPU LD, custom networks, native rejection, H5U ST failure/recovery; no runtime proof"
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", required=True, type=Path)
    asyncio.run(run(parser.parse_args().out.resolve()))
