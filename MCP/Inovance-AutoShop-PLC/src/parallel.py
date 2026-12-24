"""Native graph reader and bounded parallel-contact editing on a new project copy."""

import copy
import shutil
import struct

from . import core as c
from .ladder import ints, pack, string
from .migration import directory, dump, write
from .native_compile import validated_build


def parse(data):
    c.need(data[:8] == b"AutoShop" and data[20:23] == b"6.2", "GRAPH_VERSION")
    n = int.from_bytes(data[217:219], "little")
    pos = 219
    nodes = []
    c.need(0 < n < 10000, "GRAPH_LIMIT")
    for _ in range(n):
        values = list(struct.unpack_from("<IIHHHIHIIIIIIH", data, pos))
        length = data[pos + 46]
        text = data[pos + 47 : pos + 47 + length].decode("utf8")
        nodes.append(
            dict(
                v=values,
                text=text,
                tail=data[pos + 47 + length : pos + 67 + length].hex(),
            )
        )
        pos += 67 + length

    def u():
        nonlocal pos
        v = struct.unpack_from("<I", data, pos)[0]
        pos += 4
        return v

    count = u()
    c.need(count < 10000, "GRAPH_LIMIT")
    wires = []
    for _ in range(count):
        uid = u()
        a = u()
        c.need(a < 10000, "GRAPH_LIMIT")
        out = [u() for _ in range(a)]
        b = u()
        c.need(b < 10000, "GRAPH_LIMIT")
        inc = [u() for _ in range(b)]
        tail = data[pos : pos + 2].hex()
        pos += 2
        wires.append(dict(uid=uid, out=out, inc=inc, tail=tail))
    return dict(
        head=data[:217].hex(), nodes=nodes, wires=wires, footer=data[pos:].hex()
    )


def encode(g):
    data = bytes.fromhex(g["head"]) + pack("H", len(g["nodes"]))
    for x in g["nodes"]:
        data += (
            pack("IIHHHIHIIIIIIH", *x["v"])
            + string(x["text"])
            + bytes.fromhex(x["tail"])
        )
    data += ints(len(g["wires"]))
    for w in g["wires"]:
        data += ints(
            w["uid"], len(w["out"]), *w["out"], len(w["inc"]), *w["inc"]
        ) + bytes.fromhex(w["tail"])
    return data + bytes.fromhex(g["footer"])


def check(g):
    nodes = {x["v"][0]: x for x in g["nodes"]}
    wires = {x["uid"]: x for x in g["wires"]}
    c.need(
        len(nodes) == len(g["nodes"]) and len(wires) == len(g["wires"]),
        "DUPLICATE_GRAPH_ID",
    )
    for x in g["nodes"]:
        v = x["v"]
        if v[1] == 11:
            continue
        c.need(v[11] in wires and v[12] in wires, "MISSING_WIRE")
        c.need(
            v[0] in wires[v[11]]["out"] and v[0] in wires[v[12]]["inc"],
            "NODE_WIRE_MISMATCH",
        )
    for w in g["wires"]:
        c.need(
            all(x in nodes and nodes[x]["v"][11] == w["uid"] for x in w["out"]),
            "WIRE_OUT_MISMATCH",
        )
        c.need(
            all(x in nodes and nodes[x]["v"][12] == w["uid"] for x in w["inc"]),
            "WIRE_IN_MISMATCH",
        )
    return True


def mutate(folder, action, symbol="CycleDone", kind="NO", network=9):
    source = validated_build(folder)
    project = c.safe(folder + "/H5U")
    data = (project / "MAIN.LD").read_bytes()
    g = parse(data)
    c.need(encode(g) == data, "GRAPH_ROUNDTRIP")
    check(g)
    before = copy.deepcopy(g)
    c.need(network in (2, 9), "NETWORK_SCOPE")
    target_id = (3 * (network - 1) + 1) * 100
    branch_id = target_id + 200
    downstream_id = target_id + 1
    branch_row = 3 * (network - 1) + 3
    # Network 9 has row 25 main path and a spare row 26. Restrict this proof to the existing Aux network.
    target = next((x for x in g["nodes"] if x["v"][0] == target_id), None)
    c.need(target is not None and target["v"][1] in (0, 1, 2, 3), "AUX_SOURCE_REQUIRED")
    from .h5u import decode_table

    types = dict(decode_table((project / "变量表.gvt").read_bytes()))
    c.need(types.get(symbol) == "BOOL" and kind in ("NO", "NC"), "BRANCH_BOOL")
    branch = next(
        (x for x in g["nodes"] if x["v"][0] == branch_id and x["v"][1] != 11), None
    )
    if action == "insert":
        c.need(branch is None, "BRANCH_EXISTS")
        branch = copy.deepcopy(target)
        branch["v"][0] = branch["v"][7] = branch_id
        branch["v"][5] = branch_row
        branch["v"][1] = 0 if kind == "NO" else 1
        branch["text"] = symbol
        g["nodes"].append(branch)
        for w in g["wires"]:
            if w["uid"] == target["v"][11]:
                w["out"].append(branch_id)
            if w["uid"] == target["v"][12]:
                w["inc"].append(branch_id)
    elif action == "replace":
        c.need(branch is not None, "BRANCH_MISSING")
        branch["text"] = symbol
        branch["v"][1] = 0 if kind == "NO" else 1
    else:
        c.need(action == "delete" and branch is not None, "BRANCH_MISSING")
        g["nodes"].remove(branch)
        for w in g["wires"]:
            w["out"] = [x for x in w["out"] if x != branch_id]
            w["inc"] = [x for x in w["inc"] if x != branch_id]
    # Active contacts use odd grid rows. Expand network 9 by three grid rows,
    # moving only following empty network headers, preserving networks 1-8.
    delta = 3 if action == "insert" else -3 if action == "delete" else 0
    for x in g["nodes"]:
        if x["v"][1] == 11 and x["v"][6] >= network + 1:
            x["v"][0] += delta * 100
            x["v"][5] += delta
            x["v"][7] += delta * 100
    # Native join geometry marks the downstream cell as a vertical merge.
    downstream = next(x for x in g["nodes"] if x["v"][0] == downstream_id)
    downstream["v"][9] = 0 if action == "delete" else 1
    for x in g["nodes"]:
        if x["v"][0] == branch_id:
            x["tail"] = (ints(x["v"][1]) + bytes.fromhex(x["tail"])[4:]).hex()
    # Existing footer has max wire id, row indices and node order list. Preserve all except node count and appended ID.
    footer = bytes.fromhex(before["footer"])
    footer = bytearray(footer)
    for j in range(network, 15):
        old = struct.unpack_from("<H", footer, 14 + 2 * j)[0]
        struct.pack_into("<H", footer, 14 + 2 * j, old + delta)
    footer = bytes(footer)
    offset = len(footer) - 8 - 8 * len(before["nodes"])
    c.need(
        int.from_bytes(footer[offset : offset + 4], "little") == len(before["nodes"]),
        "FOOTER_COUNT",
    )
    g["footer"] = (
        footer[:offset]
        + ints(len(g["nodes"]))
        + b"".join(ints(x["v"][0], 0xFFFFFFFF) for x in g["nodes"])
        + footer[-4:]
    ).hex()
    check(g)
    after = encode(g)
    c.need(parse(after) == g, "GRAPH_WRITE_VERIFY")
    unchanged = all(
        x == next(y for y in g["nodes"] if y["v"][0] == x["v"][0])
        for x in before["nodes"]
        if x["v"][0] not in (branch_id, downstream_id) and x["v"][1] != 11
    )
    c.need(unchanged, "OTHER_NODES_CHANGED")
    token, out = directory()
    shutil.copytree(project, out / "H5U")
    (out / "H5U/MAIN.LD").write_bytes(after)
    for name in ["sources.json", "variables.json"]:
        write(out / name, c.read(folder + "/" + name, [".json"]))
    record = dict(
        source,
        directory=token,
        sha256={
            x.name: c.digest(x.read_bytes())
            for x in (out / "H5U").iterdir()
            if x.is_file()
        },
        native_compile=False,
        cli_static=None,
    )
    write(out / "result.json", dump(record))
    result = dict(
        directory=token,
        status="PARALLEL_GRAPH_WRITTEN",
        action=action,
        before_sha256=c.digest(data),
        after_sha256=c.digest(after),
        unchanged_existing_nodes=unchanged,
        scope=f"network {network} / H5U 6.2",
        before=before,
        after=g,
        full_file_serialization=True,
        native_compile=False,
    )
    write(out / "parallel-edit.json", dump(result))
    return result
