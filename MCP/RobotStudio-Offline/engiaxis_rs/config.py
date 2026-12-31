"""Local settings and path rules shared by public transports."""

import json
import os
from pathlib import Path
from typing import Any

VERSION = "0.3.0"
EXPECTED_BUILD = "25.3.11371.0"


def settings(root: Path) -> dict[str, Any]:
    path = Path(os.environ.get("ENGIAXIS_RS_SETTINGS", str(root / "local-settings.json")))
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
    return value


def installation(root: Path) -> Path:
    explicit = os.environ.get("ROBOTSTUDIO_ROOT")
    if explicit:
        return Path(explicit)
    try:
        return Path(settings(root)["robotstudio_root"])
    except FileNotFoundError:
        raise ValueError("Set ROBOTSTUDIO_ROOT or install local settings first") from None
