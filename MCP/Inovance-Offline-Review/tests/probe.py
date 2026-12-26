"""Real STDIO offline acceptance; no engineering software required."""

import argparse
import asyncio
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import sys
import tempfile
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


async def run(output):
    module = Path(__file__).resolve().parents[1]
    results = {"calls": []}
    with tempfile.TemporaryDirectory(prefix="离线 中文 ") as t:
        workspace = Path(t) / "workspace with spaces"
        shutil.copytree(module / "examples", workspace)
        before = {
            p.name: hashlib.sha256(p.read_bytes()).hexdigest()
            for p in workspace.iterdir()
            if p.is_file()
        }
        env = dict(
            os.environ,
            INOVANCE_OFFLINE_WORKSPACE=str(workspace),
            AUTOSHOP_ROOT=str(workspace / "absent software"),
        )
        env["AUTOSHOP_NATIVE_WORKER"] = "must-be-irrelevant"
        async with stdio_client(
            StdioServerParameters(
                command=sys.executable,
                args=[str(module / "start_mcp.py")],
                cwd=t,
                env=env,
            )
        ) as streams:
            async with ClientSession(*streams) as client:
                init = await client.initialize()
                tools = (await client.list_tools()).tools
                assert [
                    t.model_dump(mode="json", by_alias=True, exclude_none=True)
                    for t in tools
                ] == json.loads((module / "tools.json").read_bytes())
                names = {tool.name for tool in tools}
                assert len(names) == 7 and init.serverInfo.version == "0.1.0"
                results.update(version=init.serverInfo.version, tools=sorted(names))

                async def call(name, **args):
                    r = await client.call_tool(name, args)
                    if r.structuredContent is not None:
                        d = r.structuredContent
                    else:
                        try:
                            d = json.loads(r.content[0].text)
                        except ValueError:
                            assert r.isError
                            d = dict(
                                status="ERROR",
                                code="SDK_VALIDATION",
                                message=r.content[0].text,
                            )
                    results["calls"].append(
                        dict(tool=name, isError=r.isError, result=d)
                    )
                    return r, d

                r, h = await call("inovance_offline_health")
                assert (
                    not r.isError
                    and h["status"] == "READY"
                    and not h["software_required"]
                    and not h["device_write"]
                    and h["native_tools"] == 0
                )
                entry = json.loads((module / "catalog-entry.json").read_bytes())
                for prompt in entry["prompts"]:
                    assert set(re.findall(r"\binovance_[a-z_]+", prompt)) <= names
                workflows = json.loads(
                    (module / "examples/workflows.json").read_bytes()
                )
                for flow in workflows:
                    for step in flow["steps"]:
                        r, d = await call(step["tool"], **step["arguments"])
                        if "expected_status" in step:
                            assert d["status"] == step["expected_status"], d
                            assert r.isError == (d["status"] == "FAIL")
                        if step["tool"] == "inovance_normalize_export":
                            assert (
                                d["total"] == 1 and d["variables"][0]["source_row"] == 2
                            )
                        if step["tool"] == "inovance_compare_snapshots":
                            assert len(d["changes"]) == 2 and {
                                x["action"] for x in d["changes"]
                            } == {"changed", "added"}
                        if step["tool"] == "inovance_generate_report":
                            for filename, sha in d["sha256"].items():
                                assert (
                                    hashlib.sha256(
                                        (
                                            workspace / d["directory"] / filename
                                        ).read_bytes()
                                    ).hexdigest()
                                    == sha
                                )
                            report = json.loads(
                                (
                                    workspace / d["directory"] / "review.json"
                                ).read_bytes()
                            )
                            assert any(
                                x["code"] == "TYPE_MISMATCH"
                                for x in report["bindings"]["issues"]
                            )
                _, d = await call("inovance_validate_contract", contract="hmi.json")
                assert d["status"] == "PASS"
                _, d = await call(
                    "inovance_batch_review",
                    jobs=[
                        dict(candidate=dict(file="base.csv"), contract="hmi.json"),
                        dict(candidate=dict(file="missing.csv")),
                    ],
                )
                assert [x["status"] for x in d["results"]] == ["PASS", "ERROR"]
                for path in (
                    "../escape.csv",
                    "C:/outside.csv",
                    "//host/share.csv",
                    "file.csv:stream",
                ):
                    r, d = await call(
                        "inovance_normalize_export", source=dict(file=path)
                    )
                    assert r.isError and d["status"] == "ERROR"
                r, d = await call(
                    "inovance_normalize_export",
                    source=dict(file="base.csv"),
                    unexpected=True,
                )
                assert r.isError and d["code"] in (
                    "INVALID_ARGUMENTS",
                    "SDK_VALIDATION",
                )
                r, d = await call("autoshop_compile_h5u_native", folder="unused")
                assert r.isError and d["code"] in ("UNKNOWN_TOOL", "SDK_VALIDATION")
                r, d = await call(
                    "inovance_normalize_export", source=dict(file="base.csv"), limit=501
                )
                assert r.isError
                duplicate = json.loads((workspace / "hmi.json").read_bytes())
                duplicate["bindings"] *= 2
                (workspace / "duplicate.json").write_text(
                    json.dumps(duplicate), encoding="utf-8"
                )
                r, d = await call(
                    "inovance_validate_contract", contract="duplicate.json"
                )
                assert r.isError and d["duplicate_ids"] == ["InoTouchPad.Lamp"]
                unknown = "scope,symbol,type,namespace,access\nglobal,DemoReady,BOOL,symbolic,unknown\n"
                (workspace / "unknown.csv").write_text(unknown, encoding="utf8")
                r, d = await call(
                    "inovance_check_bindings",
                    source=dict(file="unknown.csv"),
                    contract="hmi.json",
                )
                assert not r.isError and d["status"] == "UNKNOWN"
                r, d = await call(
                    "inovance_generate_report",
                    job=dict(candidate=dict(file="base.csv"), contract="hmi.json"),
                )
                assert not r.isError and d["status"] == "PASS"
        after = {
            p.name: hashlib.sha256(p.read_bytes()).hexdigest()
            for p in workspace.iterdir()
            if p.is_file() and p.name in before
        }
        assert after == before
        results.update(
            status="PASS",
            input_unchanged=True,
            missing_software="PASS",
            prompt_workflows="PASS",
            protocol_stdout_json_only=True,
            eof="PASS",
        )
    if output:
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(
            json.dumps(results, ensure_ascii=False, indent=2) + "\n", encoding="utf8"
        )
    print(
        "PASS 7 real MCP tools, both catalogue workflows, true findings, reports, guards, input hashes, missing software and EOF"
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path)
    asyncio.run(run(p.parse_args().out))
