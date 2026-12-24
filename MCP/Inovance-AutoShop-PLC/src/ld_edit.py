"""Read an existing bounded native LD, edit its nodes, and rebuild its serialized file."""

import copy
import json
import shutil
import struct

from . import core as c
from . import ladder as ld
from .cycle_vm import compile_st, exercise
from .h5u import decode_table
from .migration import directory, dump, write
from .native_compile import validated_build


def records(data):
    count = int.from_bytes(data[217:219], "little")
    pos = 219
    groups = {}
    for _ in range(count):
        c.need(pos + 67 <= len(data), "LD_RECORD")
        uid, op, _, col, _, row, net = struct.unpack_from("<IIHHHIH", data, pos)
        size = 67 + data[pos + 46]
        group = net - 1 if op == 11 else row // 3
        groups.setdefault(group, []).append(data[pos : pos + size])
        pos += size
    return {k: c.digest(b"".join(v)) for k, v in groups.items()}


def edit(folder, sha, operations):
    source = validated_build(folder)
    project = c.safe(folder + "/H5U")
    before = c.read(folder + "/H5U/MAIN.LD", [".ld"])
    c.need(c.digest(before) == sha, "STALE_LD")
    seed = c.read("H5U_Base/MAIN.LD", [".ld"])
    old = ld.decode(seed, before)
    new = copy.deepcopy(old)
    types = dict(decode_table(c.read(folder + "/H5U/变量表.gvt", [".gvt"])))
    touched = set()
    for op in operations:
        index = op.network - 1
        c.need(0 <= index < len(new), "NETWORK_INDEX")
        touched.add(index)
        items = new[index][1]
        col = op.element - 1
        if op.action == "insert":
            c.need(0 <= col < len(items) and op.kind in ld.OPS, "CONTACT_POSITION")
            items.insert(col, (ld.OPS[op.kind], op.symbol))
        elif op.action == "delete":
            c.need(0 <= col < len(items) - 1 and len(items) > 2, "DELETE_CONTACT_ONLY")
            items.pop(col)
        else:
            c.need(0 <= col < len(items), "ELEMENT_INDEX")
            if col == len(items) - 1:
                c.need(op.kind in ("COIL", "CALL"), "ENDPOINT_REQUIRED")
                items[col] = (
                    (6, op.symbol) if op.kind == "COIL" else (5, "CALL " + op.symbol)
                )
            else:
                c.need(op.kind in ld.OPS, "CONTACT_REQUIRED")
                items[col] = (ld.OPS[op.kind], op.symbol)
    ld.validate(new, types, source["subprograms"])
    after = ld.encode(seed, new)
    c.need(ld.decode(seed, after) == new, "LD_READBACK")
    # Global file offsets and connectivity table are regenerated. Per-network native node records are compared.
    a, b = records(before), records(after)
    c.need(
        all(a[k] == b[k] for k in a if k not in touched), "UNRELATED_RECORDS_CHANGED"
    )
    sources = json.loads(c.read(folder + "/sources.json", [".json"]))
    tests = exercise(new, compile_st(sources["HumidityCycle"], types), types)
    token, out = directory()
    shutil.copytree(project, out / "H5U")
    (out / "H5U/MAIN.LD").write_bytes(after)
    c.need(ld.decode(seed, (out / "H5U/MAIN.LD").read_bytes()) == new, "DISK_READBACK")
    for name in ["sources.json", "variables.json"]:
        write(out / name, c.read(folder + "/" + name, [".json"]))
    hashes = {
        p.name: c.digest(p.read_bytes()) for p in (out / "H5U").iterdir() if p.is_file()
    }
    result = dict(
        source, directory=token, sha256=hashes, native_compile=False, cli_static=None
    )
    write(out / "result.json", dump(result))
    evidence = dict(
        status="NATIVE_FILE_EDITED",
        directory=token,
        scope="H5U 6.2 plugin-compatible serial networks",
        serialization="whole LD file rewritten from parsed existing nodes",
        native_compile=False,
        touched=[i + 1 for i in sorted(touched)],
        operations=[x.model_dump() for x in operations],
        before_sha256=c.digest(before),
        after_sha256=c.digest(after),
        diff=[
            dict(network=i + 1, before=old[i], after=new[i]) for i in sorted(touched)
        ],
        unchanged_networks=[
            dict(
                network=k + 1,
                semantic_match=old[k] == new[k],
                native_node_records_match=a[k] == b[k],
                sha256=b[k],
            )
            for k in range(len(old))
            if k not in touched
        ],
        before=old,
        after=new,
        tests=tests,
    )
    write(out / "element-edit.json", dump(evidence))
    return evidence
