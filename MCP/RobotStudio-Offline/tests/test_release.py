import importlib.util
import io
import zipfile
from pathlib import Path

import pytest

spec = importlib.util.spec_from_file_location(
    "release_check", Path(__file__).resolve().parents[1] / "scripts/verify_package.py"
)
check = importlib.util.module_from_spec(spec)
spec.loader.exec_module(check)


def test_nested_vendor_license_rejected():
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("BACKINFO/license/vendor.rlf", "fixture only")
    with pytest.raises(ValueError, match="Forbidden release artifact"):
        check.inspect_member("innocent.zip", buffer.getvalue())


def test_key_and_symbols_rejected():
    for name in ("key.id", "anything.pdb", "local-settings.json", "station.rsstn"):
        with pytest.raises(ValueError):
            check.inspect_member(name, b"fixture")


def test_private_paths_rejected():
    with pytest.raises(ValueError, match="Machine-specific"):
        check.inspect_member("result.json", ('{"path":"C:/' + 'Users/example/file"}').encode())
