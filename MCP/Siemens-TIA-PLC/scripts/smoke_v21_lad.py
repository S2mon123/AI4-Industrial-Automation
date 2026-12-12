"""Build a fresh V21 project and verify native evidence; keep output for review."""
import argparse
import json
from pathlib import Path
import re
import subprocess
import tempfile

cli = argparse.ArgumentParser()
cli.add_argument("exe", type=Path)
cli.add_argument("plan", type=Path)
args = cli.parse_args()
root = Path(tempfile.mkdtemp(prefix="V21-DEMO-"))
print(root, flush=True)
for mode, directory in [("--lad-render","source"),("--lad-build","engineering")]:
    subprocess.run([args.exe.resolve(), mode, args.plan.resolve(), root/directory], check=True)
report = json.loads((root/"engineering/report.json").read_text(encoding="utf-8-sig"))
if report["status"] != "saved" or report["seed"] is not None:
    raise RuntimeError("Fresh project was not saved")
for key in ("softwareCompile","hardwareCompile"):
    if not re.search(r"\berrors=0\b", report[key].splitlines()[0]):
        raise RuntimeError(report[key])
plan = json.loads(args.plan.read_text(encoding="utf-8-sig"))
if len(report["tagReadback"]) != len(plan["tags"]) or not report["readback"]:
    raise RuntimeError("Incomplete native readback")
for block in report["readback"]:
    if not block["normalizedBodyMatches"] or not Path(block["file"]).is_file():
        raise RuntimeError(block)
if not list((root/"engineering/project").rglob("*.ap21")):
    raise RuntimeError("Missing standalone project")
print("PASS", root/"engineering/report.json")
