"""Create private user-scoped settings without loading ABB or changing licenses."""

import hashlib
import json
import os
import secrets
import socket
import subprocess
import tempfile
from pathlib import Path
from typing import Any

from .discovery import EXPECTED_BUILD, resolve_installation
from .environment import inspect


def local_path(value: str | Path) -> Path:
    path = Path(value)
    if not path.is_absolute() or str(path).startswith(("\\\\", "//")):
        raise ValueError("An absolute local path is required")
    for parent in (path, *path.parents):
        if parent.exists() and (
            parent.is_symlink() or bool(getattr(parent.stat(), "st_file_attributes", 0) & 0x400)
        ):
            raise ValueError("Reparse paths are not supported")
    return path.resolve()


def user_runtime(module: Path) -> Path:
    suffix = hashlib.sha256(str(module.resolve()).encode()).hexdigest()[:12]
    for base in (os.environ.get("LOCALAPPDATA"), tempfile.gettempdir()):
        if base:
            candidate = Path(base) / "EngiAxis" / "RobotStudio" / "0.3.1" / suffix
            if str(candidate).isascii():
                return local_path(candidate)
    raise ValueError(
        "ASCII_RUNTIME_REQUIRED: select a writable ASCII directory with -RuntimeWorkspace; this RW6 candidate cannot use a Unicode system directory"
    )


def choose_port(requested: int, previous: dict[str, Any]) -> int:
    if requested == 0 and type(previous.get("port")) is int and 1024 <= previous["port"] <= 65535:
        return previous["port"]
    if not 0 <= requested <= 65535 or 0 < requested < 1024:
        raise ValueError("Port must be 0 (automatic) or 1024-65535")
    with socket.socket() as probe:
        if os.name == "nt":
            probe.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        probe.bind(("127.0.0.1", requested))
        return probe.getsockname()[1]


def prepare(
    module: Path,
    output: Path,
    installation: str | None = None,
    workspace: str | None = None,
    runtime: str | None = None,
    port: int = 0,
    allow_writes: bool | None = None,
) -> dict[str, Any]:
    output = local_path(output)
    old: dict[str, Any] = (
        json.loads(output.read_text(encoding="utf-8-sig")) if output.exists() else {}
    )
    root = resolve_installation(explicit=installation, configured=old.get("robotstudio_root"))
    environment = inspect(root)
    if not environment["sdk_matched"]:
        raise ValueError(
            "SDK_MISMATCH: the installed Station assemblies do not match " + EXPECTED_BUILD
        )
    work = local_path(workspace or old.get("workspace") or module / "workspace")
    run = local_path(runtime or old.get("runtime_workspace") or user_runtime(module))
    if not str(run).isascii():
        raise ValueError("ASCII_RUNTIME_REQUIRED: select a writable ASCII runtime directory")
    if work == run or work in run.parents or run in work.parents:
        raise ValueError(
            "Workspace and controller runtime must be separate sibling/independent directories"
        )
    credential = old.get("token") or secrets.token_urlsafe(32)
    if not isinstance(credential, str) or len(credential) < 32:
        raise ValueError("Invalid existing local credential")
    permission = old.get("allow_offline_writes", False) if allow_writes is None else allow_writes
    if not isinstance(permission, bool):
        raise ValueError("allow_offline_writes must be boolean")
    return {
        "schema_version": 1,
        "port": choose_port(port, old),
        "token": credential,
        "workspace": str(work),
        "runtime_workspace": str(run),
        "robotstudio_root": str(root),
        "robotware_media": old.get("robotware_media"),
        "allow_offline_writes": permission,
    }


def write_private(path: Path, value: dict[str, Any]) -> None:
    path = local_path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    # Atomic file replacement; caller applies Windows user-only ACL before the Add-In is installed.
    temporary = path.with_name(path.name + ".pending-" + secrets.token_hex(6))
    try:
        temporary.touch(exist_ok=False)
        if os.name == "nt":
            identity = subprocess.run(
                ["whoami"], capture_output=True, text=True, check=True
            ).stdout.strip()
            result = subprocess.run(
                ["icacls.exe", str(temporary), "/inheritance:r", "/grant:r", identity + ":(F)"],
                capture_output=True,
            )
            if result.returncode:
                raise OSError(
                    "Cannot restrict the private configuration ACL; no credentials written"
                )
        else:
            temporary.chmod(0o600)
        with temporary.open("w", encoding="utf-8", newline="\n") as stream:
            json.dump(value, stream, ensure_ascii=False, indent=2)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)
