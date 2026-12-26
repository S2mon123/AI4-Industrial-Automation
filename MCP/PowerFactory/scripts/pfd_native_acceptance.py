"""Import the locally installed vendor tutorial and calculate only its offline copy."""

import hashlib
import json
import sys
import uuid
from pathlib import Path

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root / "src"))
from powerfactory_bridge.config import Config  # noqa: E402
from powerfactory_bridge.controller import Controller  # noqa: E402
from powerfactory_bridge.discovery import select_installation  # noqa: E402
from powerfactory_bridge.workspace import initialize  # noqa: E402


def main():
    directory = root / "runs" / ("pfd-acceptance-" + uuid.uuid4().hex[:12])
    directory.mkdir()
    workspace = directory / "PFD 离线副本"
    initialize(str(workspace))
    install = select_installation()
    source = install / "localisation/en-GB/tutorials/Base/LoadFlow.pfd"
    original_hash = hashlib.sha256(source.read_bytes()).hexdigest()
    client = Controller(
        Config(
            install_dir=str(install),
            workspace=str(workspace),
            allow_write=True,
            artifact_root=str(directory / "artifacts"),
        )
    )
    transcript = []

    def call(tool, **arguments):
        response = client.call(tool, arguments)
        transcript.append({"tool": tool, "arguments": arguments, "response": response})
        if not response["ok"]:
            raise RuntimeError(json.dumps(response["error"], ensure_ascii=False))
        return response["result"]

    try:
        call("pf_connect")
        imported = call(
            "pf_import_project",
            file_path=str(source),
            folder_name="Original Tutorial Copy",
            confirm=True,
        )
        project = imported["projects"][0]
        call("pf_activate_project", project=project["path"])
        cases = call("pf_list_study_cases")["items"]
        if not cases:
            raise RuntimeError("Original imported project has no study case")
        call("pf_activate_study_case", study_case=cases[0]["path"])
        call("pf_prepare_load_flow", confirm=True)
        run = call("pf_run_load_flow")
        results = call("pf_read_results", run_id=run["run_id"])
        report = call("pf_native_report", run_id=run["run_id"], confirm=True)
        if report["comparison"]["status"] != "PASS":
            raise RuntimeError("Original tutorial native report comparison did not pass")
        if hashlib.sha256(source.read_bytes()).hexdigest() != original_hash:
            raise RuntimeError("Original tutorial source changed")
        call("pf_save_project", confirm=True)
        client.close()
        call("pf_connect")
        call("pf_activate_project", project=project["path"])
        call("pf_activate_study_case", study_case=cases[0]["path"])
        rerun = call("pf_run_load_flow")
        reopened = call("pf_read_results", run_id=rerun["run_id"])
        if reopened["counts"] != results["counts"]:
            raise RuntimeError("Reopened model object count differs")
        result = {
            "status": "PASS",
            "evidence": "original-vendor-tutorial-through-native-api",
            "source": "{PF_INSTALL_DIR}/localisation/en-GB/tutorials/Base/LoadFlow.pfd",
            "source_sha256": original_hash,
            "source_unchanged": True,
            "native_version": run["native_version"],
            "object_counts": results["counts"],
            "native_comparison": report["comparison"],
            "save_reopen_recalculate": "PASS",
        }
    except Exception as exc:
        result = {"status": "FAIL", "reason": str(exc), "source_sha256": original_hash}
    finally:
        client.close()
    (directory / "pfd-acceptance.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    (directory / "transcript.json").write_text(
        json.dumps(transcript, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(
        json.dumps({"status": result["status"], "file": str(directory / "pfd-acceptance.json")}),
        flush=True,
    )
    return int(result["status"] != "PASS")


if __name__ == "__main__":
    raise SystemExit(main())
