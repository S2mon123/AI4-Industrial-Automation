"""Distribution integrity and fail-closed policy; never loads the worker or vendor DLLs."""

from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch
from src import native_compile as n
from src import worker_assets as a
from src.core import Problem


class WorkerAssets(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.native = Path(t.name) / "native"
        shutil.copytree(
            n.MODULE / "native",
            self.native,
            ignore=shutil.ignore_patterns("autoshop-headless"),
        )

    def test_all_four_and_lf_are_pinned(self):
        self.assertEqual(set(a.verify(self.native)), set(a.ASSETS))
        for rel in a.ASSETS:
            if rel.endswith(".json"):
                self.assertNotIn(b"\r", (self.native / rel).read_bytes())

    def test_each_asset_tamper_rejected(self):
        for rel in a.ASSETS:
            with self.subTest(rel=rel):
                p = self.native / rel
                raw = p.read_bytes()
                p.write_bytes(raw + b" ")
                with self.assertRaisesRegex(ValueError, "NATIVE_WORKER_ASSET_MISMATCH"):
                    a.verify(self.native)
                p.write_bytes(raw)

    def test_crlf_conversion_is_tamper(self):
        p = self.native / a.ASSETS[0]
        p.write_bytes(p.read_bytes().replace(b"\n", b"\r\n"))
        with self.assertRaisesRegex(ValueError, "NATIVE_WORKER_ASSET_MISMATCH"):
            a.verify(self.native)

    def test_missing_asset_and_empty_lock_rejected(self):
        p = self.native / a.ASSETS[0]
        raw = p.read_bytes()
        p.unlink()
        with self.assertRaisesRegex(ValueError, "NATIVE_WORKER_ASSET_MISMATCH"):
            a.verify(self.native)
        p.write_bytes(raw)
        (self.native / "worker-lock.json").write_text("{}", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "NATIVE_WORKER_LOCK_INVALID"):
            a.verify(self.native)

    def test_update_restores_canonical_lf(self):
        p = self.native / a.ASSETS[0]
        p.write_bytes(p.read_bytes().replace(b"\n", b"\r\n"))
        a.update(self.native)
        self.assertEqual(a.verify(self.native), a.verify(n.MODULE / "native"))

    def test_native_execution_cannot_start_a_process(self):
        with patch("src.native_compile.subprocess.Popen") as spawn:
            with self.assertRaisesRegex(
                Problem, "NATIVE_BACKEND_SECURITY_REVIEW_REQUIRED"
            ):
                n.worker_call(n.BUNDLED_WORKER, Path("unused"), "doctor", {})
            spawn.assert_not_called()
