"""Validate modules and create a redistributable ZIP from a clean set of Git files."""

import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import tomllib
import zipfile

ROOT = Path(__file__).resolve().parents[1]


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def save(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )


def check(root, item):
    folder = root / item["directory"]
    meta = tomllib.loads((folder / "pyproject.toml").read_text(encoding="utf-8"))
    assert (
        item["version"] == meta["project"]["version"]
        and item["id"] == meta["project"]["name"]
    )
    assert item["health"] == meta["tool"]["engiaxis"]["health"]
    assert item["argv"][-1] == "{module}/" + meta["tool"]["engiaxis"]["entry"]
    for f in (
        "LICENSE",
        "README.md",
        "SKILL.md",
        "icon.svg",
        "requirements.txt",
        meta["tool"]["engiaxis"]["entry"],
    ):
        assert (folder / f).is_file(), f
    if item["id"] == "inovance-autoshop-plc":
        spec = importlib.util.spec_from_file_location(
            "inovance_asset_check", folder / "src/worker_assets.py"
        )
        assets = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(assets)
        assets.verify(folder / "native")
    if "manifest" in item:
        manifest = json.loads((folder / item["manifest"]).read_bytes())
        assert (
            manifest["version"] == item["version"]
            and sha(folder / item["bridge"]) == item["sha256"]
        )
        assert sha(folder / "tools.json") == manifest["tools_sha256"]
        assert manifest["sha256"] == {
            p.name: sha(p) for p in (folder / "prebuilt").iterdir()
        }
        assert all(
            n.startswith(("Microsoft.", "System.", "ModelContextProtocol."))
            for n in manifest["packages"]
        )
        assert {p.name for p in folder.rglob("*.dll")} == set(manifest["packages"])
    print(
        item["id"],
        sum(p.stat().st_size for p in folder.rglob("*") if p.is_file()),
        "bytes",
    )


def compat(root, dest, mods):
    market = {
        "name": "ai4-industrial-automation",
        "interface": {"displayName": "AI4 Industrial Automation"},
        "plugins": [],
    }
    names = {
        "siemens-tia-plc": "siemens-plc-engineering",
        "siemens-tia-hmi": "siemens-hmi-design",
        "siemens-upper-computer": "siemens-upper-computer",
        "inovance-autoshop-plc": "inovance-autoshop-plc",
    }
    for mod in mods:
        name = names[mod["id"]]
        path = "plugins/chatgpt/" + name
        folder = shutil.copytree(root / mod["directory"], dest / path)
        skills = folder / "skills" / mod["id"]
        skills.mkdir(parents=True)
        shutil.copyfile(folder / "SKILL.md", skills / "SKILL.md")
        if (folder / "references").exists():
            shutil.copytree(folder / "references", skills / "references")
        save(
            folder / ".codex-plugin/plugin.json",
            dict(
                name=name,
                version=mod["version"],
                description=mod["description"]["en"],
                requires_local_executor=True,
                skills="./skills/",
                mcpServers="./.mcp.json",
                author={"name": "S2mon123"},
                license="MIT",
                interface=dict(
                    displayName=mod["name"]["en"],
                    category="Engineering",
                    shortDescription=mod["description"]["zh-CN"],
                ),
            ),
        )
        save(
            folder / ".mcp.json",
            {
                "mcpServers": {
                    mod["id"]: dict(
                        command="python.exe",
                        args=["-u", mod["argv"][-1].replace("{module}", ".")],
                        cwd=".",
                    )
                }
            },
        )
        market["plugins"].append(
            dict(
                name=name,
                source=dict(source="local", path="./" + path),
                category="Engineering",
                policy=dict(installation="AVAILABLE", authentication="ON_INSTALL"),
            )
        )
    save(dest / ".agents/plugins/marketplace.json", market)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("out", type=Path)
    cli.add_argument("--codex", action="store_true")
    cli.add_argument("--module", help="Bundle only one catalog module")
    args = cli.parse_args()
    catalog = json.loads((ROOT / "catalog.json").read_bytes())
    if args.module:
        catalog["modules"] = [m for m in catalog["modules"] if m["id"] == args.module]
        if not catalog["modules"]:
            raise ValueError("Unknown module")
    selected = {m["directory"] for m in catalog["modules"]}
    worker_root = ROOT / "MCP/Inovance-AutoShop-PLC/native"
    worker_assets = (
        json.loads((worker_root / "worker-lock.json").read_bytes())
        if worker_root.exists()
        else {}
    )
    if args.out.resolve().is_relative_to(ROOT):
        raise ValueError("Choose an output outside the repository")
    paths = (
        subprocess.check_output(
            ["git", "ls-files", "--cached", "--others", "--exclude-standard", "-z"],
            cwd=ROOT,
        )
        .decode()
        .split("\0")
    )
    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp) / "source"
        for name in paths:
            src = ROOT / name
            if not name or not src.exists():
                continue
            if name.startswith("MCP/") and not any(
                name.startswith(directory + "/") for directory in selected
            ):
                continue
            if not (
                name.startswith(("MCP/", "tools/"))
                or name
                in {
                    ".gitattributes",
                    ".gitignore",
                    "README.md",
                    "LICENSE",
                    "VERIFICATION.zh-CN.md",
                    "catalog.json",
                }
            ):
                raise ValueError("Review unexpected source: " + name)
            if (
                src.is_symlink()
                or not src.resolve().is_relative_to(ROOT)
                or re.search(
                    r"(?i)(/Siemens\.Engineering.*\.dll$|\.(?:ap\d+|zap\d+|pfx|pdb|key|mp4|log|pyc|zip)$|/(?:bin|obj|runtime|\.codex-plugin)/)",
                    name,
                )
            ):
                raise ValueError(name)
            if src.suffix.lower() in {".dll", ".exe"} and "/prebuilt/" not in name:
                prefix = "MCP/Inovance-AutoShop-PLC/native/"
                relative = name.removeprefix(prefix)
                if (
                    not name.startswith(prefix)
                    or relative not in worker_assets
                    or sha(src) != worker_assets[relative]
                ):
                    raise ValueError("Unapproved executable: " + name)
            if src.stat().st_size > 3_000_000:
                raise ValueError(name)
            raw = src.read_bytes()
            for encoding in ("utf-8", "utf-16le"):
                text = (
                    raw.decode(encoding, errors="ignore")
                    .replace(chr(92), "/")
                    .casefold()
                )
                private = (ROOT, ROOT.parent, Path.home(), Path(tempfile.gettempdir()))
                if any(
                    path.as_posix().casefold() in text for path in private
                ) or re.search(
                    r"[a-z]:/+(?:users|programdata|tia portal)/|(?:github_pat_|ghp_)[a-z0-9_]{24,}",
                    text,
                ):
                    raise ValueError("Local data: " + name)
            (root / name).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(src, root / name)
        save(root / "catalog.json", catalog)
        mods = catalog["modules"]
        for mod in mods:
            check(root, mod)
        assert len({sha(p) for p in root.glob("MCP/Siemens-*/tests/probe.py")}) <= 1
        assert len({sha(p) for p in root.glob("MCP/Siemens-*/start_mcp.py")}) <= 1
        if args.codex:
            dest = Path(temp) / "codex"
            compat(root, dest, mods)
            root = dest
        with zipfile.ZipFile(
            args.out, "x", compression=zipfile.ZIP_DEFLATED, compresslevel=9
        ) as z:
            for file in sorted(root.rglob("*")):
                if file.is_file():
                    z.write(file, file.relative_to(root).as_posix())
        with zipfile.ZipFile(args.out) as z:
            assert z.testzip() is None
            print(
                len(z.namelist()),
                "files",
                args.out.stat().st_size,
                "bytes",
                sha(args.out),
            )


if __name__ == "__main__":
    main()
