"""Lock only owned flat native assets in the existing Suite manifest format."""

import hashlib
import json
import tomllib
from pathlib import Path

root = Path(__file__).resolve().parents[1]
# Git and source bundles use LF. Hash exactly the bytes that a clean checkout gets.
tools_path = root / "tools.json"
tools_path.write_bytes(tools_path.read_text(encoding="utf-8").encode("utf-8"))
expected = {
    "EngiAxis.RobotStudio031.dll",
    "EngiAxis.OfflineBootstrap031.dll",
    "VcProvisioner.exe",
    "VcProvisioner.exe.config",
}
actual = {p.name for p in (root / "prebuilt").iterdir() if p.is_file()}
if actual != expected:
    raise SystemExit(f"Unexpected prebuilt content: {actual ^ expected}")
spec = {
    "version": tomllib.loads((root / "pyproject.toml").read_text())["project"]["version"],
    "platform": "win-x64/net48",
    "executable": "EngiAxis.RobotStudio031.dll",
    "packages": {},
    "sha256": {
        n: hashlib.sha256((root / "prebuilt" / n).read_bytes()).hexdigest()
        for n in sorted(expected)
    },
    "tools_sha256": hashlib.sha256((root / "tools.json").read_bytes()).hexdigest(),
    "vendor_binaries_bundled": False,
}
(root / "bridge.json").write_text(json.dumps(spec, indent=2) + "\n", encoding="utf-8")
