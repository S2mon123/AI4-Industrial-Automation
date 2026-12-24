import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.translate import compile_graph, convert_value


class Translate(unittest.TestCase):
    def test_explicit_scalar_conversions(self):
        self.assertEqual(convert_value("V0002", "REAL", "INT"), "REAL_TO_INT(V0002)")
        self.assertEqual(convert_value("V0002", "INT", "REAL"), "INT_TO_REAL(V0002)")
        self.assertEqual(convert_value("V0002", "WORD", "INT"), "V0002")
        self.assertEqual(convert_value("V0002", "UNKNOWN", "INT"), "V0002")
        self.assertEqual(convert_value("V0002", "REAL", "STRING"), "V0002")

    def test_bit_access_and_scl_conversion(self):
        graph = {
            "tags": [
                {"name": "Flag", "type": "BOOL", "address": "D0"},
                {"name": "W", "type": "WORD", "address": "D1"},
                {"name": "R", "type": "REAL", "address": "D2"},
                {"name": "I", "type": "INT", "address": "D4"},
            ],
            "blocks": [
                {
                    "name": "Example",
                    "language": "SCL",
                    "members": [],
                    "networks": [],
                    "scl": ["Flag := W.%X0;", "I := R;"],
                }
            ],
            "screens": [],
            "panels": [],
        }
        code = compile_graph(graph)[0]["Example"]
        self.assertIn("V0001 := V0002.0;", code)
        self.assertIn("V0004 := REAL_TO_INT(V0003);", code)
        self.assertNotIn(" AND 1)", code)


if __name__ == "__main__":
    unittest.main()
