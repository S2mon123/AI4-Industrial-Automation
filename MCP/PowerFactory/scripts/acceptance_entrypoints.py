"""Acceptance through public MCP and CLI processes, with no direct core/native imports."""

import argparse
import asyncio
import hashlib
import json
import os
import queue
import subprocess
import sys
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path


class WorkflowBlocked(RuntimeError):
    pass


class Trace:
    def __init__(self, directory):
        self.directory = directory
        directory.mkdir(parents=True)
        self.steps = []
        self.sequence = 0

    def event(self, kind, value):
        with (self.directory / "protocol.jsonl").open("a", encoding="utf-8") as stream:
            stream.write(
                json.dumps(
                    {"utc": datetime.now(timezone.utc).isoformat(), "kind": kind, **value},
                    ensure_ascii=False,
                    allow_nan=False,
                )
                + "\n"
            )

    def step(self, name, status, evidence, detail=None):
        self.steps.append({"name": name, "status": status, "evidence": evidence, "detail": detail})
        self.save()
        print(json.dumps({"case": self.directory.name, "step": name, "status": status}), flush=True)

    def save(self):
        status = (
            "FAIL"
            if any(s["status"] == "FAIL" for s in self.steps)
            else "BLOCKED"
            if any(s["status"] == "BLOCKED" for s in self.steps)
            else "PASS"
        )
        (self.directory / "acceptance.json").write_text(
            json.dumps({"status": status, "steps": self.steps}, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )


class CLIChannel:
    def __init__(self, python, module, config, trace, installed=False):
        self.python, self.module, self.config, self.trace = python, module, config, trace
        self.argv = [
            python,
            "-u",
            *(["-m", "powerfactory_bridge.cli"] if installed else [str(module / "cli.py")]),
            "--config",
            str(config),
            "session",
        ]

    async def __aenter__(self):
        self.stderr = (self.trace.directory / "server-stderr.txt").open("w", encoding="utf-8")
        self.process = subprocess.Popen(
            self.argv,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=self.stderr,
            text=True,
            encoding="utf-8",
            env={**os.environ, "PYTHONIOENCODING": "utf-8", "PYTHONUTF8": "1"},
            cwd=self.module,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        self.responses = queue.Queue()

        def reader():
            for line in self.process.stdout:
                try:
                    self.responses.put(json.loads(line))
                except ValueError:
                    self.responses.put({"transport_error": "Invalid JSON on CLI stdout"})
            self.responses.put(None)

        threading.Thread(target=reader, daemon=True).start()
        self.trace.step(
            "public_cli_process",
            "PASS",
            "transport",
            {
                "argv": self.argv,
                "pid": self.process.pid,
            },
        )
        return self

    async def call(self, name, arguments):
        self.trace.sequence += 1
        request = {"id": self.trace.sequence, "tool": name, "arguments": arguments}
        self.trace.event("request", request)
        self.process.stdin.write(json.dumps(request, ensure_ascii=True) + "\n")
        self.process.stdin.flush()
        response = await asyncio.to_thread(self.responses.get, True, 150)
        if response is None or response.get("id") != request["id"]:
            raise RuntimeError("Public CLI transport closed or returned an invalid response")
        self.trace.event("response", response)
        return response

    async def __aexit__(self, *args):
        if self.process.poll() is None:
            self.process.stdin.close()
            try:
                await asyncio.to_thread(self.process.wait, 15)
            except subprocess.TimeoutExpired:
                self.process.terminate()
                await asyncio.to_thread(self.process.wait, 10)
        self.stderr.close()


class MCPChannel:
    def __init__(self, python, module, config, trace, installed=False):
        self.python, self.module, self.config, self.trace = python, module, config, trace
        self.server_args = [
            "-u",
            *(
                ["-m", "powerfactory_bridge.mcp_server"]
                if installed
                else [str(module / "start_mcp.py")]
            ),
            "--config",
            str(config),
        ]

    async def __aenter__(self):
        from contextlib import AsyncExitStack

        from mcp import ClientSession, StdioServerParameters
        from mcp.client.stdio import stdio_client

        self.stack = AsyncExitStack()
        self.stderr = self.stack.enter_context(
            (self.trace.directory / "server-stderr.txt").open("w", encoding="utf-8")
        )
        params = StdioServerParameters(
            command=self.python,
            args=self.server_args,
            cwd=str(self.module),
            env={**os.environ, "PYTHONIOENCODING": "utf-8", "PYTHONUTF8": "1"},
        )
        read, write = await self.stack.enter_async_context(stdio_client(params, errlog=self.stderr))
        self.session = await self.stack.enter_async_context(ClientSession(read, write))
        initialized = await self.session.initialize()
        self.trace.step(
            "mcp_initialize",
            "PASS",
            "transport",
            {
                "protocol": initialized.protocolVersion,
                "server": initialized.serverInfo.model_dump(mode="json"),
            },
        )
        tools = await self.session.list_tools()
        self.trace.event("tools_list", {"tools": [t.model_dump(mode="json") for t in tools.tools]})
        assert any(t.name == "pf_create_demo" for t in tools.tools)
        self.trace.step("mcp_tools_list", "PASS", "transport", {"tool_count": len(tools.tools)})
        return self

    async def call(self, name, arguments):
        self.trace.sequence += 1
        self.trace.event(
            "request", {"id": self.trace.sequence, "tool": name, "arguments": arguments}
        )
        response = await self.session.call_tool(name, arguments)
        envelope = response.structuredContent
        if envelope is None:
            envelope = json.loads(next(c.text for c in response.content if c.type == "text"))
        if response.isError == bool(envelope.get("ok")):
            raise RuntimeError("MCP isError and bridge envelope disagree")
        self.trace.event(
            "response", {"id": self.trace.sequence, "isError": response.isError, **envelope}
        )
        return envelope

    async def __aexit__(self, *args):
        await self.stack.aclose()


def file_hash(path):
    value = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            value.update(chunk)
    return value.hexdigest()


async def workflow(channel, trace, scenario, install, artifact_root):
    async def call(label, tool, expected_error=None, optional=False, **arguments):
        response = await channel.call(tool, arguments)
        if expected_error:
            if response.get("ok") or response.get("error", {}).get("code") != expected_error:
                trace.step(label, "FAIL", "public-entry", response)
                raise RuntimeError("Expected error was not returned")
            trace.step(label, "PASS", "bridge-policy", response["error"])
            return response
        if not response.get("ok"):
            error = response.get("error", {})
            blocked = error.get("code") in {
                "LICENSE_ERROR",
                "DATABASE_BUSY",
                "WORKSPACE_BUSY",
                "DIAGRAM_EXPORT_BLOCKED",
                "INSTALLATION_NOT_FOUND",
                "INSTALLATION_AMBIGUOUS",
                "PYTHON_ABI_MISMATCH",
                "PLATFORM_UNSUPPORTED",
                "NATIVE_IMPORT_ERROR",
                "SDK_FILE_UNREADABLE",
                "IMPORT_SOURCE_ERROR",
                "TEMPORARY_DIRECTORY_UNAVAILABLE",
                "VERSION_UNSUPPORTED",
            }
            trace.step(label, "BLOCKED" if blocked else "FAIL", "public-entry", error)
            if optional:
                return None
            if blocked:
                raise WorkflowBlocked(json.dumps(error))
            raise RuntimeError(json.dumps(error))
        trace.step(
            label,
            "PASS",
            "environment" if tool == "pf_health" else "native-through-public-entry",
            response["result"],
        )
        return response["result"]

    health = await call("health", "pf_health")
    assert health["bridge_version"] == "0.2.0", health
    await call("connect", "pf_connect")
    await call("context_and_licence_modules", "pf_context")
    if scenario == "synthetic":
        model = await call(
            "create_synthetic_model", "pf_create_demo", name="Entry Synthetic", confirm=True
        )
        source_project = model["project"]["path"]
        case_name = "Base Case"
    else:
        source = install / "localisation/en-GB/tutorials/Base/LoadFlow.pfd"
        try:
            original_hash = file_hash(source)
        except OSError as exc:
            raise WorkflowBlocked("Original tutorial file is unavailable or unreadable") from exc
        imported = await call(
            "import_vendor_pfd_copy",
            "pf_import_project",
            file_path=str(source),
            folder_name="Entry Tutorial",
            confirm=True,
        )
        source_project = imported["projects"][0]["path"]
        await call("activate_imported_project", "pf_activate_project", project=source_project)
        cases = await call("read_study_cases", "pf_list_study_cases")
        case_name = cases["items"][0]["name"]
        await call(
            "activate_study_case", "pf_activate_study_case", study_case=cases["items"][0]["path"]
        )
        await call("prepare_native_loadflow", "pf_prepare_load_flow", confirm=True)
    await call("read_projects", "pf_list_projects")
    await call("read_topology", "pf_topology", limit=1000)
    await call(
        "read_vendor_type_library", "pf_list_types", class_name="TypLne", scope="vendor", limit=5
    )
    loads = await call("read_device_objects", "pf_list_objects", class_name="ElmLod", limit=1000)
    load = loads["items"][0]
    before = await call(
        "read_device_parameters_and_units",
        "pf_get_attributes",
        object_path=load["path"],
        attributes=["plini", "qlini"],
    )
    initial_p = before["attributes"]["plini"]["value"]
    assert before["attributes"]["plini"]["unit"] == "MW"
    baseline_run = await call("native_loadflow", "pf_run_load_flow")
    baseline_results = await call(
        "read_voltages_and_line_power", "pf_read_results", run_id=baseline_run["run_id"], limit=1000
    )
    if scenario == "vendor":
        for class_name, fields in [
            ("ElmTr2", ["typ_id", "bushv", "buslv", "m:P:bushv", "m:Q:bushv"]),
            ("ElmSym", ["typ_id", "bus1", "pgini", "qgini", "m:P:bus1", "m:Q:bus1"]),
        ]:
            devices = await call(
                "query_" + class_name, "pf_list_objects", class_name=class_name, limit=1000
            )
            assert devices["items"], devices
            await call(
                "read_parameters_units_and_results_" + class_name,
                "pf_get_attributes",
                object_path=devices["items"][0]["path"],
                attributes=fields,
            )
    report = await call(
        "native_elmres_comres_export",
        "pf_native_report",
        run_id=baseline_run["run_id"],
        confirm=True,
    )
    assert report["comparison"]["status"] == "PASS", report
    trace.step(
        "independent_extraction_crosscheck",
        "PASS",
        "native-through-public-entry",
        {
            "measurements": len(report["comparison"]["checks"]),
            "tolerance": report["comparison"]["absolute_tolerance"],
            "basis": "Same original solver run, separate direct-attribute and original ElmRes/ComRes extraction paths",
        },
    )
    exported = await call("export_result_files", "pf_export_results", run_id=baseline_run["run_id"])
    assert all(Path(p).is_file() for p in exported["files"])
    copy = await call(
        "copy_project",
        "pf_copy_project",
        source_project=source_project,
        name="Entry Editable Copy",
        confirm=True,
    )
    project_path = copy["project"]["path"]
    copy_loads = await call(
        "read_copied_devices", "pf_list_objects", class_name="ElmLod", limit=1000
    )
    copied_load = next(o for o in copy_loads["items"] if o["name"] == load["name"])
    target_p = initial_p + 0.2
    await call(
        "edit_copy",
        "pf_set_attributes",
        object_path=copied_load["path"],
        attributes={"plini": target_p},
        confirm=True,
    )
    await call(
        "stale_results_rejected",
        "pf_read_results",
        expected_error="STALE_RESULTS",
        run_id=baseline_run["run_id"],
    )
    await call("save_copy", "pf_save_project", confirm=True)
    await call("disconnect_before_reopen", "pf_disconnect")
    await call("fresh_native_session", "pf_connect")
    await call("reopen_project", "pf_activate_project", project=project_path)
    await call("reopen_study_case", "pf_activate_study_case", study_case=case_name)
    observed = await call(
        "read_saved_value",
        "pf_get_attributes",
        object_path=copied_load["path"],
        attributes=["plini"],
    )
    assert abs(observed["attributes"]["plini"]["value"] - target_p) <= 1e-5, (target_p, observed)
    trace.step(
        "saved_value_persisted",
        "PASS",
        "native-through-public-entry",
        {
            "requested_mw": target_p,
            "observed_mw": observed["attributes"]["plini"]["value"],
            "absolute_tolerance_mw": 1e-5,
        },
    )
    run = await call("reopened_native_loadflow", "pf_run_load_flow")
    results = await call("reopened_results", "pf_read_results", run_id=run["run_id"], limit=1000)
    assert results["counts"] == baseline_results["counts"]
    if scenario == "synthetic":
        base_p = results["groups"]["ElmLne"][0]["attributes"]["m:P:bus1"]["value"]
        bess = await call(
            "add_static_bess_injection",
            "pf_bess_case",
            name="Entry BESS",
            active_power_mw=0.25,
            confirm=True,
        )
        discharge_run = await call("discharge_loadflow", "pf_run_load_flow")
        discharge = await call(
            "discharge_results", "pf_read_results", run_id=discharge_run["run_id"]
        )
        discharge_p = discharge["groups"]["ElmLne"][0]["attributes"]["m:P:bus1"]["value"]
        await call(
            "set_charging_injection",
            "pf_set_attributes",
            object_path=bess["object"]["path"],
            attributes={"pgini": -0.25},
            confirm=True,
        )
        charge_run = await call("charge_loadflow", "pf_run_load_flow")
        charge = await call("charge_results", "pf_read_results", run_id=charge_run["run_id"])
        charge_p = charge["groups"]["ElmLne"][0]["attributes"]["m:P:bus1"]["value"]
        assert discharge_p < base_p < charge_p
        trace.step(
            "static_charge_discharge_response",
            "PASS",
            "native-through-public-entry",
            {
                "baseline_mw": base_p,
                "discharging_mw": discharge_p,
                "charging_mw": charge_p,
                "scope": "Static injection only. No SOC or dynamic controller validation.",
            },
        )
        diagram = await call(
            "create_native_diagram_container",
            "pf_create_diagram",
            name="Entry Diagram",
            confirm=True,
        )
        terminal = (await call("read_terminals", "pf_list_objects", class_name="ElmTerm"))["items"][
            0
        ]
        await call(
            "create_native_graphic_reference",
            "pf_create_object",
            parent_path=diagram["object"]["path"],
            class_name="IntGrf",
            name="Entry Native Reference",
            attributes={"pDataObj": {"ref": terminal["path"]}},
            confirm=True,
        )
        await call("read_native_graphic_reference", "pf_list_diagrams", limit=1000)
    else:
        diagrams = await call("read_native_single_line", "pf_list_diagrams", limit=1000)
        assert diagrams["items"], diagrams
        diagram = diagrams["items"][0]["diagram"]
        svg = await call(
            "export_original_single_line_svg",
            "pf_export_diagram",
            optional=True,
            diagram_path=diagram["path"],
            run_id=run["run_id"],
            confirm=True,
        )
        if svg:
            assert Path(svg["file"]).is_file() and file_hash(svg["file"]) == svg["sha256"]
            assert (
                svg["provenance"] == "original-powerfactory-renderer"
                and svg["graphical_elements"] > 10
            )
            trace.step(
                "native_svg_verified",
                "PASS",
                "native-through-public-entry",
                {
                    "sha256": svg["sha256"],
                    "bytes": svg["bytes"],
                    "graphical_elements": svg["graphical_elements"],
                },
            )
        assert file_hash(source) == original_hash
        trace.step(
            "original_vendor_file_preserved",
            "PASS",
            "file-integrity",
            {"source_sha256": original_hash},
        )
    await call("save_final_offline_copy", "pf_save_project", confirm=True)
    await call("select_original_project", "pf_activate_project", project=source_project)
    original_load = (
        await call("read_original_devices", "pf_list_objects", class_name="ElmLod", limit=1000)
    )["items"]
    original_load = next(o for o in original_load if o["name"] == load["name"])
    original_value = await call(
        "verify_original_project_value",
        "pf_get_attributes",
        object_path=original_load["path"],
        attributes=["plini"],
    )
    assert abs(original_value["attributes"]["plini"]["value"] - initial_p) <= 1e-6
    trace.step(
        "original_input_preserved_after_copy_edit",
        "PASS",
        "native-through-public-entry",
        {"input_mw": initial_p},
    )
    await call("disconnect", "pf_disconnect")


async def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--python", default=sys.executable)
    parser.add_argument("--module", default=str(Path(__file__).resolve().parents[1]))
    parser.add_argument("--install-dir")
    parser.add_argument("--output", default="runs/entry-" + uuid.uuid4().hex[:10])
    parser.add_argument("--workspace-root")
    parser.add_argument("--transport", choices=["all", "cli", "mcp"], default="all")
    parser.add_argument("--entry-mode", choices=["source", "installed"], default="source")
    args = parser.parse_args()
    module = Path(args.module).resolve()
    output = Path(args.output).resolve()
    output.mkdir(parents=True, exist_ok=False)
    private = (
        Path(args.workspace_root).resolve()
        if args.workspace_root
        else output.parent / (".native-work-" + uuid.uuid4().hex[:8])
    )
    private.mkdir(parents=True, exist_ok=False)
    summary = []
    for transport, scenario, channel_type in [
        ("cli", "synthetic", CLIChannel),
        ("mcp", "vendor", MCPChannel),
    ]:
        if args.transport != "all" and transport != args.transport:
            continue
        trace = Trace(output / transport)
        workspace = private / transport / "中文 工作区"
        setup_argv = [
            args.python,
            *(
                ["-m", "powerfactory_bridge.cli"]
                if args.entry_mode == "installed"
                else [str(module / "cli.py")]
            ),
            "workspace-init",
            str(workspace),
        ]
        setup = subprocess.run(
            setup_argv,
            capture_output=True,
            text=True,
            encoding="utf-8",
            env={**os.environ, "PYTHONIOENCODING": "utf-8"},
            cwd=module,
            timeout=30,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        trace.event(
            "workspace_init",
            {
                "argv": setup_argv,
                "exit_code": setup.returncode,
                "stdout": setup.stdout,
                "stderr": setup.stderr,
            },
        )
        if setup.returncode != 0:
            trace.step("workspace_init", "FAIL", "public-cli", setup.stdout)
            summary.append({"transport": transport, "status": "FAIL"})
            continue
        artifact_root = trace.directory / "artifacts"
        config = {
            "temporary_root": str(private / "session-temp"),
            "python_executable": args.python,
            "workspace": str(workspace),
            "allow_write": True,
            "artifact_root": str(artifact_root),
            "timeout_seconds": 90,
        }
        if args.install_dir:
            config["install_dir"] = args.install_dir
        profile = private / (transport + ".json")
        profile.write_text(json.dumps(config, ensure_ascii=False, indent=2), encoding="utf-8")
        try:
            async with channel_type(
                args.python, module, profile, trace, installed=args.entry_mode == "installed"
            ) as channel:
                health = await channel.call("pf_health", {})
                if not health.get("ok"):
                    raise RuntimeError(str(health))
                installations = health["result"]["installations"]
                if len(installations) != 1:
                    raise WorkflowBlocked(
                        "Select an accessible, unambiguous installation with --install-dir"
                    )
                await workflow(
                    channel, trace, scenario, Path(installations[0]["install_dir"]), artifact_root
                )
        except WorkflowBlocked as exc:
            trace.step("workflow_blocked", "BLOCKED", "public-entry", str(exc))
        except Exception as exc:
            trace.step("workflow_exception", "FAIL", "public-entry", str(exc))
        trace.save()
        content = json.loads((trace.directory / "acceptance.json").read_text(encoding="utf-8"))
        summary.append(
            {
                "transport": transport,
                "scenario": scenario,
                "status": content["status"],
                "steps": len(trace.steps),
                "record": str(trace.directory / "acceptance.json"),
            }
        )
    result = {
        "status": "FAIL"
        if any(item["status"] == "FAIL" for item in summary)
        else "BLOCKED"
        if any(item["status"] == "BLOCKED" for item in summary)
        else "PASS",
        "module": str(module),
        "entry_mode": args.entry_mode,
        "python": args.python,
        "cases": summary,
        "scope": "All operations passed through public processes. This runner imports neither Controller nor NativeSession.",
        "unverified": [
            "Interactive GUI attachment",
            "SOC and RMS storage dynamics",
            "PowerFactory 2025/2026",
            "Production NGX host registration",
        ],
    }
    (output / "acceptance.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(json.dumps(result, ensure_ascii=True), flush=True)
    return int(result["status"] != "PASS")


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
