import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src import core as c
from src.assembly import assemble, instructions
from src.build import append_steps, build, sequence
from src.migration import STAGES, xml
from src.translate import compile_graph

RUNG = [
    ["block", "Example", "SW.Blocks.FC", "LAD", "example"],
    ["network", "Example", 1],
    [
        "insert",
        "Example",
        1,
        "1",
        dict(op="Access", value="Ready", scope="GlobalVariable"),
    ],
    ["insert", "Example", 1, "2", dict(op="Contact", value="", negated=[])],
    [
        "insert",
        "Example",
        1,
        "3",
        dict(op="Access", value="Lamp", scope="GlobalVariable"),
    ],
    ["insert", "Example", 1, "4", dict(op="Coil", value="")],
    ["connect", "Example", 1, "5", [["Powerrail", None, ""], ["NameCon", "2", "in"]]],
    [
        "connect",
        "Example",
        1,
        "6",
        [["IdentCon", "1", ""], ["NameCon", "2", "operand"]],
    ],
    ["connect", "Example", 1, "7", [["NameCon", "2", "out"], ["NameCon", "4", "in"]]],
    [
        "connect",
        "Example",
        1,
        "8",
        [["IdentCon", "3", ""], ["NameCon", "4", "operand"]],
    ],
]


class Assembly(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.addCleanup(setattr, c, "ROOT", c.ROOT)
        c.ROOT = Path(temp.name)

    def test_from_empty(self):
        one = append_steps(RUNG[:6], "")
        self.assertEqual(one["statistics"]["wires"], 0)
        two = append_steps(RUNG[6:], one["directory"])
        self.assertEqual(two["statistics"]["wires"], 4)
        graph = assemble(RUNG, {})
        self.assertEqual(list(instructions(graph)), RUNG)
        code, symbols, gaps, count = compile_graph(graph)
        self.assertEqual((count, gaps), (2, []))
        self.assertIn("TRUE AND", code["Example"])

    def test_integrity(self):
        self.assertRaisesRegex(
            c.Problem, "DANGLING", assemble, RUNG[:4] + [RUNG[-1]], {}
        )
        self.assertRaisesRegex(
            c.Problem, "INVALID_WIRE", assemble, RUNG + [RUNG[-1]], {}
        )
        self.assertRaises(c.Problem, xml, b"<!DOCTYPE Document><Document/>")

    def test_both_routes(self):
        f = c.ROOT / "ops.json"
        f.write_text(json.dumps(RUNG), encoding="utf8")
        previous = ""
        for step in STAGES:
            previous = build("ops.json", step, previous)["directory"]
        direct = build("ops.json", direct=True)["directory"]
        for name in ["preview.html", "04-code.json", "02-connections.json"]:
            self.assertEqual(
                (c.ROOT / previous / name).read_bytes(),
                (c.ROOT / direct / name).read_bytes(),
            )
        first = build("ops.json", "components")["directory"]
        (c.ROOT / first / "assembly.json").write_text("[]")
        self.assertRaisesRegex(
            c.Problem, "ARTIFACT_CHANGED", build, "ops.json", "connections", first
        )

    def test_sequence(self):
        flow = sequence()
        self.assertEqual([s["command"] for s in flow], [1, 3, 2, 4] * 4)
        self.assertEqual(flow[-1]["after"], [0, 0])
