"""Link this file from a native ComPython object to inspect its current project."""

import sys
from pathlib import Path

import powerfactory

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root / "src"))
from powerfactory_bridge.embedded import run_job  # noqa: E402

run_job(
    root / "examples" / "in_app_job.json",
    root / "runs" / "in-app-result.json",
    app=powerfactory.GetApplication(),
)
