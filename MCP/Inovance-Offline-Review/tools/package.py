"""Build/verify an explicit text-only distribution. Unknown files are rejected."""

import argparse
import ast
import hashlib
import json
from pathlib import Path
import zipfile

PAYLOAD = {
    ".gitignore",
    "LICENSE",
    "README.md",
    "README.zh-CN.md",
    "SKILL.md",
    "THIRD_PARTY_NOTICES.md",
    "requirements.txt",
    "dependency-notices.json",
    "pyproject.toml",
    "catalog-entry.json",
    "icon.svg",
    "start_mcp.py",
    "tools.json",
    "src/core.py",
    "src/service.py",
    "tools/package.py",
    "tests/test_core.py",
    "tests/probe.py",
    "tests/test_distribution.py",
    "examples/base.csv",
    "examples/next.csv",
    "examples/hmi.json",
    "examples/workflows.json",
    "docs/VERIFICATION.md",
    "docs/REVIEW_RESPONSE.zh-CN.md",
    "docs/evidence/offline-review.json",
}
IGNORED = {"__pycache__", ".ruff_cache", ".venv", "reports"}
IMPORTS = {
    "asyncio",
    "csv",
    "json",
    "os",
    "uuid",
    "typing",
    "mcp",
    "pydantic",
    "core",
    "codecs",
    "hashlib",
    "io",
    "re",
    "stat",
    "decimal",
    "pathlib",
    "sys",
    "src",
}


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def inspect_module(module):
    module = Path(module)
    actual = {
        p.relative_to(module).as_posix()
        for p in module.rglob("*")
        if p.is_file() and not any(x in IGNORED for x in p.relative_to(module).parts)
    }
    if actual != PAYLOAD:
        raise ValueError("PAYLOAD_INVENTORY_MISMATCH " + str(sorted(actual ^ PAYLOAD)))
    result = {}
    for name in sorted(PAYLOAD):
        p = module / name
        if (
            p.is_symlink()
            or p.is_junction()
            or not p.resolve().is_relative_to(module.resolve())
        ):
            raise ValueError("LINK_DENIED")
        for parent in p.parents:
            if parent == module.parent:
                break
            if parent.is_symlink() or parent.is_junction():
                raise ValueError("LINK_DENIED")
        raw = p.read_bytes().replace(b"\r\n", b"\n")
        raw.decode("utf-8")
        if raw.startswith((b"MZ", b"\x7fELF")):
            raise ValueError("BINARY_DENIED")
        if name.startswith("src/") or name == "start_mcp.py":
            tree = ast.parse(raw.decode("utf-8"))
            for node in ast.walk(tree):
                if isinstance(node, (ast.Import, ast.ImportFrom)):
                    names = (
                        [x.name.split(".")[0] for x in node.names]
                        if isinstance(node, ast.Import) or node.module is None
                        else [node.module.split(".")[0]]
                    )
                    if not set(names) <= IMPORTS:
                        raise ValueError("RUNTIME_IMPORT_DENIED")
                if (
                    isinstance(node, ast.Call)
                    and isinstance(node.func, ast.Name)
                    and node.func.id in {"eval", "exec", "compile", "__import__"}
                ):
                    raise ValueError("DYNAMIC_EXECUTION_DENIED")
        result[name] = raw
    return result


def build(module, destination, provenance=None):
    destination = Path(destination)
    files = inspect_module(module)
    destination.mkdir(parents=True, exist_ok=False)
    prefix = "MCP/Inovance-Offline-Review/"
    payload = {prefix + name: raw for name, raw in files.items()}
    entry = json.loads(files["catalog-entry.json"])
    payload["catalog.json"] = (
        json.dumps(
            {
                "category": {
                    "id": "IA",
                    "zh-CN": "工业自动化",
                    "en": "Industrial Automation",
                },
                "modules": [entry],
            },
            ensure_ascii=False,
            indent=2,
        )
        + "\n"
    ).encode("utf-8")
    payload["LICENSE"] = files["LICENSE"]
    payload["README.md"] = (
        b"# Inovance Offline Review distribution\n\nOnly the independent exported CSV/binding review module is included. See MCP/Inovance-Offline-Review/README.md. No engineering backend or compiled assets are in this distribution.\n"
    )
    payload[".gitattributes"] = b"* text=auto eol=lf\n"
    if provenance is not None:
        payload["PROVENANCE.json"] = (
            json.dumps(provenance, ensure_ascii=False, indent=2) + "\n"
        ).encode("utf-8")
    for name, raw in payload.items():
        out = destination / name
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(raw)
    manifest = dict(
        schema=1,
        policy="TEXT_ONLY_OFFLINE_REVIEW",
        module=entry["id"],
        version=entry["version"],
        sha256={name: sha(raw) for name, raw in sorted(payload.items())},
    )
    (destination / "files.lock.json").write_bytes(
        (json.dumps(manifest, indent=2, sort_keys=True) + "\n").encode("utf8")
    )
    return manifest


def verify(destination):
    destination = Path(destination)
    lock = json.loads((destination / "files.lock.json").read_bytes())
    actual = {
        p.relative_to(destination).as_posix()
        for p in destination.rglob("*")
        if p.is_file() and ".git" not in p.relative_to(destination).parts
    }
    if actual != set(lock["sha256"]) | {"files.lock.json"}:
        raise ValueError("DISTRIBUTION_INVENTORY_MISMATCH")
    for name, h in lock["sha256"].items():
        if sha((destination / name).read_bytes()) != h:
            raise ValueError("DISTRIBUTION_HASH_MISMATCH")
    inspect_module(destination / "MCP/Inovance-Offline-Review")
    return lock


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("destination", type=Path)
    p.add_argument("--verify", action="store_true")
    p.add_argument("--zip", type=Path)
    args = p.parse_args()
    lock = (
        verify(args.destination)
        if args.verify
        else build(Path(__file__).resolve().parents[1], args.destination)
    )
    if args.zip:
        with zipfile.ZipFile(args.zip, "x", compression=zipfile.ZIP_DEFLATED) as z:
            for name in sorted(set(lock["sha256"]) | {"files.lock.json"}):
                z.write(args.destination / name, name)
    print(
        json.dumps(
            dict(
                status="PASS_TEXT_ONLY_DISTRIBUTION",
                files=len(lock["sha256"]),
                binary_assets=0,
                engineering_backend=False,
            )
        )
    )
