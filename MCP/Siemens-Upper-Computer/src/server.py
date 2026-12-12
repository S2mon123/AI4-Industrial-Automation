"""STDIO MCP for upper-computer development and contract-backed PLC diagnosis."""
import argparse
import os
import tomllib
from contextlib import closing
from datetime import datetime, timezone
import json
from math import isfinite
from pathlib import Path
import shutil
import subprocess
from threading import RLock
from time import monotonic, sleep

from contract import Contract, literal_int, require
from env_report import load_project_profile, report
from mcp.server.fastmcp import FastMCP
from pydantic import StrictInt
from pymodbus.client import ModbusTcpClient
from pymodbus.exceptions import ModbusException

ROOT = Path(__file__).resolve().parents[1]


VERSION = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]


def server():
    app = FastMCP("siemens-upper-computer")
    app._mcp_server.version = VERSION
    return app


def load(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def build(profile, contract, enable_write=False):
    app = server()
    endpoint = profile.get("modbus")
    lock = RLock()
    if endpoint is not None:
        require(isinstance(endpoint["host"], str) and endpoint["host"].strip(), "modbus host is required")
        literal_int(endpoint["port"], 1, 65535, "port")
        literal_int(endpoint["unit"], 1, 247, "unit")
        timeout = endpoint.get("timeout_seconds", 2)
        require(type(timeout) in (int, float) and isfinite(timeout) and 0 < timeout <= 30, "invalid timeout")

    def client():
        if endpoint is None:
            raise ValueError("No Modbus endpoint configured for this profile.")
        return ModbusTcpClient(endpoint["host"], port=endpoint["port"], timeout=timeout, retries=0)

    def read(name, link):
        first, count, fields = contract.groups[name]
        result = link.read_holding_registers(first, count=count, device_id=endpoint["unit"])
        if result is None or result.isError() or len(result.registers) != count:
            raise ValueError(f"Modbus group {name} did not return {count} words: {result}")
        signals = {}
        for f in fields:
            raw = result.registers[f.offset-first:f.offset-first+f.width]
            decoded = f.decode(raw)
            label = f.choices.get(str(decoded))
            signals[f.name] = {"value": decoded, "label": label, "raw": raw,
                               "quality": "good" if decoded is not None else "unknown"}
        return {"status": "ok", "offset": first, "count": count, "signals": signals,
                "received_at": datetime.now(timezone.utc).isoformat()}

    @app.tool()
    def upper_health() -> dict:
        """Show the configured endpoint, channels and operating mode without opening a connection."""
        return {"status": "CONFIGURED" if endpoint else "OFFLINE", "version": VERSION,
                "connection": "NOT_CHECKED", "modbus": endpoint, "groups": list(contract.groups), "input_signals": list(contract.inputs),
                "allow_write": enable_write, "project_linked": bool(profile.get("app"))}

    @app.tool()
    def upper_project_info() -> dict:
        """Inspect the locally linked WinForms source and release without opening or running the application."""
        config = profile.get("app", {})
        report = {}
        for kind in ("source_project", "release_executable"):
            path = config.get(kind)
            report[kind] = {"path": path, "exists": bool(path and Path(path).is_file())}
        executable = config.get("release_executable")
        if executable:
            runtime = Path(executable).with_suffix(".runtimeconfig.json")
            if runtime.is_file():
                report["runtime"] = load(runtime).get("runtimeOptions", {}).get("tfm")
        return report

    @app.tool()
    def upper_environment() -> dict:
        """Read local Python, .NET SDK and Desktop Runtime, Visual Studio workload and configured project dependencies."""
        return report(profile)

    @app.tool()
    def upper_new_winforms_starter(output_directory: str, compile_after_create: bool = False) -> dict:
        """Create a new editable .NET 10 WinForms starter with simulated status, and optionally compile it."""
        target = Path(output_directory).expanduser()
        require(target.is_absolute(), "Choose an absolute output path.")
        template = ROOT / "examples" / "winforms-starter"
        require((template / "UpperComputerStarter.csproj").is_file(), "Starter template is missing.")
        require(not target.resolve().is_relative_to(template.resolve()), "Create the project outside its template.")
        shutil.copytree(template, target, ignore=shutil.ignore_patterns("bin", "obj", ".vs"))
        project = str(target / "UpperComputerStarter.csproj")
        build_command = ["dotnet", "build", project, "-c", "Release", "--nologo"]
        result = {"project": project, "build": build_command, "data_source": "simulation"}
        if compile_after_create:
            try:
                compiled = subprocess.run(build_command, cwd=target, capture_output=True, text=True,
                                          encoding="utf-8", errors="replace", timeout=55)
                result["compilation"] = {"ok": compiled.returncode == 0,
                                         "output": (compiled.stdout + compiled.stderr).strip()}
            except (OSError, subprocess.TimeoutExpired) as exc:
                result["compilation"] = {"ok": False, "error": str(exc)}
        return result

    @app.tool()
    def upper_contract() -> dict:
        """Return the declared register, bit definitions and read groups without reading the PLC."""
        return contract.data

    @app.tool()
    def upper_check_bindings(bindings: list[dict]) -> list[dict]:
        """Compare UI control-to-signal declarations with the register and S7 input contract."""
        return contract.check_bindings(bindings)

    @app.tool()
    def upper_decode_s7_inputs(hex_bytes: str, start_byte: int = 0) -> dict:
        """Decode an existing input-byte snapshot. Unavailable bits return null. Makes no network calls."""
        return {"start_byte": start_byte, "inputs": contract.decode_inputs(start_byte, hex_bytes)}

    @app.tool()
    def upper_read_snapshot(groups: list[str] | None = None) -> dict:
        """Read the selected explicit Modbus groups. A failed group returns unknown, never zero."""
        selected = groups if groups is not None else list(contract.groups)
        for name in selected:
            require(name in contract.groups, f"unknown read group: {name}")
        values = {}
        if not selected:
            return {"groups": values}
        with lock, closing(client()) as link:
            for name in dict.fromkeys(selected):
                try:
                    values[name] = demo_sample(link) if demo and name == "demo" else read(name, link)
                except (ValueError, OSError, ModbusException) as exc:
                    values[name] = {"status": "unknown", "error": str(exc), "received_at": None, "signals": None}
        return {"groups": values}

    @app.tool()
    def upper_plan_writes(writes: list[dict]) -> dict:
        """Validate a caller-authored ordered write plan without connecting. Check signal access and raw ranges."""
        return {"writes": contract.write_plan(writes), "sent": False}

    demo = contract.data.get("demo") is True
    if demo:
        require(endpoint and endpoint["host"] == "127.0.0.1", "Demo requires IPv4 loopback.")
        issued = set()
        blocked = False

        def demo_sample(link):
            start = monotonic()
            def sample():
                row = read("demo", link)
                values = {k: v["value"] for k, v in row["signals"].items()}
                require(all(v in (0, 1) for v in values.values()), "invalid demo data")
                return row
            initial = sample()["signals"]["Heartbeat"]["value"]
            while monotonic() - start < 1:
                sleep(.02)
                row = sample()
                if row["signals"]["Heartbeat"]["value"] != initial:
                    break
            else:
                raise ValueError("frozen heartbeat")
            require(monotonic() - start < 1, "stale sample")
            return row

        @app.tool()
        def upper_demo_result(slot: StrictInt) -> dict:
            """Poll this session's request on loopback. Fail closed on uncertain or stale status."""
            nonlocal blocked
            with lock, closing(client()) as link:
                require(slot in issued, "unknown request")
                try:
                    require(monotonic() < deadlines[slot] or slot in terminal, "request deadline expired")
                    state = {k:v["value"] for k,v in demo_sample(link)["signals"].items()}
                    if blocked or (slot not in terminal and monotonic() >= deadlines[slot]):
                        raise ValueError("request outcome unknown")
                    if slot in terminal:
                        return terminal[slot]
                    accepted = bool(state[f"Accepted{slot}"])
                    done = accepted and bool(state[f"Result{slot}"])
                    phase = "completed" if done else "accepted" if accepted else "rejected" if state[f"Seen{slot}"] else "pending"
                    answer = {"slot":slot,"phase":phase,"accepted":accepted,"completed":done}
                    if phase in ("completed","rejected"):
                        terminal[slot] = answer
                    return answer
                except (OSError, ValueError, ModbusException) as exc:
                    blocked = True
                    return {"slot":slot,"phase":"unknown","error":str(exc)}

        terminal = {}
        deadlines = {}
        if enable_write:
            @app.tool()
            def upper_demo_start(command: StrictInt, slot: StrictInt) -> dict:
                """Submit one START to a never-used slot. No retransmission."""
                nonlocal blocked
                with lock, closing(client()) as link:
                    require(command == 1 and slot in (1,2), "invalid command or slot")
                    require(not blocked and slot not in issued, "request already used or uncertain")
                    require(len(issued) == 0 or all(upper_demo_result(i)["phase"] in ("completed","rejected") for i in issued), "previous request unresolved")
                    try:
                        state = {k:v["value"] for k,v in demo_sample(link)["signals"].items()}
                        require(state["Ready"] == 1 and state["Fault"] == 0, "not ready or fault")
                        require(not any(state[f"{k}{slot}"] for k in ("Request","Seen","Accepted","Result","Finish")), "slot occupied or stale finish")
                        other = 3-slot
                        require(other in terminal or not any(state[f"{k}{other}"] for k in ("Request","Seen","Accepted","Result")), "another session owns the demo")
                    except (OSError, ValueError, ModbusException) as exc:
                        return {"slot":slot,"transport":"unsent","error":str(exc)}
                    issued.add(slot)
                    deadlines[slot] = monotonic() + 5
                    field = contract.fields[f"Request{slot}"]
                    try:
                        echo = link.write_register(field.offset, 1, device_id=endpoint["unit"])
                        require(echo and not echo.isError() and echo.address == field.offset and echo.registers == [1], "uncertain echo")
                        return {"slot":slot,"transport":"confirmed","phase":"pending"}
                    except (OSError, ValueError, ModbusException) as exc:
                        blocked = True
                        return {"slot":slot,"transport":"unknown","error":str(exc)}

    if enable_write and not demo:
        uncertain = False
        @app.tool()
        def upper_apply_writes(writes: list[dict]) -> dict:
            """Execute an explicit ordered plan. A failed step has unknown outcome and is never retried here."""
            nonlocal uncertain
            plan = contract.write_plan(writes)
            confirmed = []
            with lock, closing(client()) as link:
                require(not uncertain, "previous write outcome unknown")
                if {"DeviceReady","DeviceFault"} <= contract.fields.keys() and any(contract.fields[item["signal"]].access == "request" for item in plan):
                    groups = [name for name, (_,_,fs) in contract.groups.items()
                              if {"DeviceReady","DeviceFault"} <= {f.name for f in fs}]
                    require(bool(groups), "missing coherent readiness group")
                    before = monotonic()
                    status = read(groups[0],link)["signals"]
                    require(monotonic()-before < 1 and status["DeviceReady"]["value"] is True and
                            status["DeviceFault"]["value"] is False, "ready/fault unknown or inhibited")
                for item in plan:
                    try:
                        result = link.write_register(item["offset"], item["value"], device_id=endpoint["unit"])
                        if result is None or result.isError() or result.address != item["offset"] or result.registers != [item["value"]]:
                            raise ValueError(str(result))
                    except (ValueError, OSError, ModbusException) as exc:
                        uncertain = True
                        return {"status": "unknown", "confirmed": confirmed, "uncertain": item, "error": str(exc)}
                    confirmed.append(item)
            return {"status": "confirmed", "transport": "confirmed", "completed": None, "confirmed": confirmed}
    return app


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--profile", type=Path)
    cli.add_argument("--selftest", action="store_true")
    cli.add_argument("--allow-write", action="store_true")
    args = cli.parse_args()
    configured = os.environ.get("SIEMENS_UPPER_PROFILE")
    path = args.profile if args.profile is not None else Path(configured) if configured is not None else None
    enable_write = args.allow_write or os.getenv("SIEMENS_UPPER_MODE", "read") == "write"
    status = "PROFILE_MISSING"
    try:
        if path is not None:
            require(path.is_file(), status)
            status = "PROFILE_INVALID"
            profile = load_project_profile(path)
            require(isinstance(profile.get("app", {}), dict), status)
            status = "CONTRACT_MISSING"
            require(isinstance(profile.get("contract"), str) and profile["contract"], status)
            contract_path = path.parent / profile["contract"]
        else:
            profile = {}
            contract_path = ROOT / "examples" / "contract.json"
        require(contract_path.is_file(), status)
        status = "CONTRACT_INVALID"
        contract = Contract(load(contract_path))
        status = "WRITE_REQUIRES_PROFILE_AND_ENDPOINT"
        require(not enable_write or (path and profile.get("modbus")), status)
        status = "PROFILE_INVALID"
        app = build(profile, contract, enable_write)
    except (OSError, ValueError, TypeError, KeyError, AttributeError, IndexError, ArithmeticError, RecursionError):
        if args.selftest:
            cli.error(status)
        app = server()

        @app.tool()
        def upper_health() -> dict:
            """Explain why this configuration is disabled. No example profile is used."""
            return {"status": status, "version": VERSION, "allow_write": False,
                    "hint": "Check SIEMENS_UPPER_PROFILE, its contract path and endpoint. Restart after correction."}

        app.run()
        return
    if args.selftest:
        print(json.dumps({"ok": True, "fields": len(contract.fields), "groups": list(contract.groups)}))
        return
    app.run()


if __name__ == "__main__":
    main()
