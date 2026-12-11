"""Inspect the locally installed upper-computer development tools and project files."""
import argparse
from importlib.metadata import PackageNotFoundError, version
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
from xml.etree import ElementTree as ET


def invoke(executable, *arguments):
    result = subprocess.run(
        [str(executable), *arguments], text=True, capture_output=True, timeout=12,
        encoding="utf-8", errors="replace",
    )
    if result.returncode:
        raise RuntimeError(f"{Path(executable).name} returned {result.returncode}.")
    return result.stdout.strip()


def installed_package(name):
    try:
        return version(name)
    except PackageNotFoundError:
        return None


def dotnet_environment():
    executable = shutil.which("dotnet")
    if not executable:
        return {"path": None, "sdks": [], "desktop_runtimes": [], "sdk_10_or_newer_detected": False}
    try:
        sdks = invoke(executable, "--list-sdks").splitlines()
        runtimes = [line for line in invoke(executable, "--list-runtimes").splitlines()
                    if line.startswith("Microsoft.WindowsDesktop.App ")]
        recent_sdk = any(line.split(".", 1)[0].isdigit() and int(line.split(".", 1)[0]) >= 10 for line in sdks)
        return {"path": executable, "sdks": sdks, "desktop_runtimes": runtimes, "sdk_10_or_newer_detected": recent_sdk}
    except (OSError, RuntimeError, subprocess.TimeoutExpired) as exc:
        return {"path": executable, "error": str(exc)}


def visual_studio_environment():
    lookup = shutil.which("vswhere.exe")
    if not lookup and os.environ.get("ProgramFiles(x86)"):
        candidate = Path(os.environ["ProgramFiles(x86)"]) / "Microsoft Visual Studio" / "Installer" / "vswhere.exe"
        if candidate.is_file():
            lookup = candidate
    if not lookup:
        return {"detection": "vswhere_not_found", "installations": []}
    args = ("-products", "*", "-prerelease", "-format", "json", "-utf8")
    try:
        products = json.loads(invoke(lookup, *args))
        workloads = {item["instanceId"] for item in json.loads(invoke(
            lookup, *args, "-requires", "Microsoft.VisualStudio.Workload.ManagedDesktop"
        ))}
        return {"detection": "vswhere", "installations": [
            {"name": product["displayName"], "version": product["installationVersion"],
             "desktop_workload": product["instanceId"] in workloads} for product in products
        ]}
    except (OSError, ValueError, KeyError, RuntimeError, subprocess.TimeoutExpired) as exc:
        return {"detection": "vswhere_error", "error": str(exc)}


def read_project_environment(profile):
    app = profile.get("app") or {}
    report = {}
    source = app.get("source_project")
    if source:
        project = Path(source)
        try:
            root = ET.parse(project).getroot()
            tag = lambda name: root.findall(f".//{{*}}{name}")
            report["project"] = {
                "path": str(project), "target_frameworks": [n.text for name in ("TargetFramework", "TargetFrameworks") for n in tag(name)],
                "windows_forms": any((n.text or "").strip().casefold() == "true" for n in tag("UseWindowsForms")),
                "nuget": [{"name": n.get("Include"), "version": n.get("Version") or n.findtext("{*}Version")}
                          for n in tag("PackageReference")],
                "local_references": [{"name": n.get("Include"), "hint_path": n.findtext("{*}HintPath"),
                    "exists": ((project.parent / n.findtext("{*}HintPath")).is_file()
                               if "$(" not in n.findtext("{*}HintPath") else None)}
                    for n in tag("Reference") if n.findtext("{*}HintPath")],
            }
        except (OSError, ET.ParseError) as exc:
            report["project"] = {"path": str(project), "error": str(exc)}
    release = app.get("release_executable")
    if release:
        executable = Path(release)
        config = executable.with_suffix(".runtimeconfig.json")
        try:
            settings = json.loads(config.read_text(encoding="utf-8-sig"))["runtimeOptions"]
            report["release"] = {"path": str(executable), "executable_exists": executable.is_file(),
                                 "runtime_config": str(config), "runtime_options": settings}
        except (OSError, ValueError, KeyError) as exc:
            report["release"] = {"path": str(executable), "error": str(exc)}
    return report


def load_project_profile(path):
    profile = json.loads(path.read_text(encoding="utf-8-sig"))
    app = profile.get("app") or {}
    for key in ("source_project", "release_executable"):
        if app.get(key):
            app[key] = str((path.parent / app[key]).resolve())
    return profile


def report(profile):
    return {
        "os": platform.system(), "architecture": platform.machine(),
        "python": {"interpreter": sys.executable, "version": platform.python_version(),
                   "packages": {name: installed_package(name) for name in ("mcp", "pymodbus")}},
        "dotnet": dotnet_environment(), "visual_studio": visual_studio_environment(),
        "application": read_project_environment(profile),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", type=Path)
    args = parser.parse_args()
    profile = load_project_profile(args.profile) if args.profile else {}
    print(json.dumps(report(profile), ensure_ascii=False, indent=2))
