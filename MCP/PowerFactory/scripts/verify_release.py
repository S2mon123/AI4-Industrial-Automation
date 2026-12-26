"""Check an archive against its included source and wheel integrity manifest."""

import argparse
import hashlib
import json
import zipfile
from pathlib import Path, PurePosixPath


def verify(path):
    with zipfile.ZipFile(path) as archive:
        corrupt = archive.testzip()
        if corrupt:
            raise ValueError(f"Archive CRC failure in {corrupt}")
        names = archive.namelist()
        if len(names) != len(set(names)):
            raise ValueError("Duplicate archive member names")
        for name in names:
            entry = PurePosixPath(name)
            if (
                entry.is_absolute()
                or ".." in entry.parts
                or ":" in name
                or not name.startswith("PowerFactory-Connector/")
            ):
                raise ValueError(f"Invalid archive member {name}")
        prefix = "PowerFactory-Connector/"
        manifest = json.loads(archive.read(prefix + "release-manifest.json"))
        for name, digest in manifest["source_files"].items():
            actual = hashlib.sha256(archive.read(prefix + name)).hexdigest()
            if actual != digest:
                raise ValueError(f"Source integrity mismatch in {name}")
        wheels = [name for name in names if name.startswith(prefix + "wheelhouse/")]
        for name in wheels:
            expected = manifest["offline_wheels"][PurePosixPath(name).name]
            if hashlib.sha256(archive.read(name)).hexdigest() != expected:
                raise ValueError(f"Wheel integrity mismatch in {name}")
        if wheels and len(wheels) != len(manifest["offline_wheels"]):
            raise ValueError("Offline dependency wheel is missing")
        permitted = (
            {prefix + name for name in manifest["source_files"]}
            | {prefix + "release-manifest.json"}
            | set(wheels)
        )
        if set(names) != permitted:
            raise ValueError("Archive contains files outside the manifest")
        return {
            "status": "PASS",
            "archive": str(Path(path).resolve()),
            "version": manifest["version"],
            "source_files": len(manifest["source_files"]),
            "offline_wheels": len(wheels),
            "sha256": hashlib.sha256(Path(path).read_bytes()).hexdigest(),
        }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("archive")
    args = parser.parse_args()
    try:
        print(json.dumps(verify(args.archive), ensure_ascii=True, indent=2))
    except (OSError, ValueError, KeyError, zipfile.BadZipFile) as exc:
        print(json.dumps({"status": "FAIL", "message": str(exc)}, ensure_ascii=True))
        raise SystemExit(1) from exc
