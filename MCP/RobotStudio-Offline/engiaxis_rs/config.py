"""Local settings and path rules shared by public transports."""

import json
import os
from pathlib import Path
from typing import Any

from .discovery import resolve_installation

VERSION = "0.3.1"
EXPECTED_BUILD = "25.3.11371.0"


def settings_path(root: Path) -> Path:
    path = Path(os.environ.get("ENGIAXIS_RS_SETTINGS", str(root / "local-settings.json")))
    if not path.is_absolute() or str(path).startswith(("\\\\", "//")):
        raise ValueError("ENGIAXIS_RS_SETTINGS must be an absolute local configuration path")
    return path.resolve()


def settings(root: Path) -> dict[str, Any]:
    path = settings_path(root)
    value = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(value, dict):
        raise ValueError("Local settings must be an object")
    port = value.get("port")
    if isinstance(port, bool) or not isinstance(port, int) or not 1024 <= port <= 65535:
        raise ValueError("Invalid local IPC port")
    if not isinstance(value.get("token"), str) or len(value["token"]) < 32:
        raise ValueError("Invalid local IPC credential")
    for key in ("workspace", "runtime_workspace", "robotstudio_root"):
        if not isinstance(value.get(key), str) or not Path(value[key]).is_absolute():
            raise ValueError(f"{key} must be an absolute local path")
        if value[key].startswith(("\\\\", "//")):
            raise ValueError("Network paths are not supported")
        cursor = Path(value[key])
        for parent in (cursor, *cursor.parents):
            if parent.exists() and (
                parent.is_symlink() or bool(getattr(parent.stat(), "st_file_attributes", 0) & 0x400)
            ):
                raise ValueError("Reparse paths are not supported")
    if not isinstance(value.get("allow_offline_writes", False), bool):
        raise ValueError("allow_offline_writes must be a boolean")
    value.setdefault("allow_offline_writes", False)
    return value


def installation(root: Path) -> Path:
    configured = None
    try:
        data = json.loads(settings_path(root).read_text(encoding="utf-8-sig"))
        configured = data.get("robotstudio_root") if isinstance(data, dict) else None
    except FileNotFoundError:
        pass
    return resolve_installation(configured=configured)
