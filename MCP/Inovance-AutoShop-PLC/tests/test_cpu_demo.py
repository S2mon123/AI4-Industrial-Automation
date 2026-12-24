"""Offline contract tests. These do not establish native compatibility."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from src import core as c
from src.cpu_demo import demo, ladder_il, model_guard


class CpuContracts(unittest.TestCase):
    def setUp(self):
        self.n = dict(any_of=["M0", "M1"], all_of=["M2"], none_of=["M3"], coil="M10")

    def test_architecture_dialect(self):
        self.assertIn("ANDI M3", ladder_il("H5U", [self.n]))
        self.assertIn("ANI M3", ladder_il("H3U", [self.n]))

    def test_reject_device_or_injected_operand(self):
        for operand in ("Y0", "M8000", "M0\nOUT Y0", "M01", "M-1"):
            with self.subTest(operand=operand):
                with self.assertRaises(c.Problem):
                    ladder_il("H3U", [{**self.n, "coil": operand}])

    def test_duplicate_coil_and_empty_input(self):
        with self.assertRaisesRegex(c.Problem, "DUPLICATE_COIL"):
            ladder_il("H5U", [self.n, self.n])
        with self.assertRaises(c.Problem):
            ladder_il("H5U", [{**self.n, "any_of": []}])

    def test_unknown_model_no_toolchain_or_write(self):
        with (
            patch("src.cpu_demo.toolchain") as backend,
            patch("src.cpu_demo.directory") as create,
        ):
            with self.assertRaisesRegex(c.Problem, "CPU_NOT_IN_TEST_SCOPE"):
                demo("H5U-A8")
            backend.assert_not_called()
            create.assert_not_called()

    def test_mismatched_model_dll_rejected(self):
        with tempfile.TemporaryDirectory() as t:
            with self.assertRaisesRegex(c.Problem, "CPU_TOOLCHAIN_MISMATCH"):
                model_guard("H3U", Path(t))

    def test_bad_plan_never_creates_project(self):
        with (
            patch("src.cpu_demo.toolchain") as backend,
            patch("src.cpu_demo.directory") as create,
        ):
            with self.assertRaises(c.Problem):
                demo("H3U", networks=[{**self.n, "coil": "Y0"}])
            backend.assert_not_called()
            create.assert_not_called()
