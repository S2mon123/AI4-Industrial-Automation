"""Exact-byte worker distribution checks; no executable or vendor library is loaded."""

import hashlib
import json
from pathlib import Path

ASSETS = (
    "worker/InovanceAutoshop.Worker.deps.json",
    "worker/InovanceAutoshop.Worker.dll",
    "worker/InovanceAutoshop.Worker.exe",
    "worker/InovanceAutoshop.Worker.runtimeconfig.json",
)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def verify(native):
    native = Path(native)
    try:
        lock = json.loads((native / "worker-lock.json").read_bytes())
    except (OSError, ValueError) as error:
        raise ValueError("NATIVE_WORKER_LOCK_INVALID") from error
    if not isinstance(lock, dict) or set(lock) != set(ASSETS):
        raise ValueError("NATIVE_WORKER_LOCK_INVALID")
    checked = {}
    for name in ASSETS:
        expected = lock[name]
        if (
            not isinstance(expected, str)
            or len(expected) != 64
            or any(x not in "0123456789abcdef" for x in expected)
        ):
            raise ValueError("NATIVE_WORKER_LOCK_INVALID")
        try:
            data = (native / name).read_bytes()
        except OSError as error:
            raise ValueError("NATIVE_WORKER_ASSET_MISMATCH: " + name) from error
        # No normalization at verification time: CRLF substitutions must fail too.
        if digest(data) != expected or (name.endswith(".json") and b"\r" in data):
            raise ValueError("NATIVE_WORKER_ASSET_MISMATCH: " + name)
        if name.endswith(".json"):
            json.loads(data)
        checked[name] = expected
    return checked


def update(native):
    """Build-time operation only: canonicalize shipped JSON to LF and regenerate full lock."""
    native = Path(native)
    for name in ASSETS:
        if name.endswith(".json"):
            file = native / name
            data = file.read_bytes().replace(b"\r\n", b"\n")
            if b"\r" in data:
                raise ValueError("INVALID_JSON_LINE_ENDINGS")
            json.loads(data)
            file.write_bytes(data)
    lock = {name: digest((native / name).read_bytes()) for name in ASSETS}
    (native / "worker-lock.json").write_bytes(
        (json.dumps(lock, indent=2, sort_keys=True) + "\n").encode("utf-8")
    )
    return verify(native)
