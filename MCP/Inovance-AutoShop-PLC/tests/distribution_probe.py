"""Exercise distributed STDIO entry without executing native worker/vendor DLLs."""

import argparse
import asyncio
import hashlib
import json
import os
from pathlib import Path
import shutil
import sys
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


async def run(args):
    module = args.module.resolve()
    if args.out.exists():
        raise SystemExit("Use a new output record")
    workspace = args.out.parent / (args.out.stem + "-workspace")
    workspace.mkdir(parents=True)
    for file in (module / "examples").iterdir():
        if file.is_file():
            shutil.copyfile(file, workspace / file.name)
    snapshot = {
        p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in workspace.iterdir()
    }
    env = dict(os.environ, AUTOSHOP_MCP_WORKSPACE=str(workspace))
    records = {"mode": args.mode, "calls": []}
    async with stdio_client(
        StdioServerParameters(
            command=sys.executable, args=[str(module / "start_mcp.py")], env=env
        )
    ) as streams:
        async with ClientSession(*streams) as client:
            init = await client.initialize()
            records["version"] = init.serverInfo.version
            records["tools"] = len((await client.list_tools()).tools)

            async def call(tool, **parameters):
                response = await client.call_tool(tool, parameters)
                body = response.structuredContent or json.loads(
                    response.content[0].text
                )
                records["calls"].append(dict(tool=tool, result=body))
                return body

            health = await call("autoshop_health")
            assert (
                records["tools"] == 31
                and not health["device_write"]
                and not health["native_compile"]
            )
            if args.mode == "legacy":
                assert (
                    "NATIVE_WORKER_ASSET_MISMATCH" in health["native_compile_code"]
                ), health
                records["status"] = "PASS_REPRODUCED_OLD_DISTRIBUTION_BUG"
            else:
                assert records["version"] == "0.12.1"
                expected = (
                    "NATIVE_BACKEND_SECURITY_REVIEW_REQUIRED"
                    if args.mode == "good"
                    else "NATIVE_WORKER_ASSET_MISMATCH"
                )
                if args.mode == "good":
                    assert health["worker_asset_integrity"] == "VERIFIED", health
                else:
                    assert expected in health["worker_asset_integrity"], health
                jobs = [
                    ("autoshop_compile_h5u_native", dict(folder="builds/" + "a" * 32)),
                    ("autoshop_list_cpu_models", {}),
                    ("autoshop_cpu_ladder_demo", dict(model="H5U")),
                    ("autoshop_synthetic_native_workflow", {}),
                    ("autoshop_author_three_ack_st", dict(folder="builds/" + "a" * 32)),
                    (
                        "autoshop_documented_timer_counter",
                        dict(folder="builds/" + "a" * 32, kind="timer"),
                    ),
                    (
                        "autoshop_build_cpu_ladder",
                        dict(
                            model="H3U",
                            networks=[
                                dict(any_of=["M0"], all_of=[], none_of=[], coil="M10")
                            ],
                        ),
                    ),
                ]
                for tool, parameters in jobs:
                    r = await call(tool, **parameters)
                    assert r["status"] == "ERROR" and expected in r["code"], r
                records["status"] = (
                    "PASS_ASSET_AND_BLOCKED_NATIVE_ENTRY"
                    if args.mode == "good"
                    else "PASS_TAMPER_REJECTED"
                )
            result = await call(
                "autoshop_check_bindings",
                source=dict(file="base.csv", encoding="utf-8"),
                contract="hmi.json",
            )
            assert result["status"] == "PASS"
    after = {
        p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in workspace.iterdir()
    }
    assert after == snapshot, "A rejected native call changed the workspace"
    records["workspace_unchanged"] = True
    records["vendor_worker_executed"] = False
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(
        json.dumps(records, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(args.mode, records["status"], "STDIO EOF=0, CSV PASS, workspace unchanged")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--module", type=Path, default=Path(__file__).resolve().parents[1]
    )
    parser.add_argument(
        "--mode", choices=("good", "legacy", "tampered"), default="good"
    )
    parser.add_argument("--out", type=Path, required=True)
    asyncio.run(run(parser.parse_args()))
