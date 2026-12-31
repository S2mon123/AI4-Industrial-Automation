"""Create a clean, deterministic source candidate; no native projects or vendor payloads."""

import argparse
import hashlib
import json
import zipfile
from pathlib import Path

from verify_package import ROOT, release_files


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    if args.output.exists():
        raise FileExistsError("Choose a new release output")
    paths = release_files()
    manifest = {
        p.relative_to(ROOT).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest() for p in paths
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(args.output, "x", zipfile.ZIP_DEFLATED) as archive:
        for path in paths:
            info = zipfile.ZipInfo(
                "MCP/RobotStudio-Offline/" + path.relative_to(ROOT).as_posix(),
                date_time=(2026, 1, 1, 0, 0, 0),
            )
            info.compress_type = zipfile.ZIP_DEFLATED
            archive.writestr(info, path.read_bytes())
        archive.writestr(
            "release-manifest.json", json.dumps(manifest, sort_keys=True, indent=2) + "\n"
        )
    print(
        json.dumps(
            {
                "status": "PASS",
                "files": len(paths),
                "sha256": hashlib.sha256(args.output.read_bytes()).hexdigest(),
            }
        )
    )


if __name__ == "__main__":
    main()
