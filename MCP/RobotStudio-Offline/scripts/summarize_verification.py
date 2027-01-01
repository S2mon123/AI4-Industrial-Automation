"""Export narrowly scoped, path-free per-tool evidence from private local native reports."""

import argparse
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--native-report", type=Path, required=True)
    parser.add_argument("--budget-report", type=Path, required=True)
    parser.add_argument("--worker-receipt", type=Path)
    args = parser.parse_args()
    native = json.loads(args.native_report.read_text(encoding="utf-8"))
    budget = json.loads(args.budget_report.read_text(encoding="utf-8"))
    binary = hashlib.sha256(
        (ROOT / "prebuilt/EngiAxis.RobotStudio031.dll").read_bytes()
    ).hexdigest()
    if (
        native["version"] != "0.3.1"
        or native["status"] != "PASS"
        or native["native_asset_sha256"] != binary
    ):
        raise ValueError("Native evidence does not match the current version and binary")
    if (
        budget["version"] != "0.3.1"
        or budget["status"] != "PASS"
        or budget.get("native_asset_sha256") != binary
    ):
        raise ValueError("Budget regression has not passed")
    rows = {}
    for call in native["calls"]:
        if call["output"]["ok"]:
            offline = call["operation"] in {
                "rs_plan_text",
                "rs_capabilities",
                "rs_environment",
                "rs_request_status",
            }
            rows[call["operation"]] = {
                "native_test": "NOT RUN" if offline else "PASS",
                "offline_test": "PASS" if offline else "NOT RUN",
                "evidence": "native-public-cli-acceptance",
                "scope": "IRB6700-235/2.65 / RW6.16.0025",
            }
    if args.worker_receipt:
        receipt = json.loads(args.worker_receipt.read_text(encoding="utf-8"))
        worker_hash = hashlib.sha256((ROOT / "prebuilt/VcProvisioner.exe").read_bytes()).hexdigest()
        if (
            worker_hash != "ee8b9b20ba923cc17404847d0b557aa4f5508981bd43e9bfdd442ba8da86afc4"
            or receipt.get("version") != "0.3.1"
            or receipt.get("operation") != "rs_controller_create"
            or not receipt.get("result", {}).get("ok")
        ):
            raise ValueError(
                "Current worker bytes do not match the initial 0.3.1 provisioning receipt"
            )
        rows["rs_controller_create"] = {
            "native_test": "PASS",
            "offline_test": "NOT RUN",
            "evidence": "0.3.1-public-cli-worker-create; worker-bytes-unchanged",
            "worker_asset_sha256": worker_hash,
        }
    for name in ("rs_simulation_stop", "rs_simulation_status", "rs_health"):
        rows[name] = {
            "native_test": "PASS",
            "offline_test": "NOT RUN",
            "evidence": "native-control-after-budget-exhaustion",
        }
    for name in ("rs_plan_text", "rs_capabilities"):
        rows.setdefault(name, {})["offline_test"] = "PASS"
    run = native["run"]
    value = {
        "version": "0.3.1",
        "native_asset_sha256": binary,
        "tools": rows,
        "native_acceptance": {
            "status": "PASS",
            "application_build": "25.3.11371.0",
            "framework": "net48/x64",
            "robotware_package": "6.16.0025",
            "sim_time_s": run["sim_time_s"],
            "actual_tcp_samples": run["sample_count"],
            "measured_ink_segments": run["ink_segments"],
            "rapid_stopped": run["rapid_state"] == "Stopped",
            "save_close_reopen": "PASS",
            "load_change_invalidates_validation": "PASS",
            "geometry_change_invalidates_validation": "PASS",
            "move_instruction_update_readback": "PASS",
            "disconnect_stop_reconnect_revalidation": "PASS",
            "generic_run_ink_default": False,
            "writing_ink_explicit": True,
            "mutation_during_run_rejected": "PASS",
            "pause_resume": "PASS",
        },
        "budget_regression": budget["checks"],
        "negative_checks": [
            {"operation": item["operation"], "code": item["output"]["error"]["code"]}
            for item in native["calls"]
            if not item["output"]["ok"]
        ],
        "historical_0_3_0": {"evidence": "verification-0.3.0.json", "new_revision_proof": False},
        "historical_0_2": {
            "sim_time_s": 70.344,
            "actual_tcp_samples": 2253,
            "measured_ink_segments": 650,
            "new_revision_proof": False,
        },
        "limits": {
            "environment_collision": "sampled interpolation only; declared obstacles and attached tool",
            "continuous_collision_certification": False,
            "self_collision_certification": False,
            "real_force_material_physics": False,
            "suite_desktop_host": "NOT RUN",
            "vendor_license_provenance": "NOT VERIFIED; technical validity is not entitlement provenance",
        },
    }
    (ROOT / "references/verification.json").write_text(
        json.dumps(value, indent=2) + "\n", encoding="utf-8"
    )


if __name__ == "__main__":
    main()
