import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src import core as c
from src import native_compile as n


class NativeCompile(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="native review ")
        self.addCleanup(temp.cleanup)
        self.addCleanup(setattr, c, "ROOT", c.ROOT)
        self.root = c.ROOT = Path(temp.name)
        self.folder = "builds/" + "a" * 32
        self.project = self.root / self.folder / "H5U"
        self.project.mkdir(parents=True)
        self.file = self.project / "MAIN.LD"
        self.file.write_bytes(b"native")
        self.result = {
            "directory": self.folder,
            "status": "LD_AND_CYCLE_VM_VERIFIED",
            "project": "H5U/Humidity4.hcp",
            "sha256": {"MAIN.LD": c.digest(b"native")},
        }
        self.write_result()

    def write_result(self):
        (self.root / self.folder / "result.json").write_text(
            json.dumps(self.result), encoding="utf-8"
        )

    def test_validated_build_rejects_tamper(self):
        self.assertEqual(n.validated_build(self.folder), self.result)
        self.file.write_bytes(b"changed")
        self.assertRaisesRegex(
            c.Problem, "ARTIFACT_CHANGED", n.validated_build, self.folder
        )
        self.file.write_bytes(b"native")
        (self.project / "EXTRA.ST").write_bytes(b"x")
        self.assertRaisesRegex(
            c.Problem, "ARTIFACT_CHANGED", n.validated_build, self.folder
        )
        self.assertRaisesRegex(c.Problem, "BUILD_REQUIRED", n.validated_build, "../x")
        self.result["status"] = "OFFLINE_REVIEW"
        self.write_result()
        self.assertRaisesRegex(
            c.Problem, "BUILD_STATUS_REQUIRED", n.validated_build, self.folder
        )

    def test_old_outputs_are_removed_before_compile(self):
        for name in ("Output.prg", "userprog.prg", "HumidityCycle.ST"):
            (self.project / name).write_bytes(b"old")
        folder = self.project / "Compile"
        folder.mkdir()
        (folder / "MAIN.compile").write_bytes(b"old")
        n.clear_generated(self.project)
        self.assertFalse((self.project / "Output.prg").exists())
        self.assertFalse((self.project / "userprog.prg").exists())
        self.assertFalse(folder.exists())
        self.assertEqual((self.project / "HumidityCycle.ST").read_bytes(), b"old")

    def test_profile_and_worker_configuration(self):
        profile = n.load_profile()
        self.assertEqual(profile["product"], "AutoShop")
        self.assertEqual(profile["product_version"], "4.12.0.0")
        self.assertGreaterEqual(len(profile["files"]), 10)
        self.assertTrue(all(len(item["sha256"]) == 64 for item in profile["files"]))
        self.assertTrue(n.worker_path().is_file())
        with patch.dict(os.environ, {"AUTOSHOP_NATIVE_WORKER": "relative.exe"}):
            self.assertRaisesRegex(c.Problem, "WORKER_OVERRIDE_DISABLED_IN_CANDIDATE", n.worker_path)
        with patch.dict(os.environ, {"AUTOSHOP_ROOT": ""}):
            self.assertRaisesRegex(c.Problem, "AUTOSHOP_ROOT_REQUIRED", n.toolchain)
            self.assertFalse(n.capability()["available"])
        with tempfile.TemporaryDirectory() as empty:
            with patch.dict(os.environ, {"AUTOSHOP_ROOT": empty}):
                self.assertFalse(n.capability()["available"])
                self.assertTrue(
                    n.capability()["code"].startswith("NATIVE_TOOLCHAIN_MISMATCH")
                )
                self.assertRaisesRegex(
                    c.Problem, "NATIVE_TOOLCHAIN_MISMATCH", n.toolchain
                )


if __name__ == "__main__":
    unittest.main()
