"""Explicit, portable configuration without per-machine installation paths."""

import json
import math
import os
import sys
from dataclasses import asdict, dataclass, fields
from pathlib import Path

from .errors import BridgeError


@dataclass(frozen=True)
class Config:
    install_dir: str | None = None
    python_executable: str = sys.executable
    workspace: str | None = None
    allow_write: bool = False
    username: str | None = None
    timeout_seconds: float = 60.0
    artifact_root: str = "runs"
    temporary_root: str | None = None

    def __post_init__(self):
        for name in ["install_dir", "workspace", "username", "temporary_root"]:
            value = getattr(self, name)
            if value is not None and (not isinstance(value, str) or not value.strip()):
                raise BridgeError("CONFIG_ERROR", f"{name} must be a nonempty string or null")
        for name in ["python_executable", "artifact_root"]:
            if not isinstance(getattr(self, name), str) or not getattr(self, name).strip():
                raise BridgeError("CONFIG_ERROR", f"{name} must be a nonempty string")
        if type(self.allow_write) is not bool:
            raise BridgeError("CONFIG_ERROR", "allow_write must be a JSON boolean")
        if (
            isinstance(self.timeout_seconds, bool)
            or not isinstance(self.timeout_seconds, (int, float))
            or not math.isfinite(self.timeout_seconds)
            or not 1 <= self.timeout_seconds <= 600
        ):
            raise BridgeError("CONFIG_ERROR", "timeout_seconds must be between 1 and 600")
        if self.allow_write and not self.workspace:
            raise BridgeError("CONFIG_ERROR", "Writes require an explicitly initialized workspace")

    def as_dict(self):
        return asdict(self)

    @classmethod
    def load(cls, path: str | None = None):
        filename = path or os.environ.get("PFBRIDGE_CONFIG")
        data = {}
        if filename:
            try:
                config_path = Path(filename).expanduser().resolve(strict=True)
                data = json.loads(config_path.read_text(encoding="utf-8-sig"))
                if not isinstance(data, dict):
                    raise ValueError("Configuration must be an object")
                for key in [
                    "workspace",
                    "artifact_root",
                    "install_dir",
                    "python_executable",
                    "temporary_root",
                ]:
                    if data.get(key):
                        value = Path(data[key]).expanduser()
                        if not value.is_absolute():
                            data[key] = str(config_path.parent / value)
            except (OSError, ValueError, TypeError) as exc:
                raise BridgeError("CONFIG_ERROR", str(exc)) from exc
        unknown = set(data) - {f.name for f in fields(cls)}
        if unknown:
            raise BridgeError("CONFIG_ERROR", f"Unknown settings: {sorted(unknown)}")
        if os.environ.get("PF_INSTALL_DIR"):
            data.setdefault("install_dir", os.environ["PF_INSTALL_DIR"])
        if os.environ.get("PF_PYTHON_EXECUTABLE"):
            data.setdefault("python_executable", os.environ["PF_PYTHON_EXECUTABLE"])
        return cls(**data)
