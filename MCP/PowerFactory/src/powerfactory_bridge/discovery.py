"""Installation discovery and PE inspection without executing vendor code."""

import os
import shutil
import struct
import subprocess
import sys
from pathlib import Path

from .errors import BridgeError


def pe_bits(file: Path) -> int | None:
    try:
        with file.open("rb") as stream:
            if stream.read(2) != b"MZ":
                return None
            stream.seek(0x3C)
            offset = struct.unpack("<I", stream.read(4))[0]
            stream.seek(offset)
            if stream.read(4) != b"PE\x00\x00":
                return None
            machine = struct.unpack("<H", stream.read(2))[0]
            return {0x8664: 64, 0x14C: 32}.get(machine)
    except (OSError, struct.error):
        return None


def registry_candidates():
    if sys.platform != "win32":
        return []
    import winreg

    found = []
    for hive in [winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE]:
        for key_path in [
            r"Software\Microsoft\Windows\CurrentVersion\Uninstall",
            r"Software\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall",
        ]:
            try:
                with winreg.OpenKey(hive, key_path) as key:
                    for index in range(winreg.QueryInfoKey(key)[0]):
                        try:
                            with winreg.OpenKey(key, winreg.EnumKey(key, index)) as entry:
                                name = winreg.QueryValueEx(entry, "DisplayName")[0]
                                if "powerfactory" in name.lower():
                                    found.append(
                                        Path(winreg.QueryValueEx(entry, "InstallLocation")[0])
                                    )
                        except OSError:
                            continue
            except OSError:
                continue
    return found


def installations(explicit: str | None = None) -> list[dict]:
    candidates = []
    if explicit:
        candidates.append(Path(explicit).expanduser())
    else:
        candidates.extend(registry_candidates())
        roots = [Path(v) for k in ["ProgramFiles", "ProgramFiles(x86)"] if (v := os.getenv(k))]
        if sys.platform == "win32":
            roots.extend(Path(f"{letter}:/") for letter in "CDEFGHIJKLMNOPQRSTUVWXYZ")
        for root in roots:
            if not root.is_dir():
                continue
            for pattern in ["DIgSILENT/PowerFactory*", "DIgSILENT PowerFactory*", "PowerFactory*"]:
                candidates.extend(root.glob(pattern))
    found = {}
    for candidate in candidates:
        if candidate.name.lower() == "powerfactory.exe":
            candidate = candidate.parent
        root = candidate.resolve()
        if not (root / "PowerFactory.exe").is_file():
            continue
        versions = sorted(
            p.name for p in (root / "Python").glob("*") if (p / "powerfactory.pyd").is_file()
        )
        found[str(root).casefold()] = {
            "install_dir": str(root),
            "executable": str(root / "PowerFactory.exe"),
            "bits": pe_bits(root / "PowerFactory.exe"),
            "python_modules": versions,
        }
    return sorted(found.values(), key=lambda item: item["install_dir"])


def select_installation(explicit: str | None = None) -> Path:
    found = installations(explicit)
    if not found:
        raise BridgeError("INSTALLATION_NOT_FOUND", "Set install_dir or PF_INSTALL_DIR")
    if len(found) != 1:
        raise BridgeError(
            "INSTALLATION_AMBIGUOUS",
            "Select install_dir explicitly",
            details={"installations": found},
        )
    return Path(found[0]["install_dir"])


def inspect_python(executable: str) -> dict:
    resolved = shutil.which(executable) or executable
    if Path(resolved).resolve() == Path(sys.executable).resolve():
        return {
            "version": list(sys.version_info[:3]),
            "bits": struct.calcsize("P") * 8,
            "executable": sys.executable,
        }
    code = "import json,struct,sys; print(json.dumps({'version':list(sys.version_info[:3]),'bits':struct.calcsize('P')*8,'executable':sys.executable}))"
    try:
        result = subprocess.run(
            [executable, "-I", "-c", code],
            capture_output=True,
            text=True,
            timeout=30,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        import json

        return json.loads(result.stdout)
    except (OSError, ValueError, subprocess.TimeoutExpired) as exc:
        raise BridgeError("PYTHON_NOT_FOUND", str(exc)) from exc
