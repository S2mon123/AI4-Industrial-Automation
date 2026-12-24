import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src import core as c
from src.native_compile import _worker_call_unlocked
from src.worker_guard import WorkerGuard


class ReleaseGuard(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.addCleanup(setattr, c, "ROOT", c.ROOT)
        c.ROOT = Path(t.name)

    def test_concurrency_and_crash_release(self):
        source = Path(__file__).resolve().parents[1]
        code = 'import sys,time;sys.path.insert(0,sys.argv[1]);from src.worker_guard import WorkerGuard;g=WorkerGuard();g.__enter__();print("LOCKED",flush=True);time.sleep(60)'
        env = dict(os.environ, AUTOSHOP_MCP_WORKSPACE=str(c.ROOT))
        p = subprocess.Popen(
            [sys.executable, "-c", code, str(source)],
            env=env,
            stdout=subprocess.PIPE,
            text=True,
        )
        try:
            self.assertEqual(p.stdout.readline().strip(), "LOCKED")
            with self.assertRaisesRegex(c.Problem, "NATIVE_WORKER_BUSY"):
                WorkerGuard().__enter__()
        finally:
            p.kill()
            p.wait(timeout=5)
            p.stdout.close()
        with WorkerGuard():
            pass

    def test_timeout_cleanup_then_next_call(self):
        original = subprocess.Popen
        children = []

        def spawn(*args, **kw):
            if str(args[0][0]) != "unused":
                return original(*args, **kw)
            code = 'import time;print("@@AUTOSHOP_READY@@eyJvayI6IHRydWV9",flush=True);time.sleep(60)'
            child = original(
                [sys.executable, "-c", code],
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
            )
            children.append(child)
            return child

        with patch("src.native_compile.subprocess.Popen", side_effect=spawn):
            with self.assertRaisesRegex(c.Problem, "TIMEOUT"):
                _worker_call_unlocked(
                    Path("unused"), Path("unused"), "doctor", {}, timeout=0.2
                )
        self.assertIsNotNone(children[0].poll())
        with WorkerGuard():
            pass
