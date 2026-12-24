import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.build import sequence
from src.core import Problem
from src.h5u import cycle, decode_table, encode_table


class NativeFiles(unittest.TestCase):
    def test_bad_flow(self):
        s = sequence()
        s[0]["command"] = 2
        self.assertRaises(Problem, cycle, s)

    def test_bad_seed(self):
        self.assertRaises(Problem, encode_table, b"x", {"Test": "BOOL"})

    def test_corrupt_table(self):
        self.assertRaises(Problem, decode_table, bytes(221))

    def test_cycle(self):
        s = cycle(sequence())
        self.assertEqual(s.count("CycleStep := CycleStep + 1"), 16)
        self.assertIn("AckStation = StationId", s)
        self.assertIn("16: StationId := 4; RobotCmd := 4;", s)
        self.assertNotRegex(s, r"\b[XY]\d+\b")
