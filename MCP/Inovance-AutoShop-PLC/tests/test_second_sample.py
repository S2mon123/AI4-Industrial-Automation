import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.ladder import DEFAULT, encode
from src.parallel import check, parse
from src.parallel import encode as put


class AlternateTopology(unittest.TestCase):
    def test_second_network_is_independent_of_ninth(self):
        seed = b"AutoShop" + bytes(12) + b"6.2" + bytes(1598 - 23)
        g = parse(encode(seed, DEFAULT[:2]))
        row = next(x for x in g["nodes"] if x["v"][0] == 400)
        self.assertEqual(row["text"], "CycleActive")
        self.assertTrue(check(g))
        self.assertNotIn(2500, [x["v"][0] for x in g["nodes"]])
        self.assertEqual(put(g), encode(seed, DEFAULT[:2]))
