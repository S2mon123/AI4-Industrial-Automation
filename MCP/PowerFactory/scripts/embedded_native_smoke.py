"""Execute the supplied read job through an actual native ComPython object."""

import argparse
import json
import os
import subprocess
import sys
import tempfile
import uuid
from pathlib import Path

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root / "src"))


def worker(directory):
    from powerfactory_bridge.config import Config
    from powerfactory_bridge.discovery import select_installation
    from powerfactory_bridge.native import NativeSession
    from powerfactory_bridge.workspace import initialize

    directory = Path(directory).resolve()
    workspace = directory / "workspace"
    initialize(str(workspace))
    with tempfile.TemporaryDirectory(prefix="pfbridge-embedded-") as temporary:
        os.environ["PFBRIDGE_RUNTIME_DIR"] = temporary
        session = NativeSession(
            Config(
                install_dir=str(select_installation()),
                workspace=str(workspace),
                allow_write=True,
                artifact_root=str(directory / "artifacts"),
            )
        )
        try:
            context = session.connect()
            session.adapter.create_demo("Embedded API Test", True)
            command = session.app.GetFromStudyCase("ComPython")
            if not command.HasAttribute("filePath"):
                raise RuntimeError("Original ComPython has no filePath attribute")
            command.SetAttribute("filePath", str(root / "examples" / "in_app_inspect.py"))
            code = command.Execute()
            output = root / "runs" / "in-app-result.json"
            messages = session.app.GetOutputWindow().GetContent()[-30:]
            nested_rejected = code != 0 and any("already executing" in line for line in messages)
            if nested_rejected:
                from powerfactory_bridge.embedded import run_job

                run_job(root / "examples" / "in_app_job.json", output, app=session.app)
            response = json.loads(output.read_text(encoding="utf-8")) if output.is_file() else None
            result = {
                "status": "BLOCKED"
                if nested_rejected
                else "PASS"
                if code == 0 and response and all(item["ok"] for item in response["results"])
                else "FAIL",
                "read_job_core_status": "PASS"
                if response and all(item["ok"] for item in response["results"])
                else "FAIL",
                "com_python_launch_status": "BLOCKED"
                if nested_rejected
                else "PASS"
                if code == 0
                else "FAIL",
                "native_code": code,
                "version": context["native_version"],
                "job_result": response,
                "output_tail": messages,
                "scope": "Original PowerFactory rejects nested ComPython execution from an already running external Python script. The read job core is separately checked using the existing native application. Interactive GUI attachment was not tested.",
            }
            (directory / "embedded-smoke.json").write_text(
                json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8"
            )
            print(
                json.dumps(
                    {"status": result["status"], "file": str(directory / "embedded-smoke.json")}
                ),
                flush=True,
            )
            return int(result["status"] != "PASS")
        finally:
            session.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--worker")
    args = parser.parse_args()
    if args.worker:
        raise SystemExit(worker(args.worker))
    directory = root / "runs" / ("embedded-" + uuid.uuid4().hex[:12])
    directory.mkdir()
    try:
        result = subprocess.run(
            [sys.executable, str(Path(__file__).resolve()), "--worker", str(directory)],
            timeout=90,
            env={**os.environ, "PYTHONIOENCODING": "utf-8"},
        )
        raise SystemExit(result.returncode)
    except subprocess.TimeoutExpired:
        (directory / "embedded-smoke.json").write_text(
            json.dumps(
                {"status": "BLOCKED", "reason": "Native embedded smoke exceeded 90 seconds"}
            ),
            encoding="utf-8",
        )
        raise SystemExit(1) from None
