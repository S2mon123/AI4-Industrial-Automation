"""Rebuild capability claims only from matching per-tool, per-version evidence."""

import hashlib
import json
import tomllib
from pathlib import Path

root = Path(__file__).resolve().parents[1]
version = tomllib.loads((root / "pyproject.toml").read_text())["project"]["version"]
source = root / "references/verification.json"
proof = json.loads(source.read_text(encoding="utf-8")) if source.exists() else {}
tools = json.loads((root / "tools.json").read_text(encoding="utf-8"))
records = proof.get("tools", {}) if proof.get("version") == version else {}
build = root / "prebuilt/EngiAxis.RobotStudio031.dll"
matching_build = proof.get("native_asset_sha256") == (
    hashlib.sha256(build.read_bytes()).hexdigest() if build.exists() else None
)
rows = []
for tool in tools:
    record = records.get(tool["name"], {})
    rows.append(
        {
            "name": tool["name"],
            "implemented": True,
            "native_test": record.get("native_test", "NOT RUN") if matching_build else "NOT RUN",
            "offline_test": record.get("offline_test", "NOT RUN"),
            "evidence": record.get("evidence"),
            "suite_desktop_test": "NOT RUN",
        }
    )
value = {
    "version": version,
    "scope": "local_virtual_only",
    "tools": rows,
    "native_build_matches_evidence": matching_build,
    "historical_native_version": "0.3.0",
    "suite_desktop_acceptance": "NOT RUN",
    "continuous_collision_certification": False,
}
(root / "capabilities.json").write_text(json.dumps(value, indent=2) + "\n", encoding="utf-8")
