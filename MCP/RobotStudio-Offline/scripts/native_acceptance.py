"""Explicit local VC acceptance. Private outputs stay under the configured workspace."""

import argparse
import datetime
import hashlib
import json
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from engiaxis_rs.config import settings  # noqa: E402


def main() -> None:
    getattr(sys.stdout, "reconfigure")(encoding="utf-8")
    parser = argparse.ArgumentParser()
    parser.add_argument("--controller", required=True, help="Relative provisioned system directory")
    args = parser.parse_args()
    tag = datetime.datetime.now().strftime("%Y%m%d%H%M%S")
    config = settings(ROOT)
    directory = Path(config["workspace"]) / "acceptance" / tag
    directory.mkdir(parents=True)
    report = {
        "version": "0.3.1",
        "status": "NOT RUN",
        "calls": [],
        "native_asset_sha256": hashlib.sha256(
            (ROOT / "prebuilt/EngiAxis.RobotStudio031.dll").read_bytes()
        ).hexdigest(),
    }

    def call(op, data=None, expect=None):
        process = subprocess.run(
            [
                sys.executable,
                str(ROOT / "start_mcp.py"),
                "--call",
                op,
                "--args",
                json.dumps(data or {}, ensure_ascii=False),
            ],
            capture_output=True,
            encoding="utf-8",
            timeout=45,
        )
        value = json.loads(process.stdout)
        report["calls"].append({"operation": op, "input": data or {}, "output": value})
        (directory / "report.json").write_text(
            json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        print(op, value["ok"], value.get("error", {}).get("code", ""), flush=True)
        if expect:
            assert not value["ok"] and value["error"]["code"] in expect, value
        elif not value["ok"]:
            raise RuntimeError(value)
        return value.get("result", value)

    try:
        call("rs_health")
        call("rs_environment")
        call("rs_capabilities")
        call("rs_station_create")
        call("rs_controller_status", expect=["NO_VALID_VIRTUAL_CONTROLLER"])
        library = call("rs_library_list", {"query": "IRB6700_235_265__04"})["files"][0]
        call("rs_library_import", {"library_path": library, "name": "IRB6700"})
        call("rs_controller_attach", {"system_directory": args.controller, "robot": "IRB6700"})
        call("rs_controller_status")
        obstacles = []
        for name, xyz, size in [
            ("TableTop", [1080, -270, 820], [760, 460, 60]),
            ("WritingBoard", [1100, -250, 880], [700, 400, 20]),
        ]:
            obstacles.append(name)
            call(
                "rs_geometry_create",
                {
                    "name": name,
                    "kind": "box",
                    "color": "#FFFFFF",
                    **dict(zip(("x_mm", "y_mm", "z_mm"), xyz)),
                    **dict(zip(("size_x_mm", "size_y_mm", "size_z_mm"), size)),
                },
            )
        call(
            "rs_geometry_create",
            {"name": "PenGeometry", "kind": "cylinder", "size_x_mm": 5, "size_z_mm": 200},
        )
        call("rs_tool_attach", {"robot": "IRB6700", "component": "PenGeometry"})
        call("rs_tool_create", {"name": "EAPen", "z_mm": 200, "mass_kg": 1})
        call("rs_workobject_create", {"name": "EABoard", "x_mm": 1200, "y_mm": -150, "z_mm": 900.5})
        plan = call("rs_plan_text", {"name": "WriteEngiAxis", "height_mm": 60, "lift_mm": 30})
        plan["points"][-1]["xyz_mm"] = [-250, 0, 250]
        call(
            "rs_path_create",
            {
                "name": plan["name"],
                "tool": "EAPen",
                "workobject": "EABoard",
                "points": plan["points"],
                "quaternion_wxyz": plan["quaternion_wxyz"],
            },
        )
        original_motion = plan["points"][1]["motion"]
        plan["points"][1]["motion"] = "MoveJ" if original_motion == "MoveL" else "MoveL"
        update = {
            "name": plan["name"],
            "points": plan["points"],
            "quaternion_wxyz": plan["quaternion_wxyz"],
        }
        changed = call("rs_path_update_points", update)
        assert changed["motion_updated"], changed
        report["motion_readback"] = call("rs_path_read", {"name": plan["name"]})
        assert (
            report["motion_readback"]["instructions"][1]["instruction"]
            == plan["points"][1]["motion"]
        )
        plan["points"][1]["motion"] = original_motion
        call("rs_path_update_points", update)
        validate = {"name": plan["name"], "robot": "IRB6700", "obstacles": obstacles}
        call("rs_path_validate", validate)
        call(
            "rs_component_transform",
            {"name": "WritingBoard", "x_mm": 1100.1, "y_mm": -250, "z_mm": 880},
        )
        call("rs_rapid_sync", {"name": plan["name"]}, expect=["VALIDATION_REQUIRED"])
        call("rs_tool_update_load", {"name": "EAPen", "mass_kg": 1, "cog_z_mm": 110})
        call("rs_rapid_sync", {"name": plan["name"]}, expect=["VALIDATION_REQUIRED"])
        call("rs_path_validate", validate)
        call("rs_rapid_sync", {"name": plan["name"]})
        snapshot = f"acceptance/{tag}/station.rsstn"
        call("rs_station_close", {"save_path": snapshot})
        call("rs_station_open", {"path": snapshot})
        call("rs_path_validate", validate)
        call("rs_rapid_sync", {"name": plan["name"]})
        call("rs_simulation_start", {"name": plan["name"], "robot": "IRB6700", "timeout_s": 150})
        disconnected = call("rs_controller_disconnect")
        assert disconnected["owned_run_stopped_before_disconnect"], disconnected
        report["reconnected"] = call("rs_controller_status")
        call(
            "rs_simulation_start",
            {"name": plan["name"], "robot": "IRB6700"},
            expect=["VALIDATION_REQUIRED", "SYNC_REQUIRED", "RAPID_SYNC_REQUIRED"],
        )
        call("rs_path_validate", validate)
        call("rs_rapid_sync", {"name": plan["name"]})
        call(
            "rs_simulation_start",
            {"name": plan["name"], "robot": "IRB6700", "timeout_s": 150, "render_ink": True},
        )
        call("rs_component_transform", {"name": "WritingBoard", "z_mm": 950}, expect=["RUN_ACTIVE"])
        call("rs_simulation_pause")
        call("rs_simulation_resume")
        deadline = time.monotonic() + 160
        while time.monotonic() < deadline:
            time.sleep(3)
            state = call("rs_simulation_status")
            print("samples", state["sample_count"], "time", state["sim_time_s"], flush=True)
            if state["state"] != "running":
                break
        assert state["state"] == "completed" and state["rapid_state"] == "Stopped", state
        report["run"] = state
        call("rs_station_summary")
        call("rs_component_read", {"name": "WritingBoard"})
        call("rs_runtime_diagnostics")
        call("rs_frame_diagnostics")
        call("rs_diagnostics")
        call("rs_collision_check", {"first": "TableTop", "second": "WritingBoard"})
        call("rs_trace_set", {"robot": "IRB6700", "enabled": False})
        call("rs_frames_set", {"enabled": False})
        call("rs_controller_catalog")
        call("rs_screenshot", {"path": f"acceptance/{tag}/completed.png", "view": "board"})
        created_path = next(
            item for item in report["calls"] if item["operation"] == "rs_path_create"
        )
        call("rs_request_status", {"request_id": created_path["output"]["request_id"]})
        call("rs_trace_clear", {"robot": "IRB6700"})
        call("rs_rapid_readback", {"path": f"acceptance/{tag}/EAOffline.mod"})
        call("rs_station_save", {"path": f"acceptance/{tag}/completed.rsstn"})
        call("rs_pack_and_go", {"path": f"acceptance/{tag}/private.rspag"})
        call("rs_result_reset")
        report["status"] = "PASS"
    except Exception as error:
        report.update(status="FAIL", error=str(error))
        raise
    finally:
        (directory / "report.json").write_text(
            json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        print(
            json.dumps(
                {"status": report["status"], "private_report": str(directory / "report.json")},
                ensure_ascii=False,
            )
        )


if __name__ == "__main__":
    main()
