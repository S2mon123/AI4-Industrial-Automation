"""EngiAxis flat-prebuilt integrity manifest; hashes are not signatures."""

import hashlib
import json
from pathlib import Path

from .config import VERSION


def verify(root: Path) -> None:
    spec = json.loads((root / "bridge.json").read_text(encoding="utf-8"))
    if spec["version"] != VERSION:
        raise ValueError("Bridge version mismatch")

    def digest(path: Path) -> str:
        return hashlib.sha256(path.read_bytes()).hexdigest()

    if digest(root / "tools.json") != spec["tools_sha256"]:
        raise ValueError("Tools contract hash mismatch")
    actual = {p.name for p in (root / "prebuilt").iterdir() if p.is_file()}
    if actual != set(spec["sha256"]):
        raise ValueError("Unexpected or missing prebuilt assets")
    for name, expected in spec["sha256"].items():
        if Path(name).name != name or any(x in name for x in ("/", "\\", "..")):
            raise ValueError("Unsafe prebuilt asset name")
        if digest(root / "prebuilt" / name) != expected:
            raise ValueError("Bridge asset hash mismatch: " + name)
