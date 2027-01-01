import ctypes
import os
from pathlib import Path
from typing import Any


def file_version(path):
    class FixedInfo(ctypes.Structure):
        _fields_ = [
            (name, ctypes.c_uint32)
            for name in (
                "signature",
                "struct_version",
                "file_ms",
                "file_ls",
                "product_ms",
                "product_ls",
                "mask",
                "flags",
                "os",
                "type",
                "subtype",
                "date_ms",
                "date_ls",
            )
        ]

    if os.name != "nt" or not Path(path).is_file():
        return None
    api = ctypes.windll.version
    size = api.GetFileVersionInfoSizeW(str(path), None)
    if not size:
        return None
    buffer = ctypes.create_string_buffer(size)
    if not api.GetFileVersionInfoW(str(path), 0, size, buffer):
        return None
    pointer = ctypes.c_void_p()
    length = ctypes.c_uint()
    if not api.VerQueryValueW(buffer, "\\", ctypes.byref(pointer), ctypes.byref(length)):
        return None
    fixed = ctypes.cast(pointer, ctypes.POINTER(FixedInfo)).contents
    return ".".join(
        str(x)
        for x in (
            fixed.file_ms >> 16,
            fixed.file_ms & 65535,
            fixed.file_ls >> 16,
            fixed.file_ls & 65535,
        )
    )


def inspect(root):
    root = Path(root)
    names = [
        "ABB.Robotics.RobotStudio.dll",
        "ABB.Robotics.RobotStudio.Stations.dll",
        "ABB.Robotics.RobotStudio.Environment.dll",
        "ABB.Robotics.Controllers.PC.dll",
        "ABB.Robotics.Math.dll",
    ]
    build = file_version(root / "Bin/RobotStudio.exe")
    assemblies = [dict(name=name, version=file_version(root / "Bin" / name)) for name in names]
    packages = Path(os.environ.get("PROGRAMDATA", Path.home().anchor + "ProgramData")) / "ABB"
    robotware = sorted(
        str(p)
        for base in ("DistributionPackages", "DistributionPackages2")
        for p in (packages / base).glob("ABB.RobotWare-*")
        if p.is_dir()
    )
    logs = list((packages / "RobotStudio/UsageLogs").glob("RobotStudio-*.rslog"))
    license_observation: dict[str, Any] = dict(
        source=None, level=None, features=None, warning=None, live=False
    )
    for latest in sorted(logs, key=lambda p: p.stat().st_mtime, reverse=True)[:20]:
        lines = latest.read_text(encoding="utf-8-sig", errors="replace").splitlines()
        headers = dict(
            line.split("=", 1)
            for line in lines[:100]
            if "=" in line and line.startswith(("AppVersion=", "InstallDir="))
        )
        if headers.get("AppVersion") != build or os.path.normcase(
            headers.get("InstallDir", "")
        ) != os.path.normcase(str(root)):
            continue
        license_observation["source"] = str(latest)
        license_observation["observed_file_mtime"] = latest.stat().st_mtime
        for line in lines:
            if line.startswith("LicenseLevel="):
                license_observation["level"] = line.partition("=")[2]
            if line.startswith("LicenseFeatures="):
                license_observation["features"] = line.partition("=")[2]
            if "网络许可证不可用" in line:
                license_observation["warning"] = line.split("|")[-1]
        break
    return dict(
        installation=str(root),
        build=build,
        expected_build="25.3.11371.0",
        sdk_matched=build == "25.3.11371.0" and all(x["version"] == build for x in assemblies),
        assemblies=assemblies,
        robotware=robotware,
        license_log_observation=license_observation,
        native_addin_loaded="NOT VERIFIED",
        controller_scan=False,
        network_connections=False,
        licensing={
            "native_station_runtime_requirement": "Applicable Premium permission",
            "log_is_live_entitlement_check": False,
            "entitlement_provenance_verified": False,
            "offline_planning_uses_abb_runtime": False,
        },
        enabled_native_build=build == "25.3.11371.0",
        higher_versions_automatically_supported=False,
    )
