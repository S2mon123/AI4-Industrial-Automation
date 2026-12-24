import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src import core as c
from src import service as s


class Test(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="中文 审查 ")
        self.addCleanup(tmp.cleanup)
        self.addCleanup(setattr, c, "ROOT", c.ROOT)
        self.root = c.ROOT = Path(tmp.name)
        self.file = self.root / "base.csv"
        self.original = "scope,symbol,type,namespace,access,comment\nglobal,A,BOOL,symbolic,read,测试\n"
        self.file.write_bytes(self.original.encode("utf-8-sig"))
        self.src = s.Export(file="base.csv")
        self.binding = s.Binding(
            id="lamp",
            scope="global",
            symbol="A",
            type="BOOL",
            direction="read",
            namespace="symbolic",
        )

    def test_native(self):
        for name, encoding, sep in [
            ("old.csv", "gb2312", ","),
            ("new.csv", "utf-16", "\t"),
        ]:
            body = (
                "#AutoShop:H5uTcpMonitor\n"
                + sep.join(c.HEADER)
                + "\n"
                + sep.join(
                    [
                        "测试",
                        "",
                        "Bool",
                        "1",
                        "1",
                        "UB 2200000",
                        "100ms",
                        "1",
                        "",
                        "",
                        "",
                        "就绪",
                        "1",
                    ]
                )
            )
            (self.root / name).write_bytes(body.encode(encoding))
        data = c.snapshot("old.csv", "new.csv")
        self.assertEqual(len(data["variables"]), 1)
        self.assertEqual(data["variables"][0]["peer_row"], 3)
        (self.root / name).write_bytes(body.replace("就绪", "异常").encode(encoding))
        self.assertRaisesRegex(c.Problem, "CONFLICT", c.snapshot, "old.csv", "new.csv")
        self.assertRaises(UnicodeError, c.parse, "old.csv", "utf-8")

    def test_inputs(self):
        for v in [
            "scope,symbol,type\n",
            "scope,symbol,symbol\ng,A,A",
            "scope,symbol\ng,A",
            self.original.replace("测试", "=BAD"),
            self.original.replace("测试", "a,b"),
        ]:
            self.file.write_bytes(v.encode("utf-8-sig"))
            self.assertRaises(c.Problem, self.src.load)
        for p in [
            "../x.csv",
            "/x.csv",
            "C:/x.csv",
            "file.csv:stream",
            "//server/x",
            "NUL.csv",
            "./a",
            "a./b",
        ]:
            self.assertRaises(c.Problem, c.safe, p)
        self.assertRaises(c.Problem, c.read, "base.csv", [".json"])

    def test_bindings(self):
        a = self.src.load()
        b = self.binding
        self.assertEqual(c.check(a, [b])["status"], "PASS")
        for k, v in [
            ("symbol", "missing"),
            ("type", "INT"),
            ("direction", "write"),
            ("namespace", "modbus"),
            ("unit", "V"),
        ]:
            self.assertEqual(
                c.check(a, [b.model_copy(update={k: v})])["status"], "FAIL"
            )
        self.assertEqual(c.check(a, [b, b])["issues"][0]["code"], "DUPLICATE_ID")
        a["variables"][0]["values"]["access"] = "unknown"
        self.assertEqual(c.check(a, [b])["status"], "UNKNOWN")

    def test_conflict(self):
        self.file.write_text(
            "scope,symbol,type,device,namespace,address\ng,A,BOOL,d,soft_element,M1\ng,B,BOOL,d,soft_element,M1",
            encoding="ascii",
        )
        self.assertEqual(c.index(self.src.load())[1][0]["code"], "DUPLICATE_ADDRESS")

    def test_diff(self):
        a = self.src.load()
        self.file.write_bytes(self.original.replace("BOOL", "INT").encode("utf-8-sig"))
        b = self.src.load()
        self.assertEqual(c.diff(a, b)["changes"][0]["fields"]["type"], ["BOOL", "INT"])
        b["cpu_model"] = "Easy"
        self.assertRaises(c.Problem, c.diff, a, b)

    def test_report(self):
        job = s.Job(candidate=self.src)
        a = s.autoshop_generate_report(job)
        b = s.autoshop_generate_report(job)
        self.assertNotEqual(a["directory"], b["directory"])
        for name, h in a["sha256"].items():
            self.assertEqual(
                c.digest((self.root / a["directory"] / name).read_bytes()), h
            )
        self.assertEqual(self.file.read_bytes(), self.original.encode("utf-8-sig"))

    def test_replay(self):
        frames = [
            s.Frame(sequence=n, age_ms=t, connected=bool(on), value=True, quality=q)
            for n, t, on, q in [
                (1, 0, 1, "good"),
                (2, 0, 0, "good"),
                (3, 0, 1, "bad"),
                (1, 1, 1, "good"),
                (4, 1001, 1, "good"),
                (5, 0, 1, "good"),
            ]
        ]
        self.assertEqual(
            [f["state"] for f in s.autoshop_replay(frames)["trace"]],
            ["accepted", "offline", "bad", "old", "stale", "accepted"],
        )
        ticks = [
            s.Tick(enabled=True, elapsed_ms=5, expected=x, reset=r)
            for x, r in [(False, False), (True, False), (False, True)]
        ]
        self.assertEqual(s.autoshop_validate_logic_plan(10, ticks)["status"], "PASS")

    def test_ranges(self):
        a = self.src.load()
        a["variables"][0]["values"].update(type="INT", min="-5", max="10")
        b = self.binding.model_copy(update=dict(type="INT", minimum="-5", maximum="10"))
        self.assertEqual(c.check(a, [b])["status"], "PASS")
        b.maximum = "11"
        self.assertEqual(c.check(a, [b])["issues"][0]["code"], "RANGE_EXCEEDED")
