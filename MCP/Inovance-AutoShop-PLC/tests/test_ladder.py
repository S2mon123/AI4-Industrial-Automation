import copy
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src import core as c
from src.ladder import (
    DEFAULT,
    OPS,
    apply_extra,
    decode,
    encode,
    string,
    validate,
)

SEED = b"AutoShop" + bytes(1598 - 8)
PROGRAMS = {"HumidityCycle"}


def default_types():
    types = {}
    for _, items in DEFAULT:
        for _, symbol in items[:-1]:
            if symbol != "M8000":
                types[symbol] = "BOOL"
        op, symbol = items[-1]
        if op == 6:
            types[symbol] = "BOOL"
    return types


def contact(kind, symbol):
    return SimpleNamespace(kind=kind, symbol=symbol)


def rung(position, title, contacts, coil):
    return SimpleNamespace(position=position, title=title, contacts=contacts, coil=coil)


def part_offsets(data):
    count = int.from_bytes(data[217:219], "little")
    pos = 219
    offsets = []
    for _ in range(count):
        offsets.append(pos)
        pos += 67 + data[pos + 46]
    return offsets


class Ladder(unittest.TestCase):
    def assertCode(self, code, fn, *args):
        with self.assertRaises(c.Problem) as caught:
            fn(*args)
        self.assertEqual(caught.exception.args[0].split()[0], code)

    def test_default_validates_and_roundtrips(self):
        types = default_types()
        self.assertEqual(len(DEFAULT), 8)
        validate(DEFAULT, types, PROGRAMS)
        self.assertEqual(DEFAULT[0][1][-1], (5, "CALL HumidityCycle"))
        data = encode(SEED, DEFAULT)
        self.assertTrue(data.startswith(b"AutoShop"))
        self.assertNotEqual(data, SEED)
        self.assertEqual(decode(SEED, data), DEFAULT)

    def test_all_contact_ops_roundtrip(self):
        rungs = [
            (
                "应答接收指示",
                [(0, "AckPulse"), (1, "CycleFault"), (2, "StepAck"), (3, "StepAck"), (6, "Aux_Accept")],
            )
        ]
        self.assertEqual(decode(SEED, encode(SEED, rungs)), rungs)

    def test_encode_rejects_bad_seed_and_long_text(self):
        self.assertCode("LD_SEED", encode, SEED[:-1], DEFAULT)
        self.assertCode("LD_SEED", encode, b"NotShop" + SEED[7:], DEFAULT)
        self.assertCode("LD_TEXT_LIMIT", string, "x" * 240)

    def test_validation_specific_errors(self):
        types = default_types() | {"Count": "INT"}
        programs = PROGRAMS

        def mutated(index, **changes):
            data = copy.deepcopy(DEFAULT)
            title, items = data[index]
            data[index] = (changes.get("title", title), changes.get("items", items))
            return data

        self.assertCode("LD_NETWORK_LIMIT", validate, [], types, programs)
        self.assertCode(
            "LD_NETWORK_LIMIT",
            validate,
            [("n", [(0, "M8000"), (6, "Lamp")])] * 16,
            {"Lamp": "BOOL"},
            programs,
        )
        self.assertCode("LD_TITLE", validate, mutated(0, title=""), types, programs)
        self.assertCode("LD_TITLE", validate, mutated(0, title="n\n"), types, programs)
        self.assertCode("LD_TITLE", validate, mutated(0, title="x" * 200), types, programs)
        self.assertCode(
            "LD_COLUMNS", validate, mutated(0, items=[(0, "M8000")]), types, programs
        )
        self.assertCode(
            "LD_COLUMNS",
            validate,
            mutated(0, items=[(0, "M8000")] * 10 + [(6, "Lamp")]),
            types | {"Lamp": "BOOL"},
            programs,
        )
        self.assertCode(
            "LD_CONTACT",
            validate,
            [("n", [(9, "M8000"), (6, "Lamp")])],
            {"Lamp": "BOOL"},
            programs,
        )
        self.assertCode(
            "LD_CONTACT",
            validate,
            [("n", [(0, "Missing"), (6, "Lamp")])],
            {"Lamp": "BOOL"},
            programs,
        )
        self.assertCode(
            "LD_CONTACT",
            validate,
            [("n", [(0, "Count"), (6, "Lamp")])],
            types | {"Lamp": "BOOL"},
            programs,
        )
        self.assertCode(
            "LD_CALL", validate, [("n", [(0, "M8000"), (5, "CALL Missing")])], {}, programs
        )
        self.assertCode(
            "LD_COIL", validate, [("n", [(0, "M8000"), (6, "Count")])], types, programs
        )
        self.assertCode(
            "LD_COIL", validate, [("n", [(0, "M8000"), (6, "M8000")])], types, programs
        )
        self.assertCode(
            "LD_DUPLICATE_WRITER",
            validate,
            [
                ("a", [(0, "M8000"), (6, "Lamp")]),
                ("b", [(0, "M8000"), (6, "Lamp")]),
            ],
            {"Lamp": "BOOL"},
            programs,
        )

    def test_decode_rejects_corruption(self):
        data = encode(SEED, DEFAULT)
        offsets = part_offsets(data)
        active = offsets[1]
        cases = []
        cases.append(("LD_HEADER", b"X" + data[1:]))
        cases.append(("LD_COUNT", data[:217] + (16).to_bytes(2, "little") + data[219:]))
        cases.append(("LD_COUNT", data[:217] + (166).to_bytes(2, "little") + data[219:]))
        cases.append(
            ("LD_TRUNCATED", SEED[:217] + (17).to_bytes(2, "little") + b"\0\0")
        )
        cases.append(("LD_TRUNCATED", data[:240]))
        coordinate = bytearray(data)
        coordinate[active : active + 4] = (999).to_bytes(4, "little")
        cases.append(("LD_COORDINATE", bytes(coordinate)))
        order = bytearray(data)
        order[active : active + 4] = (101).to_bytes(4, "little")
        order[active + 10 : active + 12] = (1).to_bytes(2, "little")
        cases.append(("LD_ORDER", bytes(order)))
        gap = bytearray(data)
        gap[219 + 18 : 219 + 20] = (2).to_bytes(2, "little")
        cases.append(("LD_GAP", bytes(gap)))
        encoding = bytearray(data)
        encoding[219 + 47] = 255
        cases.append(("LD_ENCODING", bytes(encoding)))
        wiring = bytearray(data)
        wiring[-1] ^= 255
        cases.append(("LD_WIRING_MISMATCH", bytes(wiring)))
        for code, payload in cases:
            with self.subTest(code=code):
                self.assertCode(code, decode, SEED, payload)
        self.assertCode("LD_HEADER", decode, b"X" + SEED[1:], data)

    def test_extra_insertion_validation_and_atomicity(self):
        variables = default_types()
        original = dict(variables)
        extra = rung(
            9,
            "应答接收指示",
            [contact("NO", "AckPulse"), contact("NC", "CycleFault")],
            "Aux_Accept",
        )
        rungs, updated = apply_extra(DEFAULT, variables, [extra])
        self.assertEqual(len(rungs), 9)
        self.assertEqual(rungs[8][0], "应答接收指示")
        self.assertEqual(
            rungs[8][1], [(0, "AckPulse"), (1, "CycleFault"), (6, "Aux_Accept")]
        )
        self.assertEqual(variables, original)
        self.assertEqual(updated["Aux_Accept"], "BOOL")
        validate(rungs, updated, PROGRAMS)
        first = rung(1, "首网络", [contact("NO", "M8000")], "Aux_First")
        shifted, shifted_types = apply_extra(DEFAULT, variables, [first])
        self.assertEqual((shifted[0][0], shifted[1][1][-1]), ("首网络", (5, "CALL HumidityCycle")))
        validate(shifted, shifted_types, PROGRAMS)
        for position in (0, 10):
            self.assertCode(
                "LD_POSITION",
                apply_extra,
                DEFAULT,
                variables,
                [rung(position, "越界", [contact("NO", "M8000")], "Aux_Bad")],
            )
        self.assertCode(
            "LD_NEW_COIL_REQUIRED",
            apply_extra,
            DEFAULT,
            variables,
            [rung(9, "重复变量", [contact("NO", "M8000")], "AckPulse")],
        )
        self.assertCode(
            "LD_NEW_COIL_REQUIRED",
            apply_extra,
            DEFAULT,
            variables,
            [rung(9, "非辅助线圈", [contact("NO", "M8000")], "RunLamp")],
        )
        self.assertCode(
            "LD_CONTACT",
            apply_extra,
            DEFAULT,
            variables,
            [rung(9, "坏触点", [contact("XX", "M8000")], "Aux_Bad")],
        )
        sequence = [
            extra,
            rung(11, "越界", [contact("NO", "M8000")], "Aux_Bad"),
        ]
        self.assertCode("LD_POSITION", apply_extra, DEFAULT, variables, sequence)
        self.assertEqual(variables, original)
        self.assertEqual(set(OPS), {"NO", "NC", "RISE", "FALL"})


if __name__ == "__main__":
    unittest.main()
