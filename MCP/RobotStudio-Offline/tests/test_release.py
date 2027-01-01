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


@pytest.mark.parametrize(
    "name",
    [
        "../escape.txt",
        "a/../../escape",
        "C:/escape",
        "a\\escape",
        "ABB.vendor.dll",
        "prebuilt/vendor.exe",
    ],
)
def test_unsafe_and_vendor_members_rejected(name):
    with pytest.raises(ValueError):
        check.inspect_member(name, b"fixture")


def test_duplicate_members_rejected():
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("A.txt", "one")
        archive.writestr("a.txt", "two")
    with pytest.raises(ValueError, match="Duplicate"):
        check.inspect_member("archive.zip", buffer.getvalue())


def test_nested_archive_shares_budget(monkeypatch):
    monkeypatch.setattr(check, "ARCHIVE_BYTES", 500)
    inner = io.BytesIO()
    with zipfile.ZipFile(inner, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("data.txt", "x" * 300)
    outer = io.BytesIO()
    with zipfile.ZipFile(outer, "w") as archive:
        archive.writestr("one.zip", inner.getvalue())
        archive.writestr("two.zip", inner.getvalue())
    with pytest.raises(ValueError, match="cumulative"):
        check.inspect_member("outer.zip", outer.getvalue())
