import importlib.util
from pathlib import Path
import shutil
import tempfile
import subprocess
import tarfile
import json
import unittest

MODULE = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("package", MODULE / "tools/package.py")
package = importlib.util.module_from_spec(spec)
spec.loader.exec_module(package)


class Distribution(unittest.TestCase):
    def test_inventory_and_tamper(self):
        with tempfile.TemporaryDirectory() as t:
            out = Path(t) / "distribution"
            package.build(MODULE, out)
            package.verify(out)
            (out / "MCP/Inovance-Offline-Review/examples/base.csv").write_bytes(
                b"changed"
            )
            with self.assertRaisesRegex(ValueError, "HASH_MISMATCH"):
                package.verify(out)

    def test_unknown_binary_rejected(self):
        with tempfile.TemporaryDirectory() as t:
            module = Path(t) / "module"
            shutil.copytree(
                MODULE,
                module,
                ignore=shutil.ignore_patterns("__pycache__", ".ruff_cache"),
            )
            (module / "unexpected.exe").write_bytes(b"MZ")
            with self.assertRaisesRegex(ValueError, "INVENTORY_MISMATCH"):
                package.build(module, Path(t) / "out")
            self.assertFalse((Path(t) / "out").exists())

    def test_runtime_process_import_rejected(self):
        with tempfile.TemporaryDirectory() as t:
            module = Path(t) / "module"
            shutil.copytree(
                MODULE,
                module,
                ignore=shutil.ignore_patterns("__pycache__", ".ruff_cache"),
            )
            p = module / "src/service.py"
            p.write_text(
                p.read_text(encoding="utf8") + "\nimport subprocess\n", encoding="utf8"
            )
            with self.assertRaisesRegex(ValueError, "RUNTIME_IMPORT_DENIED"):
                package.build(module, Path(t) / "out")

    def test_extra_cache_binary_rejected(self):
        with tempfile.TemporaryDirectory() as t:
            out = Path(t) / "distribution"
            package.build(MODULE, out)
            (out / ".venv").mkdir()
            (out / ".venv/unexpected.dll").write_bytes(b"MZ")
            with self.assertRaisesRegex(ValueError, "INVENTORY_MISMATCH"):
                package.verify(out)

    @unittest.skipUnless(
        shutil.which("git"), "Git required for archive byte regression"
    )
    def test_git_archive_preserves_all_locked_text_bytes(self):
        with tempfile.TemporaryDirectory() as t:
            out = Path(t) / "distribution"
            package.build(
                MODULE, out, provenance={"source": "a" * 40, "label": "来源元数据"}
            )
            env = __import__("os").environ.copy()
            env["GIT_CONFIG_NOSYSTEM"] = "1"

            def git(*args):
                return subprocess.check_output(
                    ["git", "-c", "safe.directory=" + str(out), *args],
                    cwd=out,
                    env=env,
                    stderr=subprocess.PIPE,
                )

            git("init")
            git("config", "core.autocrlf", "true")
            git("add", ".")
            git(
                "-c",
                "user.name=Test",
                "-c",
                "user.email=test@localhost",
                "commit",
                "-m",
                "text snapshot",
            )
            archive = Path(t) / "source.tar"
            git("archive", "--format=tar", "--output", str(archive), "HEAD")
            extracted = Path(t) / "extracted"
            extracted.mkdir()
            with tarfile.open(archive) as archive_file:
                archive_file.extractall(extracted, filter="data")
            package.verify(extracted)
            lock = json.loads((extracted / "files.lock.json").read_bytes())
            self.assertIn("PROVENANCE.json", lock["sha256"])
            self.assertNotIn(b"\r", (extracted / "PROVENANCE.json").read_bytes())
