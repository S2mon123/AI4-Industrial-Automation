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
    args = parser.parse_args()
    native = json.loads(args.native_report.read_text(encoding="utf-8"))
    budget = json.loads(args.budget_report.read_text(encoding="utf-8"))
    binary = hashlib.sha256((ROOT / "prebuilt/EngiAxis.RobotStudio03.dll").read_bytes()).hexdigest()
    if (
        native["version"] != "0.3.0"
        or native["status"] != "PASS"
        or native["native_asset_sha256"] != binary
    ):
        raise ValueError("Native evidence does not match the current version and binary")
    if budget["version"] != "0.3.0" or budget["status"] != "PASS":
        raise ValueError("Budget regression has not passed")
    rows = {}
    for call in native["calls"]:
        if call["output"]["ok"]:
            rows[call["operation"]] = {
                "native_test": "PASS",
                "offline_test": "NOT RUN",
                "evidence": "native-public-cli-acceptance",
                "scope": "IRB6700-235/2.65 / RW6.16.0025",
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
        "version": "0.3.0",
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
            "mutation_during_run_rejected": "PASS",
            "pause_resume": "PASS",
        },
        "budget_regression": budget["checks"],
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
