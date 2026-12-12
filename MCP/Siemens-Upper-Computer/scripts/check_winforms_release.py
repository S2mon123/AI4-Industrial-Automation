"""Check a framework-dependent WinForms release without launching it."""
import argparse
import json
from pathlib import Path
import re
import shutil
import struct
import subprocess
import sys


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def executable_arch(path):
    with path.open("rb") as stream:
        if stream.read(2) != b"MZ":
            raise ValueError("file is not a Windows executable")
        stream.seek(0x3C)
        offset_data = stream.read(4)
        if len(offset_data) != 4:
            raise ValueError("incomplete Windows executable header")
        stream.seek(struct.unpack("<I", offset_data)[0])
        if stream.read(4) != b"PE\0\0":
            raise ValueError("invalid Windows PE header")
        machine = struct.unpack("<H", stream.read(2))[0]
    architectures = {0x8664: "x64", 0x14C: "x86", 0xAA64: "arm64"}
    return architectures.get(machine, f"unknown ({machine:x})")


def check(executable, dotnet):
    executable = executable.resolve(strict=True)
    runtime_config = executable.with_suffix(".runtimeconfig.json")
    dependency_config = executable.with_suffix(".deps.json")
    runtime = read_json(runtime_config)["runtimeOptions"]
    deps = read_json(dependency_config)
    framework_specs = runtime.get("frameworks") or ([runtime["framework"]] if "framework" in runtime else [])
    architecture = executable_arch(executable)
    targets = deps["targets"][deps["runtimeTarget"]["name"]]
    libraries = {Path(name).name for target in targets.values() for name in target.get("runtime", {})}
    missing_files = sorted(name for name in libraries if not (executable.parent / name).is_file())
    launcher = shutil.which(dotnet)
    installed = []
    result = None
    installed_architecture = None
    if launcher:
        installed_architecture = executable_arch(Path(launcher))
        result = subprocess.run([launcher, "--list-runtimes"], capture_output=True, text=True, timeout=20)
        if result.returncode == 0:
            installed = [(m[1], m[2]) for line in result.stdout.splitlines()
                         if (m := re.match(r"(\S+)\s+(\d+\.\d+\.\d+)\s+\[", line))]
    outcomes = []
    for framework in framework_specs:
        major, minor, patch = map(int, framework["version"].split(".")[:3])
        compatible = [ver for name, ver in installed if name == framework["name"]
                      and tuple(map(int, ver.split(".")[:2])) == (major, minor)
                      and int(ver.split(".")[2]) >= patch]
        outcomes.append({**framework, "matching_runtime": compatible})
    ok = not missing_files and (not framework_specs or (
        architecture == installed_architecture and all(f["matching_runtime"] for f in outcomes)
    ))
    return {"application": str(executable), "architecture": architecture, "dotnet": launcher,
            "dotnet_architecture": installed_architecture, "frameworks": outcomes,
            "missing_runtime_files": missing_files, "ready": ok}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("executable", type=Path)
    parser.add_argument("--dotnet", default="dotnet")
    args = parser.parse_args()
    try:
        report = check(args.executable, args.dotnet)
    except (OSError, ValueError, KeyError, struct.error, subprocess.TimeoutExpired) as exc:
        print(f"Release check failed: {exc}", file=sys.stderr)
        return 1
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["ready"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
