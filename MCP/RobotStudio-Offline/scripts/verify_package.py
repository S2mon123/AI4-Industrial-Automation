"""Verify owned assets and a public source tree; never launch vendor software."""

import hashlib
import io
import json
import os
import re
import sys
import zipfile
from pathlib import Path, PurePosixPath

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from engiaxis_rs.assets import verify  # noqa: E402

FORBIDDEN_SUFFIXES = {".rlf", ".key", ".pfx", ".pdb", ".pyc", ".rspag", ".rsstn", ".rslib"}
FORBIDDEN_NAMES = {"key.id", "local-settings.json", "install-receipt.json"}
OWN_BINARIES = {
    "prebuilt/EngiAxis.OfflineBootstrap031.dll",
    "prebuilt/EngiAxis.RobotStudio031.dll",
    "prebuilt/VcProvisioner.exe",
}
ARCHIVE_BYTES = 20_000_000
ARCHIVE_MEMBERS = 512
IGNORE = {
    ".venv",
    "obj",
    "bin",
    "__pycache__",
    ".ruff_cache",
    ".pytest_cache",
    "workspace",
    "logs",
    "evidence",
}
TOP = {"engiaxis_rs", "src", "scripts", "tests", "references", "docs", "examples", "prebuilt"}
FILES = {
    "LICENSE",
    "README.md",
    "README.zh-CN.md",
    "SKILL.md",
    "THIRD_PARTY_NOTICES.md",
    "requirements.txt",
    "pyproject.toml",
    "uv.lock",
    "start_mcp.py",
    "icon.svg",
    "tools.json",
    "bridge.json",
    "capabilities.json",
    "CHANGELOG.md",
    ".editorconfig",
    "global.json",
}


def inspect_member(name: str, raw: bytes, depth: int = 0, budget: list[int] | None = None) -> None:
    path = PurePosixPath(name)
    if "\\" in name or path.is_absolute() or ".." in path.parts or ":" in name:
        raise ValueError("Unsafe archive member path: " + name)
    if path.suffix.lower() in FORBIDDEN_SUFFIXES or path.name.lower() in FORBIDDEN_NAMES:
        raise ValueError("Forbidden release artifact: " + name)
    if path.suffix.lower() in {".dll", ".exe", ".msi", ".cab", ".7z", ".rar"} and (
        depth > 0 or name not in OWN_BINARIES
    ):
        raise ValueError("Unapproved binary/archive in release: " + name)
    if depth > 3:
        raise ValueError("Nested archive depth exceeds review bound")
    if zipfile.is_zipfile(io.BytesIO(raw)):
        budget = budget if budget is not None else [0, 0]
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            members = archive.infolist()
            budget[0] += sum(x.file_size for x in members)
            budget[1] += len(members)
            if budget[0] > ARCHIVE_BYTES or budget[1] > ARCHIVE_MEMBERS:
                raise ValueError("Nested archive cumulative review budget exceeded")
            names = [x.filename.casefold() for x in members]
            if len(names) != len(set(names)):
                raise ValueError("Duplicate archive member")
            for member in archive.infolist():
                if member.flag_bits & 1:
                    raise ValueError("Encrypted archive cannot be reviewed")
                if (member.external_attr >> 16) & 0o170000 == 0o120000:
                    raise ValueError("Archive symlink is not allowed")
                if not member.is_dir():
                    inspect_member(
                        name + "/" + member.filename, archive.read(member), depth + 1, budget
                    )
    if path.suffix.lower() in {".py", ".cs", ".json", ".md", ".toml", ".txt", ".ps1", ".csproj"}:
        text = raw.decode("utf-8-sig")
        if re.search(r"(?:ghp_|github_pat_)[A-Za-z0-9_]{20,}", text):
            raise ValueError("Possible credential in " + name)
        if re.search(r"[A-Za-z]:[/\\](?:Users|EngiAxis|EGM_3D)", text, re.I):
            raise ValueError("Machine-specific source path in " + name)


def release_files(root: Path = ROOT) -> list[Path]:
    paths = []
    for directory, dirs, files in os.walk(root, followlinks=False):
        parent = Path(directory)
        dirs[:] = [name for name in dirs if name not in IGNORE and (parent != root or name in TOP)]
        for name in dirs:
            child = parent / name
            if child.is_symlink() or bool(getattr(child.stat(), "st_file_attributes", 0) & 0x400):
                raise ValueError("Release directory is a reparse path")
        for name in files:
            path = parent / name
            rel = path.relative_to(root)
            if parent == root and rel.as_posix() not in FILES:
                continue
            if path.is_symlink() or root.resolve() not in path.resolve().parents:
                raise ValueError("Release path is not a regular contained file")
            inspect_member(rel.as_posix(), path.read_bytes())
            paths.append(path)
    return sorted(paths)


def main() -> None:
    verify(ROOT)
    paths = release_files()
    print(
        json.dumps(
            {
                "status": "PASS",
                "files": len(paths),
                "vendor_assets_bundled": False,
                "source_digest": hashlib.sha256(
                    "\n".join(
                        f"{p.relative_to(ROOT).as_posix()}:{hashlib.sha256(p.read_bytes()).hexdigest()}"
                        for p in paths
                    ).encode()
                ).hexdigest(),
            }
        )
    )


if __name__ == "__main__":
    main()
