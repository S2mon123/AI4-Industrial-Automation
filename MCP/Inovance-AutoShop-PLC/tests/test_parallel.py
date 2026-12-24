import copy
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.core import Problem
from src.ladder import DEFAULT, encode
from src.parallel import check, parse
from src.parallel import encode as graph_encode


class ParallelGraph(unittest.TestCase):
    def test_native_serial_roundtrip(self):
        b = encode(b"AutoShop" + bytes(12) + b"6.2" + bytes(1598 - 23), DEFAULT)
        g = parse(b)
        self.assertTrue(check(g))
        self.assertEqual(graph_encode(g), b)
        # Shared wire produces OR. The native compiler integration records independently check this.
        target = next(x for x in g["nodes"] if x["v"][0] == 100)
        branch = copy.deepcopy(target)
        branch["v"][0] = branch["v"][7] = 2600
        branch["v"][5] = 26
        g["nodes"].append(branch)
        for w in g["wires"]:
            if w["uid"] == branch["v"][11]:
                w["out"].append(2600)
            if w["uid"] == branch["v"][12]:
                w["inc"].append(2600)
        self.assertTrue(check(g))
        g["wires"][0]["out"].append(99999)
        self.assertRaises(Problem, check, g)
