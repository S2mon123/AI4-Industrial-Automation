"""Opt-in true STDIO rejection checks. No project is created for invalid input.
Set SIEMENS_TIA_V21_ROOT. Results stay in a new --out directory.
"""

import argparse
import asyncio
import json
import os
from pathlib import Path
import sys
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


async def run(out):
    out.mkdir(parents=True, exist_ok=False)
    module = Path(__file__).resolve().parents[1]
    inputs = out / "inputs"
    inputs.mkdir()
    for name, data in (
        ("empty.scl", b" \n"),
        ("binary.scl", b"\xff\xfe\x00"),
        ("wrong.txt", b"FUNCTION"),
        ("huge.scl", b" " * (1024 * 1024 + 1)),
    ):
        (inputs / name).write_bytes(data)
    fixture = module / "examples/scl-offline/humidity.scl"
    existing = out / "existing output"
    existing.mkdir()
    (existing / "sentinel").write_bytes(b"keep original")
    cases = [
        ("relative", "relative.scl", out / "relative"),
        ("drive_relative_source", "C:relative.scl", out / "drive relative"),
        ("root_relative_source", "\\relative.scl", out / "root relative"),
        ("missing", str(inputs / "missing.scl"), out / "missing"),
        ("wrong", str(inputs / "wrong.txt"), out / "wrong"),
        ("empty", str(inputs / "empty.scl"), out / "empty"),
        ("binary", str(inputs / "binary.scl"), out / "binary"),
        ("huge", str(inputs / "huge.scl"), out / "huge"),
        ("existing", str(fixture), existing),
    ]
    records = []
    env = dict(os.environ, SIEMENS_PLC_MODE="create")
    async with stdio_client(
        StdioServerParameters(
            command=sys.executable, args=[str(module / "start_mcp.py")], env=env
        )
    ) as streams:
        async with ClientSession(*streams) as client:
            await client.initialize()
            for case, source, target in cases:
                response = await client.call_tool(
                    "plc_build_scl_offline",
                    {"sourcePath": source, "outputDirectory": str(target)},
                )
                record = dict(
                    case=case,
                    isError=response.isError,
                    result=response.structuredContent,
                )
                records.append(record)
                (out / "calls.json").write_text(
                    json.dumps(records, ensure_ascii=False, indent=2), encoding="utf-8"
                )
                assert (
                    response.isError
                    and response.structuredContent["status"] == "NATIVE_ERROR"
                ), record
                detail = response.structuredContent.get("detail", "")
                assert "Another offline SCL job" not in detail, (
                    "Wait for the existing SCL job; busy is not input-validation evidence"
                )
                expected = (
                    "absolute local-drive"
                    if "relative" in case
                    else "Expected a nonempty"
                    if case in ("missing", "wrong", "huge")
                    else "Source is empty"
                    if case == "empty"
                    else "Unicode"
                    if case == "binary"
                    else "Use a new output directory"
                )
                assert expected in detail, record
                if case != "existing":
                    assert not target.exists(), record
                else:
                    assert {p.name for p in existing.iterdir()} == {"sentinel"}
                    assert (existing / "sentinel").read_bytes() == b"keep original"
    # Drive-relative/root-relative output names must be rejected, not resolved against the service cwd.
    async with stdio_client(
        StdioServerParameters(
            command=sys.executable, args=[str(module / "start_mcp.py")], env=env
        )
    ) as streams:
        async with ClientSession(*streams) as client:
            await client.initialize()
            for case, target in (
                ("drive_relative_output", "C:ambiguous"),
                ("root_relative_output", "\\ambiguous"),
            ):
                response = await client.call_tool(
                    "plc_build_scl_offline",
                    {"sourcePath": str(fixture), "outputDirectory": target},
                )
                assert (
                    response.isError
                    and response.structuredContent["status"] == "NATIVE_ERROR"
                )
                assert (
                    "absolute local-drive output directory"
                    in response.structuredContent.get("detail", "")
                )
                records.append(
                    dict(case=case, isError=True, result=response.structuredContent)
                )
    env["SIEMENS_PLC_MODE"] = "read"
    async with stdio_client(
        StdioServerParameters(
            command=sys.executable, args=[str(module / "start_mcp.py")], env=env
        )
    ) as streams:
        async with ClientSession(*streams) as client:
            await client.initialize()
            response = await client.call_tool(
                "plc_build_scl_offline",
                {
                    "sourcePath": str(fixture),
                    "outputDirectory": str(out / "read denied"),
                },
            )
            assert (
                response.isError
                and response.structuredContent["status"] == "ACCESS_DENIED"
            )
            assert not (out / "read denied").exists()
            records.append(
                dict(case="read_mode", isError=True, result=response.structuredContent)
            )
    (out / "calls.json").write_text(
        json.dumps(records, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print("PASS 12 real MCP invalid-input/mode rejections; output sentinel unchanged")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", required=True, type=Path)
    asyncio.run(run(parser.parse_args().out.resolve()))
