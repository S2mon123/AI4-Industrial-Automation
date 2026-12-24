"""Opt-in native MCP checks on the synthetic SCL builder's isolated fixture only.
Build tests/native/SyntheticSession.csproj into runtime/fixture first.
Set SIEMENS_TIA_V21_ROOT; pass --out NEW directory and --fixture generated report.json.
This checks real export/compile paths; no PLC networking or GUI automation.
"""

import argparse
import asyncio
import hashlib
import json
import os
from pathlib import Path
import re
import sys
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


async def run(args):
    root = Path(__file__).resolve().parents[1]
    args.out.mkdir(parents=True, exist_ok=False)
    fixture = json.loads(args.fixture.read_text(encoding="utf-8-sig"))
    assert fixture["status"] == "saved" and len(fixture["reopen"]) == 2
    project = Path(fixture["project"])
    assert project.name == "SclOffline.ap21"
    records = {
        "fixture_reused": True,
        "scope": "Synthetic S7-1214C V4.2 / V21 only",
        "calls": [],
    }
    env = dict(
        os.environ, SIEMENS_PLC_MODE="write", SIEMENS_PLC_TEST_PROJECT=str(project)
    )
    host = await asyncio.create_subprocess_exec(
        str(root / "runtime/fixture/SyntheticSession.exe"),
        str(project),
        stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    stdout = []
    errors = []

    async def wait_line(token):
        async with asyncio.timeout(180):
            while True:
                line = await host.stdout.readline()
                if not line:
                    errors.append(await host.stderr.read())
                    raise RuntimeError(errors[-1].decode(errors="replace"))
                stdout.append(line.decode(errors="replace"))
                if line.strip() == token.encode():
                    return

    async def save():
        (args.out / "calls.json").write_text(
            json.dumps(records, ensure_ascii=False, indent=2), encoding="utf-8"
        )

    try:
        await wait_line("READY")
        async with stdio_client(
            StdioServerParameters(
                command=sys.executable, args=[str(root / "start_mcp.py")], env=env
            )
        ) as streams:
            async with ClientSession(*streams) as client:
                await client.initialize()

                async def call(name, **params):
                    response = await client.call_tool(name, params)
                    body = response.structuredContent or json.loads(
                        response.content[0].text
                    )
                    records["calls"].append(
                        dict(tool=name, isError=response.isError, result=body)
                    )
                    await save()
                    return response.isError, body

                failed, report = await call("plc_compile_report")
                assert not failed and report["errors"] == 0, report
                failed, export = await call(
                    "plc_export_source_bundle",
                    blockPath="HumidityCall",
                    outputDirectory=str(args.out / "dependency source 中文"),
                    withDependencies=True,
                )
                assert not failed and export["diskVerified"], export
                file = Path(export["file"])
                text = file.read_text(encoding="utf-8-sig")
                assert all(
                    re.search(r'\bFUNCTION\s+"?' + name + r'"?\s*:', text, re.I)
                    for name in ("HumidityCall", "HumidityDemand")
                ), text
                assert hashlib.sha256(file.read_bytes()).hexdigest() == export["sha256"]
                failed, single = await call(
                    "plc_export_source_bundle",
                    blockPath="HumidityCall",
                    outputDirectory=str(args.out / "single source"),
                    withDependencies=False,
                )
                assert not failed and single["diskVerified"]
                single_text = Path(single["file"]).read_text(encoding="utf-8-sig")
                assert not re.search(
                    r'\bFUNCTION\s+"?HumidityDemand"?\s*:', single_text, re.I
                )
                assert single["sha256"] != export["sha256"]
                failed, rejected = await call(
                    "plc_export_source_bundle",
                    blockPath="HumidityCall",
                    outputDirectory=str(file.parent),
                    withDependencies=True,
                )
                assert failed and rejected["status"] == "NATIVE_ERROR"
                records["dependency_definitions_verified"] = [
                    "HumidityCall",
                    "HumidityDemand",
                ]
                wrong_language = args.out / "wrong language"
                failed, rejected = await call(
                    "plc_export_source_bundle",
                    blockPath="Main",
                    outputDirectory=str(wrong_language),
                )
                assert (
                    failed
                    and rejected["status"] == "NATIVE_ERROR"
                    and not wrong_language.exists()
                )
                host.stdin.write(b"invalidate\n")
                await host.stdin.drain()
                await wait_line("INVALID_READY")
                failed, report = await call("plc_compile_report")
                assert failed and report["status"] == "COMPILE_FAILED", report
                report = report["compilation"]
                assert report["errors"] > 0 and not report["truncated"]
                assert any(
                    m["state"] == "Error" and m["path"] for m in report["messages"]
                ), report
                assert all(
                    set(("parent", "depth", "index", "path")) <= m.keys()
                    for m in report["messages"]
                )
                for name, params in [
                    ("plc_compile", {}),
                    ("plc_compile_block", {"blockPath": "BadCompile"}),
                ]:
                    failed, report = await call(name, **params)
                    assert failed and report["status"] == "COMPILE_FAILED", report
                    assert "MissingProof" in report["compilation"]["diagnostics"], (
                        report
                    )
        # A real entry-point rejection, before any project write is attempted.
        env["SIEMENS_PLC_MODE"] = "read"
        async with stdio_client(
            StdioServerParameters(
                command=sys.executable, args=[str(root / "start_mcp.py")], env=env
            )
        ) as streams:
            async with ClientSession(*streams) as client:
                await client.initialize()
                reply = await client.call_tool("plc_compile_report", {})
                assert (
                    reply.isError
                    and reply.structuredContent["status"] == "ACCESS_DENIED"
                )
                records["read_mode_rejection"] = "PASS"
        records["status"] = "PASS"
        await save()
    finally:
        if host.returncode is None:
            try:
                host.stdin.write(b"close\n")
                await host.stdin.drain()
            except (BrokenPipeError, ConnectionResetError):
                pass
            await asyncio.wait_for(host.wait(), 90)
        (args.out / "fixture.stdout").write_text("".join(stdout), encoding="utf-8")
        (args.out / "fixture.stderr").write_bytes(
            b"".join(errors) + await host.stderr.read()
        )
        if records.get("status") == "PASS":
            assert host.returncode == 0
    print(
        "PASS native structured diagnostics, real compile failures, dependency export and mode guard"
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--fixture", type=Path, required=True)
    asyncio.run(run(p.parse_args()))
