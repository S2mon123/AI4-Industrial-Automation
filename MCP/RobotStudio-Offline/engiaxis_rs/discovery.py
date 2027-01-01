"""Passive, bounded installation discovery. Never scan controller networks."""

import os
from pathlib import Path
from typing import Any

from .environment import file_version

EXPECTED_BUILD = "25.3.11371.0"


class DiscoveryError(ValueError):
    def __init__(self, code: str, message: str, candidates: list[dict[str, Any]] | None = None):
        super().__init__(message)
        self.code = code
        self.candidates = candidates or []


def normalize_root(value: str | Path) -> Path:
    path = Path(str(value).strip().strip('"'))
    if not path.is_absolute() or str(path).startswith(("\\\\", "//")):
        raise DiscoveryError("INVALID_INSTALLATION", "Use an absolute local ABB installation path")
    if path.name.casefold() == "robotstudio.exe":
        path = path.parent
    if path.name.casefold() == "bin":
        path = path.parent
    return path.resolve()


def validate_root(value: str | Path) -> Path:
    root = normalize_root(value)
    build = file_version(root / "Bin/RobotStudio.exe")
    if not build:
        raise DiscoveryError(
            "ROBOTSTUDIO_NOT_FOUND", "RobotStudio.exe was not found at the selected installation"
        )
    if build != EXPECTED_BUILD:
        raise DiscoveryError(
            "UNSUPPORTED_BUILD",
            f"Build {build} is not enabled by this net48 candidate; expected {EXPECTED_BUILD}",
        )
    return root


def registry_roots() -> list[Path]:
    if os.name != "nt":
        return []
    import winreg

    found: list[Path] = []
    for hive in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
        for view in (winreg.KEY_WOW64_64KEY, winreg.KEY_WOW64_32KEY):
            try:
                with winreg.OpenKey(
                    hive,
                    r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall",
                    0,
                    winreg.KEY_READ | view,
                ) as uninstall:
                    for index in range(min(winreg.QueryInfoKey(uninstall)[0], 2048)):
                        try:
                            with winreg.OpenKey(
                                uninstall, winreg.EnumKey(uninstall, index)
                            ) as item:
                                name = str(winreg.QueryValueEx(item, "DisplayName")[0])
                                if "robotstudio" not in name.casefold():
                                    continue
                                for key in ("InstallLocation", "DisplayIcon"):
                                    try:
                                        value = (
                                            str(winreg.QueryValueEx(item, key)[0])
                                            .split(",")[0]
                                            .strip('"')
                                        )
                                        found.append(normalize_root(value))
                                    except (OSError, ValueError):
                                        pass
                        except OSError:
                            continue
            except OSError:
                continue
    return found


def candidates() -> list[dict[str, str | None]]:
    roots = registry_roots()
    for key in ("ProgramFiles", "ProgramFiles(x86)"):
        base = os.environ.get(key)
        if base:
            roots.extend(
                Path(base, "ABB", name)
                for name in ("RobotStudio 2025", "RobotStudio 2026", "RobotStudio")
            )
    unique = {os.path.normcase(str(root)): root for root in roots}
    return [
        {"installation": str(root), "build": file_version(root / "Bin/RobotStudio.exe")}
        for root in unique.values()
        if (root / "Bin/RobotStudio.exe").is_file()
    ]


def resolve_installation(explicit: str | Path | None = None, configured: str | None = None) -> Path:
    # An explicitly selected invalid installation must never silently fall back.
    for value in (explicit, os.environ.get("ROBOTSTUDIO_ROOT"), configured):
        if value:
            return validate_root(value)
    entries = candidates()
    enabled = [entry for entry in entries if entry["build"] == EXPECTED_BUILD]
    if len(enabled) == 1:
        return Path(str(enabled[0]["installation"]))
    if len(enabled) > 1:
        raise DiscoveryError(
            "AMBIGUOUS_INSTALLATION",
            "Several compatible installations found; select ROBOTSTUDIO_ROOT",
            entries,
        )
    raise DiscoveryError(
        "ROBOTSTUDIO_NOT_FOUND",
        "No enabled installation found; select an installed 2025.3 Build 25.3.11371.0 root",
        entries,
    )
