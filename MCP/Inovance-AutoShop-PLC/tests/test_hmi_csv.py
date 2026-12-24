import csv
import io
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src import core as c
from src.hmi_csv import check


class HmiCsv(unittest.TestCase):
    def test_rows(self):
        with tempfile.TemporaryDirectory() as t:
            old = c.ROOT
            self.addCleanup(setattr, c, "ROOT", old)
            c.ROOT = Path(t)

            def run(rows):
                s = io.StringIO()
                w = csv.writer(s)
                w.writerow(c.HEADER)
                w.writerows(rows)
                (c.ROOT / "x.csv").write_bytes(s.getvalue().encode("gb2312"))
                return check("x.csv", "gb2312")

            row = [
                "Lamp",
                "",
                "Bool",
                "1",
                "1",
                "UB 1",
                "100ms",
                "1",
                "",
                "",
                "",
                "",
                "1",
            ]
            self.assertEqual(run([row])["status"], "PASS")
            self.assertIn(
                "DUPLICATE_NAME", [x["code"] for x in run([row, row])["issues"]]
            )
            row[3] = "2"
            self.assertIn("LENGTH_MISMATCH", [x["code"] for x in run([row])["issues"]])
