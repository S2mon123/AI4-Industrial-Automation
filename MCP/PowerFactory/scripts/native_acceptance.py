"""Run real API acceptance in a new local workspace. No mock backend is used."""

import argparse
import dataclasses
import json
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from powerfactory_bridge.config import Config
from powerfactory_bridge.controller import Controller
from powerfactory_bridge.workspace import initialize


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--install-dir")
    parser.add_argument("--python", default=sys.executable)
    parser.add_argument("--output", default="runs/acceptance-" + uuid.uuid4().hex[:12])
    args = parser.parse_args()
    root = Path(args.output).resolve()
    root.mkdir(parents=True, exist_ok=False)
    workspace = root / "中文 工作区"
    initialize(str(workspace))
    config = Config(
        install_dir=args.install_dir,
        python_executable=args.python,
        workspace=str(workspace),
        allow_write=True,
        artifact_root=str(root / "artifacts"),
    )
    (root / "config.json").write_text(
        json.dumps(config.as_dict(), ensure_ascii=False, indent=2), encoding="utf-8"
    )
    steps = []
    transcript = []

    def note(name, status, evidence="native-api", detail=None):
        record = {"name": name, "status": status, "evidence": evidence, "detail": detail}
        steps.append(record)
        print(json.dumps(record, ensure_ascii=False), flush=True)
        (root / "acceptance.json").write_text(
            json.dumps(
                {"timestamp": datetime.now(timezone.utc).isoformat(), "steps": steps},
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )

    def invoke(client, tool_name, **arguments):
        response = client.call(tool_name, arguments)
        transcript.append({"tool": tool_name, "arguments": arguments, "response": response})
        (root / "transcript.json").write_text(
            json.dumps(transcript, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        if not response["ok"]:
            raise RuntimeError(json.dumps(response["error"], ensure_ascii=False))
        return response["result"]

    def call_step(client, label, tool_name, **arguments):
        result = invoke(client, tool_name, **arguments)
        note(
            label,
            "PASS",
            evidence="environment" if tool_name == "pf_health" else "native-api",
            detail=result,
        )
        return result

    def expect_denied(client, label, tool_name, code, **arguments):
        response = client.call(tool_name, arguments)
        transcript.append({"tool": tool_name, "arguments": arguments, "response": response})
        assert not response["ok"] and response["error"]["code"] == code, response
        note(label, "PASS", evidence="bridge-policy", detail=response["error"])

    readonly = Controller(dataclasses.replace(config, workspace=None, allow_write=False))
    try:
        call_step(readonly, "installation_and_python", "pf_health")
        call_step(readonly, "read_only_connect", "pf_connect")
        expect_denied(
            readonly,
            "default_write_denied",
            "pf_create_demo",
            "WRITE_DENIED",
            name="Denied",
            confirm=True,
        )
    except Exception as exc:
        note("read_only_group", "FAIL", detail=str(exc))
    finally:
        readonly.close()
    client = Controller(config)
    try:
        call_step(client, "isolated_connect_unicode_and_spaces", "pf_connect")
        created = call_step(
            client, "synthetic_model_creation", "pf_create_demo", name="AI Acceptance", confirm=True
        )
        source_path = created["project"]["path"]
        call_step(client, "project_readback", "pf_list_projects")
        call_step(client, "study_case_readback", "pf_list_study_cases")
        call_step(client, "topology_readback", "pf_topology")
        call_step(client, "local_equipment_types", "pf_list_types", class_name="TypLne")
        call_step(
            client,
            "vendor_equipment_types",
            "pf_list_types",
            class_name="TypLne",
            scope="vendor",
            limit=5,
        )
        run = call_step(client, "native_load_flow", "pf_run_load_flow")
        call_step(client, "native_voltages_and_flows", "pf_read_results", run_id=run["run_id"])
        report = call_step(
            client, "native_report_export", "pf_native_report", run_id=run["run_id"], confirm=True
        )
        assert report["comparison"]["status"] == "PASS", report
        note("native_report_voltage_and_power_crosscheck", "PASS", detail=report["comparison"])
        call_step(client, "local_report_export", "pf_export_results", run_id=run["run_id"])
        copied = call_step(
            client,
            "isolated_project_copy",
            "pf_copy_project",
            source_project=source_path,
            name="AI Copy",
            confirm=True,
        )
        copy_path = copied["project"]["path"]
        load = invoke(client, "pf_list_objects", class_name="ElmLod")["items"][0]
        call_step(
            client,
            "copy_model_edit",
            "pf_set_attributes",
            object_path=load["path"],
            attributes={"plini": 1.2},
            confirm=True,
        )
        expect_denied(
            client, "stale_result_denied", "pf_read_results", "STALE_RESULTS", run_id=run["run_id"]
        )
        call_step(client, "sandbox_save", "pf_save_project", confirm=True)
        client.close()
        call_step(client, "native_reconnect", "pf_connect")
        call_step(client, "reopen_saved_copy", "pf_activate_project", project=copy_path)
        invoke(client, "pf_activate_study_case", study_case="Base Case")
        observed = call_step(
            client,
            "reopened_input_readback",
            "pf_get_attributes",
            object_path=load["path"],
            attributes=["plini", "qlini"],
        )
        assert abs(observed["attributes"]["plini"]["value"] - 1.2) < 1e-6, observed
        note("save_reopen_value_persisted", "PASS", detail=observed)
        base_run = invoke(client, "pf_run_load_flow")
        base_results = invoke(client, "pf_read_results", run_id=base_run["run_id"])
        base_p = base_results["groups"]["ElmLne"][0]["attributes"]["m:P:bus1"]["value"]
        bess = call_step(
            client,
            "bess_static_injection_create",
            "pf_bess_case",
            name="Synthetic BESS",
            active_power_mw=0.25,
            confirm=True,
        )
        discharge_run = invoke(client, "pf_run_load_flow")
        discharge = invoke(client, "pf_read_results", run_id=discharge_run["run_id"])
        discharge_p = discharge["groups"]["ElmLne"][0]["attributes"]["m:P:bus1"]["value"]
        invoke(
            client,
            "pf_set_attributes",
            object_path=bess["object"]["path"],
            attributes={"pgini": -0.25},
            confirm=True,
        )
        charge_run = invoke(client, "pf_run_load_flow")
        charge = invoke(client, "pf_read_results", run_id=charge_run["run_id"])
        charge_p = charge["groups"]["ElmLne"][0]["attributes"]["m:P:bus1"]["value"]
        assert discharge_p < base_p < charge_p, (discharge_p, base_p, charge_p)
        note(
            "bess_charge_discharge_load_flow",
            "PASS",
            detail={
                "baseline_source_power": base_p,
                "discharge_source_power": discharge_p,
                "charge_source_power": charge_p,
                "unit": charge["groups"]["ElmLne"][0]["attributes"]["m:P:bus1"]["unit"],
                "scope": "static injection only",
            },
        )
        call_step(
            client,
            "bess_native_report",
            "pf_native_report",
            run_id=charge_run["run_id"],
            confirm=True,
        )
        call_step(client, "bess_local_report", "pf_export_results", run_id=charge_run["run_id"])
        call_step(client, "bess_save", "pf_save_project", confirm=True)
        # Source must remain unchanged after editing its copy.
        invoke(client, "pf_activate_project", project=source_path)
        source_load = invoke(client, "pf_list_objects", class_name="ElmLod")["items"][0]
        observed = invoke(
            client, "pf_get_attributes", object_path=source_load["path"], attributes=["plini"]
        )
        assert abs(observed["attributes"]["plini"]["value"] - 1.0) < 1e-9, observed
        note("source_preserved_after_copy_edit", "PASS", detail=observed)
        # Exercise native diagram containers and graphic references separately.
        diagram = invoke(
            client,
            "pf_create_diagram",
            name="Synthetic Diagram",
            confirm=True,
        )
        bus = invoke(client, "pf_list_objects", class_name="ElmTerm")["items"][0]
        graphic = invoke(
            client,
            "pf_create_object",
            parent_path=diagram["object"]["path"],
            class_name="IntGrf",
            name="Synthetic Bus Graphic",
            attributes={"pDataObj": {"ref": bus["path"]}},
            confirm=True,
        )
        call_step(client, "native_diagram_graphic_readback", "pf_list_diagrams")
        note("native_graphic_reference", "PASS", detail=graphic)
        invoke(client, "pf_save_project", confirm=True)
    except Exception as exc:
        text = str(exc)
        status = (
            "BLOCKED"
            if any(code in text for code in ["LICENSE_ERROR", "WORKSPACE_BUSY", "DATABASE_BUSY"])
            else "FAIL"
        )
        note("native_group", status, detail=text)
    finally:
        client.close()
    for name, reason in [
        (
            "rms_battery_and_soc",
            "Dynamic storage model and controller validation remain outside this release",
        ),
        (
            "native_standard_pdf_templates",
            "Native ElmRes/ComRes CSV was used for the report comparison",
        ),
        ("powerfactory_2025_2026", "No matching installation was tested"),
        (
            "ngx_host_integration",
            "Independent plugin contract supplied. NGX runtime was not provided",
        ),
    ]:
        note(name, "NOT RUN", evidence="not-executed", detail=reason)
    (root / "transcript.json").write_text(
        json.dumps(transcript, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(str(root), flush=True)
    return int(any(step["status"] == "FAIL" for step in steps))


if __name__ == "__main__":
    raise SystemExit(main())
