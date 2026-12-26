"""Create a fresh, local SQLite workspace owned by this bridge."""

import json
import os
import uuid
from pathlib import Path

from .errors import BridgeError

MARKER = ".pfbridge-workspace.json"


def local_path(value: str) -> Path:
    path = Path(value).expanduser().resolve()
    if str(path).startswith("\\\\"):
        raise BridgeError("WORKSPACE_DENIED", "A local workspace directory is required")
    if os.name == "nt":
        import ctypes

        if ctypes.windll.kernel32.GetDriveTypeW(str(path.anchor)) == 4:
            raise BridgeError("WORKSPACE_DENIED", "Mapped network drives are not allowed")
    return path


def initialize(value: str) -> dict:
    path = local_path(value)
    if path.exists() and any(path.iterdir()):
        raise BridgeError("WORKSPACE_NOT_EMPTY", "Initialize an empty directory")
    path.mkdir(parents=True, exist_ok=True)
    record = {
        "schema": 1,
        "workspace_id": uuid.uuid4().hex,
        "path": str(path),
        "purpose": "isolated-offline-synthetic-or-copy",
    }
    (path / MARKER).write_text(json.dumps(record, indent=2), encoding="utf-8")
    return record


def validate(value: str) -> tuple[Path, dict]:
    path = local_path(value)
    try:
        record = json.loads((path / MARKER).read_text(encoding="utf-8"))
        if record["schema"] != 1 or Path(record["path"]).resolve() != path:
            raise ValueError("Workspace marker does not match this directory")
        if not isinstance(record["workspace_id"], str) or len(record["workspace_id"]) != 32:
            raise ValueError("Invalid workspace identifier")
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise BridgeError(
            "WORKSPACE_DENIED", "Use pfbridge workspace-init on an empty local directory"
        ) from exc
    return path, record
