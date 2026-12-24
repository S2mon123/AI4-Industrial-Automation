"""Serialize the bounded set of series rungs found in the local AutoShop LD layout."""

import struct

from . import core as c


def pack(fmt, *v):
    return struct.pack("<" + fmt, *v)


def ints(*v):
    return pack("I" * len(v), *v)


def string(s):
    b = s.encode("utf8")
    c.need(len(b) < 240, "LD_TEXT_LIMIT")
    return bytes([len(b)]) + b


def encode(seed, rungs):
    c.need(len(seed) == 1598 and seed[:8] == b"AutoShop", "LD_SEED")
    head = bytearray(seed[:217])
    suffix = ints(0xFFFFFFFF, 0, 9999)
    parts = {}
    wires = {0: [[], []]}
    active = []

    def part(id, op, col, row, net, src, dst):
        return pack("IIHHHIHIIIIII", id, op, 0, col, 0, row, net, id, 0, 0, 0, src, dst)

    for i in range(15):
        title = rungs[i][0] if i < len(rungs) else "网络注释"
        parts[i * 300] = (
            part(i * 300, 11, 0, 3 * i, i + 1, 0, 0)
            + pack("H", 12)
            + string(title)
            + ints(11, 1)
            + suffix
        )
        if i >= len(rungs):
            continue
        previous = 0
        for col, (op, operand) in enumerate(rungs[i][1]):
            row = 3 * i + 1
            uid = row * 100 + col
            node = 10 + uid
            parts[uid] = (
                part(uid, op, col, row, 0, previous, node)
                + pack("H", 2 if op == 5 else 1)
                + string(operand)
                + ints(op, 2)
                + suffix
            )
            wires[previous][0].append(uid)
            wires[node] = [[], [uid]]
            previous = node
            active.append(uid)
    result = head + pack("H", len(parts)) + b"".join(parts.values()) + ints(len(wires))
    for k, (out, inc) in wires.items():
        result += ints(k, len(out), *out, len(inc), *inc) + pack("H", 0)
    result += (
        pack("H", 0) + ints(255, max(wires) + 1, 15) + pack("15H", *range(0, 45, 3))
    )
    result += (
        ints(len(rungs))
        + pack("H" * len(rungs), *[3 * i + 1 for i in range(len(rungs))])
        + ints(len(parts))
    )
    for uid in parts:
        result += ints(uid, 0xFFFFFFFF)
    return bytes(result) + bytes.fromhex("fffeff00")


OPS = {"NO": 0, "NC": 1, "RISE": 2, "FALL": 3}
DEFAULT = [
    ("湿度工装循环", [(0, "M8000"), (5, "CALL HumidityCycle")]),
    ("循环运行指示", [(0, "CycleActive"), (1, "CycleFault"), (6, "RunLamp")]),
    ("等待动作应答", [(0, "RunLamp"), (1, "StepAck"), (6, "WaitLamp")]),
    ("应答上升沿", [(2, "StepAck"), (6, "AckPulse")]),
    ("应答释放沿", [(3, "StepAck"), (6, "ReleasePulse")]),
    ("故障指示", [(0, "CycleFault"), (6, "FaultLamp")]),
    ("四工装全部完成", [(0, "CycleDone"), (1, "CycleFault"), (6, "DoneLamp")]),
    (
        "复位后启动就绪",
        [
            (0, "SimPermit"),
            (1, "CycleStop"),
            (1, "RobotFault"),
            (1, "CycleActive"),
            (1, "CycleFault"),
            (1, "CycleDone"),
            (1, "StepAck"),
            (1, "CycleReset"),
            (6, "ReadyLamp"),
        ],
    ),
]


def validate(rungs, types, programs):
    c.need(1 <= len(rungs) <= 15, "LD_NETWORK_LIMIT")
    writers = set()
    for i, (title, items) in enumerate(rungs, 1):
        c.need(
            title.strip()
            and len(title.encode()) < 200
            and not any(ord(ch) < 32 for ch in title),
            "LD_TITLE",
            i,
        )
        c.need(2 <= len(items) <= 10, "LD_COLUMNS", i)
        for op, symbol in items[:-1]:
            c.need(
                op in OPS.values()
                and (symbol == "M8000" or types.get(symbol) == "BOOL"),
                "LD_CONTACT",
                i,
            )
        op, name = items[-1]
        if op == 5:
            c.need(name.startswith("CALL ") and name[5:] in programs, "LD_CALL", i)
        else:
            c.need(
                op == 6 and types.get(name) == "BOOL" and name != "M8000", "LD_COIL", i
            )
        c.need(name not in writers, "LD_DUPLICATE_WRITER", i)
        writers.add(name)


def decode(seed, data):
    """Decode the plugin's own series networks, rejecting altered metadata and wiring."""
    c.need(len(data) > 219 and data[:217] == seed[:217], "LD_HEADER")
    count = int.from_bytes(data[217:219], "little")
    c.need(17 <= count <= 165, "LD_COUNT")
    pos = 219
    titles = {}
    rows = {}
    for _ in range(count):
        c.need(pos + 67 <= len(data), "LD_TRUNCATED")
        uid, op, _, col, _, row, net = struct.unpack_from("<IIHHHIH", data, pos)
        length = data[pos + 46]
        try:
            name = data[pos + 47 : pos + 47 + length].decode("utf8")
        except UnicodeError as e:
            raise c.Problem("LD_ENCODING") from e
        pos += 67 + length
        c.need(uid == row * 100 + col, "LD_COORDINATE")
        if op == 11:
            titles[net] = name
        else:
            c.need(
                row % 3 == 1 and col == len(rows.setdefault(row // 3, [])), "LD_ORDER"
            )
            rows[row // 3].append((op, name))
    c.need(
        1 <= len(rows) <= 15
        and set(rows) == set(range(len(rows)))
        and set(titles) == set(range(1, 16)),
        "LD_GAP",
    )
    rungs = [(titles[i + 1], rows[i]) for i in range(len(rows))]
    c.need(encode(seed, rungs) == data, "LD_WIRING_MISMATCH")
    return rungs


def apply_extra(rungs, variables, extra):
    """Apply ordered extra networks without mutating the caller's inputs."""
    rungs = list(rungs)
    updated = dict(variables)
    for _, items in rungs:
        if items and items[-1][0] == 6:
            updated[items[-1][1]] = "BOOL"
    for x in extra:
        position = getattr(x, "position", None)
        c.need(
            type(position) is int and 1 <= position <= len(rungs) + 1,
            "LD_POSITION",
        )
        c.need(
            x.coil.startswith("Aux_") and x.coil not in updated,
            "LD_NEW_COIL_REQUIRED",
        )
        contacts = []
        for t in x.contacts:
            c.need(t.kind in OPS, "LD_CONTACT")
            contacts.append((OPS[t.kind], t.symbol))
        updated[x.coil] = "BOOL"
        rungs.insert(position - 1, (x.title, contacts + [(6, x.coil)]))
    return rungs, updated


def install(project, variables, programs, extra):
    from .cycle_vm import compile_st, exercise

    rungs, updated = apply_extra(DEFAULT, variables, extra)
    validate(rungs, updated, programs)
    path = project / "MAIN.LD"
    seed = path.read_bytes()
    c.need(
        c.digest(seed)
        == "7749345a5354cd0fe0b0be492f22a961f108bdad6a1f7b111b20cf4f1b016fd4",
        "LD_NONBLANK",
    )
    payload = encode(seed, rungs)
    actual = decode(seed, payload)
    c.need(actual == rungs, "LD_READBACK")
    code = compile_st(programs["HumidityCycle"], updated)
    tests = exercise(actual, code, updated)
    path.write_bytes(payload)
    c.need(decode(seed, path.read_bytes()) == rungs, "LD_READBACK")
    variables.clear()
    variables.update(updated)
    return dict(
        networks=actual,
        instructions=code,
        tests=tests,
        ld_sha256=c.digest(path.read_bytes()),
        backend="offline_vm",
        native_compile=False,
    )
