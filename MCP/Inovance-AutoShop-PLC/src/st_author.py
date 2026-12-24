"""Author a fresh internal three-acknowledgement controller from its bounded requirement."""

import json
import shutil

from . import core as c
from .h5u import decode_table, encode_table
from .ladder import decode, encode, validate
from .migration import directory, dump, write
from .native_compile import toolchain, validated_build, worker_call, worker_path


def author(folder):
    source = validated_build(folder)
    token, out = directory()
    p = out / "H5U"
    shutil.copytree(c.safe(folder + "/H5U"), p)
    types = dict(decode_table((p / "变量表.gvt").read_bytes()))
    added = {
        k: "BOOL"
        for k in [
            "TrialReset",
            "TrialStart",
            "TrialAck",
            "TrialPrev",
            "TrialActive",
            "TrialDone",
        ]
    }
    added["TrialCount"] = "INT"
    c.need(not set(added) & set(types), "COUNTER_ALREADY_PRESENT")
    types.update(added)
    (p / "变量表.gvt").write_bytes(
        encode_table(c.read("H5U_Base/变量表.gvt", [".gvt"]), types)
    )
    code = """IF TrialReset THEN
 TrialCount := 0;
 TrialActive := FALSE;
 TrialDone := FALSE;
 TrialPrev := TrialAck;
ELSE
 IF TrialStart AND NOT TrialDone THEN TrialActive := TRUE; END_IF;
 IF TrialActive AND TrialAck AND NOT TrialPrev THEN
  TrialCount := TrialCount + 1;
  IF TrialCount >= 3 THEN TrialActive := FALSE; TrialDone := TRUE; END_IF;
 END_IF;
 TrialPrev := TrialAck;
END_IF;
"""
    root, _ = toolchain()
    ready, r, exitcode, stderr = worker_call(
        worker_path(),
        root,
        "upsert_st_pou",
        dict(projectPath=str(p), pouName="AuthoredThreeAck", pouKind="SBR", code=code),
    )
    c.need(r.get("ok") and exitcode == 0, "ST_NATIVE_WRITE_FAILED")
    seed = c.read("H5U_Base/MAIN.LD", [".ld"])
    before = decode(seed, (p / "MAIN.LD").read_bytes())
    after = before + [
        ("新编三次应答计数", [(0, "M8000"), (5, "CALL AuthoredThreeAck")])
    ]
    validate(after, types, source["subprograms"] + ["AuthoredThreeAck"])
    (p / "MAIN.LD").write_bytes(encode(seed, after))
    _, opened, exitcode, _ = worker_call(
        worker_path(), root, "inspect_project", dict(projectPath=str(p))
    )
    c.need(opened.get("ok") and exitcode == 0, "ST_REOPEN_FAILED")
    item = next(
        (x for x in opened.get("pous", []) if x.get("name") == "AuthoredThreeAck"), {}
    )
    text = item.get("source", item.get("code", item.get("text", "")))
    c.need(text.replace("\r\n", "\n").strip() == code.strip(), "ST_BODY_MISMATCH")
    old_sources = json.loads(c.read(folder + "/sources.json", [".json"]))
    old_sources["AuthoredThreeAck"] = code
    write(out / "sources.json", dump(old_sources))
    write(out / "variables.json", dump(types))
    hashes = {f.name: c.digest(f.read_bytes()) for f in p.iterdir() if f.is_file()}
    record = dict(
        source,
        directory=token,
        sha256=hashes,
        native_compile=False,
        cli_static=None,
        subprograms=source["subprograms"] + ["AuthoredThreeAck"],
        variables=len(types),
    )
    write(out / "result.json", dump(record))
    evidence = dict(
        status="NATIVE_ST_AUTHORED_READBACK",
        directory=token,
        requirements="启动后按应答上升沿计数，三次完成，复位清零，不使用物理 I/O",
        source=code,
        source_sha256=c.digest(code.encode()),
        pou=item,
        added_variables=added,
        original_networks_unchanged=before
        == decode(seed, (p / "MAIN.LD").read_bytes())[:-1],
        native_compile=False,
        worker_ready=ready,
    )
    write(out / "authored-st.json", dump(evidence))
    return evidence
