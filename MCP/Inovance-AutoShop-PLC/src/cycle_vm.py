"""Small typed compiler for the BOOL/INT subset used by HumidityCycle."""

import re

from . import core as c

INT_MIN = -32768
INT_MAX = 32767
MAX_SOURCE = 65536
MAX_TOKENS = 16384
MAX_CODE = 4096
MAX_DEPTH = 48
MAX_STACK = 96
MAX_STEPS = 65536
TOKEN = re.compile(r"//[^\n]*|:=|[A-Za-z_]\w*|\d+|\S")
EOF = object()
TERMINATORS = frozenset(("ELSE", "ELSIF", "END_IF", "END_CASE"))
PRECEDENCE = {"OR": 1, "AND": 2, "=": 3, "+": 4}


def wrap_int(value):
    """Return the signed 16-bit representation of an INT result."""
    c.need(type(value) is int, "VM_RANGE")
    return ((value + 32768) % 65536) - 32768


def compile_st(source, types):
    c.need(type(source) is str and len(source) <= MAX_SOURCE, "ST_SOURCE_LIMIT")
    c.need(isinstance(types, dict), "ST_TYPES")
    tokens = [t for t in TOKEN.findall(source) if not t.startswith("//")]
    c.need(len(tokens) <= MAX_TOKENS, "ST_TOKEN_LIMIT")
    tokens.append(EOF)
    pc = 0
    code = []

    def current():
        c.need(pc < len(tokens), "ST_EOF")
        return tokens[pc]

    def take(expected=None):
        nonlocal pc
        v = current()
        if v is EOF:
            raise c.Problem("ST_EOF")
        c.need(
            expected is None or v == expected, "ST_EXPECTED_" + str(expected), pc + 1
        )
        pc += 1
        return v

    def emit(*args):
        c.need(len(code) < MAX_CODE, "ST_CODE_LIMIT")
        code.append(list(args))
        return len(code) - 1

    def expr(level=0, depth=0):
        c.need(depth <= MAX_DEPTH, "ST_DEPTH")
        x = take()
        if x == "(":
            typ = expr(0, depth + 1)
            take(")")
        elif x == "NOT":
            typ = expr(5, depth + 1)
            c.need(typ == "BOOL", "ST_NOT")
            emit("NOT")
        elif x in ("TRUE", "FALSE"):
            emit("CONST", x == "TRUE")
            typ = "BOOL"
        elif x.isdigit():
            c.need(int(x) <= INT_MAX, "ST_INT_RANGE")
            emit("CONST", int(x))
            typ = "INT"
        else:
            typ = types.get(x)
            c.need(typ in ("BOOL", "INT"), "ST_REFERENCE", pc)
            emit("LOAD", x)
        while PRECEDENCE.get(tokens[pc], 0) > level:
            op = take()
            right = expr(PRECEDENCE[op], depth + 1)
            c.need(
                right == typ
                and (op == "=" or typ == ("INT" if op == "+" else "BOOL")),
                "ST_TYPES",
                pc,
            )
            emit(op)
            if op == "=":
                typ = "BOOL"
        return typ

    def block(depth=0):
        c.need(depth <= MAX_DEPTH, "ST_DEPTH")
        while True:
            token = current()
            if (
                token is EOF
                or token in TERMINATORS
                or (isinstance(token, str) and token.isdigit())
            ):
                break
            x = take()
            if x in ("IF", "CASE"):
                end = []
                if x == "CASE":
                    selector = take()
                    c.need(types.get(selector) == "INT", "ST_SELECTOR")
                    take("OF")
                    labels = set()
                while True:
                    if x == "IF":
                        c.need(expr(0, depth + 1) == "BOOL", "ST_CONDITION")
                        take("THEN")
                    else:
                        label = take()
                        c.need(label.isdigit(), "ST_CASE_LABEL")
                        value = int(label)
                        c.need(value <= INT_MAX, "ST_CASE_RANGE")
                        c.need(value not in labels, "ST_DUPLICATE_LABEL")
                        labels.add(value)
                        take(":")
                        emit("LOAD", selector)
                        emit("CONST", value)
                        emit("=")
                    skip = emit("JZ", 0)
                    block(depth + 1)
                    end.append(emit("JMP", 0))
                    code[skip][1] = len(code)
                    if x == "IF" and current() == "ELSIF":
                        take()
                    elif x != "CASE" or not (
                        isinstance(current(), str) and current().isdigit()
                    ):
                        break
                if current() == "ELSE":
                    take()
                    block(depth + 1)
                take("END_" + x)
                for j in end:
                    code[j][1] = len(code)
            else:
                c.need(
                    x in types and types.get(x) in ("BOOL", "INT"),
                    "ST_REFERENCE",
                    pc,
                )
                take(":=")
                c.need(expr(0, depth + 1) == types[x], "ST_ASSIGN", pc)
                emit("STORE", x)
            take(";")

    block()
    c.need(current() is EOF, "ST_TRAILING", pc + 1)
    pc = len(tokens)
    c.need(code, "ST_EMPTY")
    return code


def execute(code, state):
    stack = []
    pc = 0
    steps = 0

    def pop():
        c.need(stack, "VM_STACK")
        return stack.pop()

    def push(value):
        c.need(len(stack) < MAX_STACK, "VM_STACK")
        stack.append(value)

    def valid(value):
        return type(value) is bool or (
            type(value) is int and INT_MIN <= value <= INT_MAX
        )

    while pc < len(code):
        steps += 1
        c.need(steps <= MAX_STEPS, "VM_STEP_LIMIT")
        ins = code[pc]
        c.need(isinstance(ins, list) and ins, "VM_OPCODE")
        op, *a = ins
        pc += 1
        if op == "LOAD":
            c.need(len(a) == 1 and a[0] in state, "VM_REFERENCE")
            value = state[a[0]]
            c.need(valid(value), "VM_RANGE")
            push(value)
        elif op == "CONST":
            c.need(len(a) == 1 and valid(a[0]), "VM_RANGE")
            push(a[0])
        elif op == "STORE":
            c.need(len(a) == 1 and type(a[0]) is str, "VM_OPCODE")
            value = pop()
            c.need(valid(value), "VM_RANGE")
            state[a[0]] = value
        elif op == "JMP":
            c.need(len(a) == 1 and type(a[0]) is int, "VM_JUMP")
            c.need(0 <= a[0] <= len(code), "VM_JUMP")
            pc = a[0]
        elif op == "JZ":
            c.need(len(a) == 1 and type(a[0]) is int, "VM_JUMP")
            c.need(0 <= a[0] <= len(code), "VM_JUMP")
            value = pop()
            c.need(type(value) is bool, "VM_TYPE")
            if not value:
                pc = a[0]
        elif op == "NOT":
            c.need(not a, "VM_OPCODE")
            value = pop()
            c.need(type(value) is bool, "VM_TYPE")
            push(not value)
        elif op in ("AND", "OR", "=", "+"):
            c.need(not a, "VM_OPCODE")
            y, x = pop(), pop()
            if op in ("AND", "OR"):
                c.need(type(x) is bool and type(y) is bool, "VM_TYPE")
                push(x and y if op == "AND" else x or y)
            elif op == "=":
                c.need(type(x) is type(y) and valid(x), "VM_TYPE")
                push(x == y)
            else:
                c.need(type(x) is int and type(y) is int, "VM_TYPE")
                push(wrap_int(x + y))
        else:
            raise c.Problem("VM_OPCODE")
    c.need(not stack, "VM_STACK")


def exercise(rungs, code, types):
    state = {k: False if t == "BOOL" else 0 for k, t in types.items()}
    state["M8000"] = True
    memory = {}

    def scan(**inputs):
        state.update(inputs)
        for i, (_, items) in enumerate(rungs):
            power = True
            for j, (op, name) in enumerate(items[:-1]):
                v = state[name]
                prev = memory.get((i, j), False)
                memory[i, j] = v
                power = power and (v, not v, v and not prev, prev and not v)[op]
            op, name = items[-1]
            if op == 6:
                state[name] = power
            elif power:
                execute(code, state)

    def start():
        scan(
            CycleReset=True,
            SimPermit=True,
            CycleStart=False,
            RobotFault=False,
            CycleStop=False,
            StepAck=False,
        )
        scan(CycleReset=False, CycleStart=True)
        c.need(state["RunLamp"] and state["CycleStep"] == 1, "VM_START")

    start()
    trace = []
    for i in range(16):
        station = i // 4 + 1
        command = [1, 3, 2, 4][i % 4]
        c.need(
            (state["StationId"], state["RobotCmd"], state["TargetDeg"])
            == (station, command, (station - 1) * 90),
            "VM_COMMAND",
        )
        scan(CycleStart=False, StepAck=True, AckStation=station, AckCommand=command)
        c.need(state["AckPulse"] and state["CycleStep"] == i + 2, "VM_ACK")
        scan()
        c.need(not state["AckPulse"] and state["CycleStep"] == i + 2, "VM_HELD")
        scan(StepAck=False)
        c.need(state["ReleasePulse"], "VM_FALL")
        boxes = [state["BoxOne"], state["BoxTwo"]]
        c.need(
            boxes == [station if command == 1 else 0, station if command == 2 else 0],
            "VM_BOXES",
        )
        trace.append([i + 1, station, command, *boxes])
    c.need(state["DoneLamp"] and not state["RunLamp"], "VM_DONE")
    for fault in [
        dict(StepAck=True, AckStation=2, AckCommand=1),
        dict(RobotFault=True),
        dict(SimPermit=False),
        dict(CycleStop=True),
    ]:
        start()
        scan(**fault)
        c.need(
            state["FaultLamp"] and state["RobotCmd"] == 0 and not state["CycleActive"],
            "VM_FAULT",
        )
    return dict(trace=trace, fault_cases=4, held_ack=True, status="PASS")
