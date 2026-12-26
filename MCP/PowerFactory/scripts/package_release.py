"""Build explicit source/offline archives without vendor or machine-local files."""

import argparse
import ast
import hashlib
import json
import shutil
import subprocess
import sys
import zipfile
from email.parser import BytesParser
from pathlib import Path


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", default="dist")
    parser.add_argument("--skip-build", action="store_true")
    parser.add_argument("--wheelhouse")
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    initializer = ast.parse(
        (root / "src/powerfactory_bridge/__init__.py").read_text(encoding="utf-8")
    )
    version = next(
        ast.literal_eval(node.value)
        for node in initializer.body
        if isinstance(node, ast.Assign)
        and any(
            isinstance(target, ast.Name) and target.id == "__version__" for target in node.targets
        )
    )
    output = (root / args.output).resolve()
    output.mkdir(parents=True, exist_ok=True)
    if not args.skip_build:
        subprocess.run(
            [sys.executable, "-m", "build", "--no-isolation", "--outdir", str(output)],
            cwd=root,
            check=True,
        )
    wheel = output / f"powerfactory_bridge-{version}-py3-none-any.whl"
    if not wheel.is_file():
        raise SystemExit("Build the project wheel first")
    wheelhouse = Path(args.wheelhouse).resolve() if args.wheelhouse else root / "wheelhouse"
    wheelhouse.mkdir(exist_ok=True)
    shutil.copy2(wheel, wheelhouse / wheel.name)
    dependencies = []
    for file in sorted(wheelhouse.glob("*.whl")):
        with zipfile.ZipFile(file) as archive:
            name = next(n for n in archive.namelist() if n.endswith(".dist-info/METADATA"))
            metadata = BytesParser().parsebytes(archive.read(name))
        dependencies.append(
            {
                "name": metadata["Name"],
                "version": metadata["Version"],
                "file": file.name,
                "sha256": sha256(file),
                "license": metadata.get("License-Expression")
                or metadata.get("License")
                or "See wheel metadata",
            }
        )
    if not any(p["name"].lower() == "mcp" for p in dependencies):
        raise SystemExit(
            "Download runtime dependencies into wheelhouse before creating the offline release"
        )
    lock = ["# CPython 3.12 Windows x64 runtime dependency lock"]
    for package in dependencies:
        extra = "[mcp]" if package["name"] == "powerfactory-bridge" else ""
        lock.append(
            f"{package['name']}{extra}=={package['version']} --hash=sha256:{package['sha256']}"
        )
    (root / "requirements-lock.txt").write_text("\n".join(lock) + "\n", encoding="utf-8")
    (root / "docs" / "dependencies.json").write_text(
        json.dumps(dependencies, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    included = []
    for directory in [
        "src",
        "scripts",
        "tests",
        "docs",
        "skills",
        "examples",
        "integration",
        ".codex-plugin",
    ]:
        for file in (root / directory).rglob("*"):
            if (
                file.is_file()
                and "__pycache__" not in file.parts
                and not any(part.endswith(".egg-info") for part in file.parts)
                and file.suffix not in [".pyc", ".log"]
            ):
                included.append(file)
    included.extend(
        root / name
        for name in [
            "README.md",
            "AGENTS.md",
            "pyproject.toml",
            ".gitignore",
            "LICENSE",
            "requirements-lock.txt",
            "requirements.txt",
            "runtime-requirements-lock.txt",
            "start_mcp.py",
            "cli.py",
            "module.json",
            "tools.json",
            "SKILL.md",
            "icon.svg",
        ]
    )
    if (root / ".mcp.json").is_file():
        included.append(root / ".mcp.json")
    # Only selected, generated synthetic evidence is placed under docs/evidence.
    forbidden_suffixes = {".pyd", ".dll", ".exe", ".pfd", ".dz", ".db", ".pdf"}
    for file in included:
        if file.suffix.lower() in forbidden_suffixes:
            raise SystemExit(
                f"Refusing to package vendor-format or executable file {file.relative_to(root)}"
            )
    manifest = {
        "version": version,
        "source_files": {
            file.relative_to(root).as_posix(): sha256(file) for file in sorted(included)
        },
        "offline_wheels": {p["file"]: p["sha256"] for p in dependencies},
    }
    manifest_path = root / "release-manifest.json"
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    included.append(manifest_path)
    archives = []
    for kind, files in [
        ("Source", included),
        ("Win64-Python312-Offline", included + sorted(wheelhouse.glob("*.whl"))),
    ]:
        archive_path = output / f"PowerFactory-Connector-{version}-{kind}.zip"
        with zipfile.ZipFile(archive_path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
            for file in sorted(files):
                relative = (
                    "wheelhouse/" + file.name
                    if file.parent == wheelhouse
                    else file.relative_to(root).as_posix()
                )
                archive.write(file, "PowerFactory-Connector/" + relative)
        archives.append(
            {
                "file": archive_path.name,
                "sha256": sha256(archive_path),
                "bytes": archive_path.stat().st_size,
            }
        )
    (output / "SHA256SUMS.txt").write_text(
        "\n".join(f"{item['sha256']}  {item['file']}" for item in archives) + "\n", encoding="ascii"
    )
    print(json.dumps(archives, indent=2))


if __name__ == "__main__":
    main()
