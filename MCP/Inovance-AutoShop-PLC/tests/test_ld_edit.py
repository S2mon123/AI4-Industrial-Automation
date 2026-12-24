import copy
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src import core as c
from src.ladder import DEFAULT, decode, encode
from src.ld_edit import records


class ElementEditing(unittest.TestCase):
    def test_preserves_other_network_records_and_reads_changes(self):
        seed = b"AutoShop" + bytes(1598 - 8)
        before = encode(seed, DEFAULT)
        revised = copy.deepcopy(DEFAULT)
        revised[1][1].insert(1, (0, "SimPermit"))
        after = encode(seed, revised)
        self.assertEqual(decode(seed, after), revised)
        left, right = records(before), records(after)
        self.assertNotEqual(left[1], right[1])
        self.assertTrue(all(left[k] == right[k] for k in left if k != 1))
        revised[1][1].pop(1)
        self.assertEqual(encode(seed, revised), before)

    def test_corrupt_connection_rejected(self):
        seed = b"AutoShop" + bytes(1598 - 8)
        a = bytearray(encode(seed, DEFAULT))
        a[-9] ^= 1
        self.assertRaises(c.Problem, decode, seed, bytes(a))
