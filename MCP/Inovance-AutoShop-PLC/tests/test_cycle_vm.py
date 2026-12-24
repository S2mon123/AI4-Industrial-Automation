import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src import core as c
from src.build import sequence
from src.cycle_vm import (
    INT_MAX,
    INT_MIN,
    MAX_CODE,
    MAX_DEPTH,
    MAX_SOURCE,
    MAX_TOKENS,
    compile_st,
    execute,
    exercise,
    wrap_int,
)
from src.h5u import FLAGS, WORDS, cycle
from src.ladder import DEFAULT

TYPES = {"A": "INT", "B": "INT", "C": "BOOL", "D": "BOOL"}


class Compiler(unittest.TestCase):
    def assertCode(self, code, fn, *args):
        with self.assertRaises(c.Problem) as caught:
            fn(*args)
        self.assertEqual(caught.exception.args[0].split()[0], code)

    def test_typed_program_and_branches(self):
        source = """// comment
        C := TRUE;
        IF C AND NOT D THEN
            A := 1;
        ELSIF D THEN
            A := 2;
        ELSE
            A := 3;
        END_IF;
        CASE A OF
            1: C := FALSE;
            2: C := TRUE;
        ELSE
            C := D;
        END_CASE;
        C := C OR (B = 0);
        """
        code = compile_st(source, TYPES)
        state = {k: False if v == "BOOL" else 0 for k, v in TYPES.items()}
        execute(code, state)
        self.assertEqual((state["A"], state["B"], state["C"], state["D"]), (1, 0, True, False))

    def test_int16_overflow_wraps(self):
        self.assertEqual(wrap_int(INT_MAX + 1), INT_MIN)
        self.assertEqual(wrap_int(INT_MIN - 1), INT_MAX)
        code = compile_st("A := 32767 + 1;", {"A": "INT"})
        state = {"A": 0}
        execute(code, state)
        self.assertEqual(state["A"], -32768)
        code = compile_st("A := A + 1;", {"A": "INT"})
        for start, expected in [(32767, -32768), (-32768, -32767)]:
            state["A"] = start
            execute(code, state)
            self.assertEqual(state["A"], expected)
        self.assertCode("ST_INT_RANGE", compile_st, "A := 32768;", {"A": "INT"})

    def test_eof_errors_are_diagnostic(self):
        for source in (
            "A := 1",
            "IF C THEN A := 1;",
            "CASE A OF 0: C := TRUE;",
            "A := 1; IF C THEN A := 2;",
        ):
            self.assertCode("ST_EOF", compile_st, source, TYPES)

    def test_syntax_mutations_fail_with_specific_code(self):
        mutations = [
            ("A := TRUE;", "ST_ASSIGN"),
            ("Z := TRUE;", "ST_REFERENCE"),
            ("C := 1;", "ST_ASSIGN"),
            ("A := C;", "ST_ASSIGN"),
            ("C := NOT A;", "ST_NOT"),
            ("C := A AND TRUE;", "ST_TYPES"),
            ("A := 1 + C;", "ST_TYPES"),
            ("C := C = 1;", "ST_TYPES"),
            ("CASE C OF 0: C := TRUE; END_CASE;", "ST_SELECTOR"),
            ("CASE A OF 0: C := TRUE; 0: C := FALSE; END_CASE;", "ST_DUPLICATE_LABEL"),
            ("CASE A OF 32768: C := TRUE; END_CASE;", "ST_CASE_RANGE"),
            ("A := 1; END_IF;", "ST_TRAILING"),
            ("A := 1; garbage", "ST_REFERENCE"),
            ("A := 1 @ 2;", "ST_EXPECTED_;"),
            ("IF C A := 1; END_IF;", "ST_EXPECTED_THEN"),
            ("CASE A OF 0 C := TRUE; END_CASE;", "ST_EXPECTED_:"),
            ("", "ST_EMPTY"),
            ("// only a comment\n", "ST_EMPTY"),
        ]
        for source, code in mutations:
            with self.subTest(source=source):
                self.assertCode(code, compile_st, source, TYPES)

    def test_nesting_depth_limit(self):
        nested = "(" * (MAX_DEPTH + 2) + "TRUE" + ")" * (MAX_DEPTH + 2)
        self.assertCode("ST_DEPTH", compile_st, "C := " + nested + ";", TYPES)
        blocks = (
            "IF C THEN " * (MAX_DEPTH + 2)
            + "C := FALSE;"
            + "END_IF;" * (MAX_DEPTH + 2)
        )
        self.assertCode("ST_DEPTH", compile_st, blocks, TYPES)
        ok = "C := " + "(" * 20 + "TRUE" + ")" * 20 + ";"
        state = {"C": False}
        execute(compile_st(ok, TYPES), state)
        self.assertIs(state["C"], True)

    def test_resource_limits(self):
        self.assertCode(
            "ST_SOURCE_LIMIT", compile_st, "A := B;" + " " * MAX_SOURCE, TYPES
        )
        statements = "A := B;" * (MAX_TOKENS // 4 + 1)
        self.assertCode("ST_TOKEN_LIMIT", compile_st, statements, TYPES)
        statements = "C := TRUE;\n" * (MAX_CODE // 2 + 1)
        self.assertCode("ST_CODE_LIMIT", compile_st, statements, TYPES)

    def test_vm_runtime_guards(self):
        self.assertCode("VM_OPCODE", execute, [["NOPE"]], {})
        self.assertCode("VM_JUMP", execute, [["JMP", 2]], {})
        self.assertCode("VM_JUMP", execute, [["JZ", 2]], {})
        self.assertCode("VM_REFERENCE", execute, [["LOAD", "Missing"]], {})
        self.assertCode("VM_STACK", execute, [["STORE", "A"]], {"A": 0})
        self.assertCode("VM_RANGE", execute, [["CONST", 40000]], {})
        self.assertCode(
            "VM_RANGE",
            execute,
            [["CONST", True], ["STORE", "C"], ["CONST", 40000], ["STORE", "A"]],
            {"A": 0, "C": False},
        )
        self.assertCode(
            "VM_TYPE",
            execute,
            [["CONST", True], ["NOT"], ["CONST", 1], ["AND"]],
            {},
        )
        self.assertCode(
            "VM_STACK",
            execute,
            [["CONST", True], ["STORE", "C"], ["LOAD", "C"]],
            {"C": False},
        )
        self.assertCode("VM_STEP_LIMIT", execute, [["JMP", 0]], {})

    def test_bool_results_are_booleans(self):
        code = compile_st("C := A = 1; D := C AND TRUE;", TYPES)
        state = {"A": 1, "B": 0, "C": False, "D": False}
        execute(code, state)
        self.assertIs(state["C"], True)
        self.assertIs(state["D"], True)

    def test_humidity_exercise(self):
        types = {k: "BOOL" for k in FLAGS} | {k: "INT" for k in WORDS}
        code = compile_st(cycle(sequence()), types)
        result = exercise(DEFAULT, code, types)
        self.assertEqual(result["status"], "PASS")
        self.assertEqual(len(result["trace"]), 16)
        self.assertEqual(result["trace"][0], [1, 1, 1, 1, 0])
        self.assertEqual(result["trace"][-1], [16, 4, 4, 0, 0])
        self.assertEqual(result["fault_cases"], 4)


if __name__ == "__main__":
    unittest.main()
