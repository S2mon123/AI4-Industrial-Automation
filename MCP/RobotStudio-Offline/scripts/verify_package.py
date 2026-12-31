"""Verify owned assets and a public source tree; never launch vendor software."""

import hashlib
import io
import json
import re
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from engiaxis_rs.assets import verify  # noqa: E402

FORBIDDEN_SUFFIXES = {".rlf", ".key", ".pfx", ".pdb", ".pyc", ".rspag", ".rsstn", ".rslib"}
FORBIDDEN_NAMES = {"key.id", "local-settings.json", "install-receipt.json"}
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


def inspect_member(name: str, raw: bytes, depth: int = 0) -> None:
    path = Path(name)
    if path.suffix.lower() in FORBIDDEN_SUFFIXES or path.name.lower() in FORBIDDEN_NAMES:
        raise ValueError("Forbidden release artifact: " + name)
    if depth > 3:
        raise ValueError("Nested archive depth exceeds review bound")
    if zipfile.is_zipfile(io.BytesIO(raw)):
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            total = sum(x.file_size for x in archive.infolist())
            if total > 20_000_000:
                raise ValueError("Nested archive is too large")
            for member in archive.infolist():
                if not member.is_dir():
                    inspect_member(name + "/" + member.filename, archive.read(member), depth + 1)
    if path.suffix.lower() in {".py", ".cs", ".json", ".md", ".toml", ".txt", ".ps1", ".csproj"}:
        text = raw.decode("utf-8-sig")
        if re.search(r"(?:ghp_|github_pat_)[A-Za-z0-9_]{20,}", text):
            raise ValueError("Possible credential in " + name)
        if re.search(r"[A-Za-z]:[/\\](?:Users|EngiAxis|EGM_3D)", text, re.I):
            raise ValueError("Machine-specific source path in " + name)


def release_files(root: Path = ROOT) -> list[Path]:
    paths = []
    for path in root.rglob("*"):
        if not path.is_file():
            continue
        rel = path.relative_to(root)
        if set(rel.parts) & IGNORE or (rel.parts[0] not in TOP and rel.as_posix() not in FILES):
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
