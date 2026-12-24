"""File-only AutoShop adapter for the isolated, synthetic H5U baseline."""

import csv
import json
import os
import re
import shutil
import subprocess
from pathlib import Path

from . import core as c
from .migration import directory, dump, write

CLI_SHA = "36d8675bff2b988c9090c97e9d39c5383b95c04d8e9a581988f81664cfdcdc8e"
BASE_SHA = "4272db797137c4fc6ef5d03a14ac4573b0765e632d5861605d6e5e0398665d04"
NAMES = [
    "HwComm",
    "PcRegs",
    "AxisReview",
    "Stations",
    "AutoMode",
    "CallOrder",
    "ClampState",
    "RobotSeq",
    "JogHalf",
]
FLAGS = "CycleReset CycleStart CycleStop StepAck AckPrev CycleActive CycleDone CycleFault RobotFault AckEdge StartPrev StartEdge SimPermit".split()
WORDS = (
    "CycleStep StationId RobotCmd BoxOne BoxTwo AckStation AckCommand TargetDeg".split()
)


def cycle(flow):
    c.need(
        [(s["station"], s["command"]) for s in flow]
        == [(i, j) for i in range(1, 5) for j in (1, 3, 2, 4)],
        "FLOW_MISMATCH",
    )
    lines = [
        "// Internal model only. No physical outputs.",
        "AckEdge := StepAck AND NOT AckPrev;",
        "AckPrev := StepAck;",
        "StartEdge := CycleStart AND NOT StartPrev;",
        "StartPrev := CycleStart;",
        "IF CycleReset THEN",
        " CycleStep := 0; CycleDone := FALSE; CycleFault := FALSE;",
        " CycleActive := FALSE; BoxOne := 0; BoxTwo := 0; StationId := 0; RobotCmd := 0; TargetDeg := 0;",
        "ELSIF RobotFault OR CycleStop OR NOT SimPermit THEN",
        " IF CycleActive OR RobotFault THEN CycleFault := TRUE; END_IF;",
        " CycleActive := FALSE; RobotCmd := 0;",
        "ELSIF StartEdge AND NOT CycleFault AND NOT CycleActive AND NOT CycleDone AND NOT StepAck THEN",
        " CycleStep := 1; CycleActive := TRUE;",
        "ELSIF CycleActive AND AckEdge THEN",
        " IF (AckStation = StationId) AND (AckCommand = RobotCmd) THEN",
        "  CASE CycleStep OF",
    ]
    for t in flow:
        box = "BoxOne" if t["box"] == 1 else "BoxTwo"
        loading = t["command"] in (1, 2)
        lines.append(
            f"  {t['step']}: IF {box} = {0 if loading else t['station']} THEN {box} := {t['station'] if loading else 0}; CycleStep := CycleStep + 1; ELSE CycleFault := TRUE; END_IF;"
        )
    lines += [
        "  ELSE CycleFault := TRUE; END_CASE;",
        " ELSE CycleFault := TRUE; END_IF;",
        "END_IF;",
        "IF CycleFault THEN CycleActive := FALSE; RobotCmd := 0; END_IF;",
        "IF CycleActive THEN",
        " CASE CycleStep OF",
    ]
    for t in flow:
        lines.append(
            f" {t['step']}: StationId := {t['station']}; RobotCmd := {t['command']}; TargetDeg := {(t['station'] - 1) * 90};"
        )
    lines += [
        " 17: CycleActive := FALSE; CycleDone := TRUE; RobotCmd := 0;",
        " ELSE CycleFault := TRUE; CycleActive := FALSE; RobotCmd := 0; END_CASE;",
        "END_IF;",
    ]
    return "\r\n".join(lines) + "\r\n"


def inputs(folder):
    c.need(re.fullmatch("builds/[a-f0-9]{32}", folder), "BUILD_REQUIRED")
    manifest = json.loads(c.read(folder + "/manifest.json", [".json"]))

    def get(name):
        data = c.read(folder + "/" + name, [".json", ".csv", ".txt"])
        c.need(c.digest(data) == manifest["outputs"][name], "ARTIFACT_CHANGED")
        return data.decode("utf-8-sig")

    return get


def generate(folder):
    get = inputs(folder)
    flow = json.loads(get("fixture-flow.json"))
    programs = {"HumidityCycle": cycle(flow)}
    for i, key in enumerate(NAMES, 1):
        raw = get(f"LiteST-{i:02}.txt")
        body = "\r\n".join(
            line for line in raw.splitlines() if not line.strip().startswith("//")
        )
        c.need(
            all(
                re.fullmatch(r"[A-Za-z0-9_ :;=+*/<>()\-.]*", line)
                for line in body.splitlines()
            ),
            "UNEXPECTED_ST",
        )
        if body.strip():
            programs[key] = body + "\r\n"
    variables = {k: "BOOL" for k in FLAGS} | {k: "INT" for k in WORDS}
    rows = list(csv.DictReader(get("symbols.csv").splitlines()))
    for t in rows:
        key = t["name"]
        typ = t["type"]
        if typ == "UNKNOWN":
            typ = "REAL" if t["source"].endswith("ActualPosition") else "BOOL"
        if typ in (
            "BOOL",
            "INT",
            "UINT",
            "DINT",
            "WORD",
            "REAL",
            "BYTE",
            "USINT",
            "DWORD",
            "UDINT",
        ):
            c.need(re.fullmatch("V[0-9]{4}", key), "BAD_SYMBOL")
            variables[key] = {"WORD": "UINT", "BYTE": "USINT", "DWORD": "UDINT"}.get(
                typ, typ
            )
    c.need(
        not set(re.findall(r"\bV\d+\b", " ".join(programs.values()))).difference(
            variables
        ),
        "MISSING_SYMBOL",
    )
    return programs, {
        k: ("INT" if t in ("UINT", "USINT") else t) for k, t in variables.items()
    }


def run_h5u(folder, extra=()):
    exe = Path(os.getenv("AUTOSHOP_FILE_CLI", ""))
    c.need(
        exe.is_absolute() and exe.is_file() and c.digest(exe.read_bytes()) == CLI_SHA,
        "CLI_PIN_REQUIRED",
    )
    programs, variables = generate(folder)
    seed = c.safe("H5U_Base")
    c.need(
        c.digest(c.read("H5U_Base/临时工程.hcp", [".hcp"])) == BASE_SHA,
        "BASELINE_MISMATCH",
    )
    token, root = directory()
    project = root / "H5U"
    project.mkdir()
    for f in seed.iterdir():
        if f.is_file() and f.suffix.lower() not in (
            ".hcpp",
            ".log",
            ".prg",
            ".csv",
            ".exe",
            ".dll",
            ".bat",
            ".cmd",
            ".ps1",
            ".st",
        ):
            c.safe("H5U_Base/" + f.name)
            c.need(f.stat().st_nlink == 1 and f.stat().st_size < 4000000, "SEED_DENIED")
            shutil.copyfile(f, project / f.name)
    before = {p.name: c.digest(p.read_bytes()) for p in project.iterdir()}

    def run(*args):
        try:
            a = subprocess.run(
                [str(exe), *args, "--project", str(project), "--format", "json"],
                env=dict(os.environ, AUTOSHOP_AGENT_CONFIG=str(root / "config.json")),
                cwd=root,
                timeout=45,
                capture_output=True,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
        except subprocess.TimeoutExpired:
            raise c.Problem("CLI_TIMEOUT") from None
        if a.returncode:
            write(root / "failure.txt", a.stderr + a.stdout)
            raise c.Problem("CLI_FAILED " + args[0] + " " + args[1] + " " + token)
        return json.loads(a.stdout)

    def export(name):
        d = root / name
        run("workspace", "export", "--out", str(d), "--project-text-encoding", "utf8")
        return d

    for k, body in programs.items():
        r = run(
            "pou",
            "add",
            "--type",
            "subprogram",
            "--name",
            k,
            "--text",
            body,
            "--project-text-encoding",
            "utf8",
            "--no-backup",
        )
        c.need(r["hcpUpdated"] and r["folderUpdated"], "POU_NOT_REGISTERED")
    # CLI 0.8.154 may append ST entries to VAR in mixed LD projects.
    index = project / "folder.txt"
    lines = index.read_bytes().decode("utf8").splitlines(keepends=True)
    entries = [line for line in lines if line.strip().endswith(".ST")]
    c.need(
        {line.strip() for line in entries} == {"FILE\t" + k + ".ST" for k in programs}
        and len(entries) == len(programs),
        "INDEX_INVALID",
    )
    rest = [line for line in lines if line not in entries]
    c.need(
        "".join(rest).encode("utf8") == (seed / "folder.txt").read_bytes(),
        "INDEX_DRIFT",
    )
    pos = next(i for i, line in enumerate(rest) if line.strip() == "VAR")
    index.write_bytes("".join(rest[:pos] + entries + rest[pos:]).encode("utf8"))
    after = export("after")
    for k, body in programs.items():
        t = after / "编程/程序块" / (k + ".st.txt")
        c.need(
            t.is_file()
            and t.read_text(encoding="utf-8-sig").strip()
            == body.replace("\r\n", "\n").strip(),
            "POU_MISMATCH " + k,
        )
    # The legacy CLI writer emits v5.03 rows. Preserve the observed 6.0 layout.
    from .ladder import install

    ld = install(project, variables, programs, extra)
    write(root / "ladder.json", dump(ld))
    seed_table = (seed / "变量表.gvt").read_bytes()
    table = project / "变量表.gvt"
    table.write_bytes(encode_table(seed_table, variables))
    c.need(
        decode_table(table.read_bytes()) == list(variables.items()), "TABLE_READBACK"
    )
    write(root / "variables.json", dump(variables))
    write(root / "sources.json", dump(programs))
    (project / "临时工程.hcp").rename(project / "Humidity4.hcp")
    hashes = {
        p.name: c.digest(p.read_bytes()) for p in project.iterdir() if p.is_file()
    }
    changed = {
        k for k in hashes.keys() | before.keys() if before.get(k) != hashes.get(k)
    }
    c.need(
        changed
        == {"MAIN.LD", "Humidity4.hcp", "临时工程.hcp", "folder.txt", "变量表.gvt"}
        | {k + ".ST" for k in programs},
        "EXTRA_CHANGE " + token,
    )
    check = run("build", "check")
    write(root / "static.json", dump(check))
    result = dict(
        directory=token,
        project="H5U/Humidity4.hcp",
        status="LD_AND_CYCLE_VM_VERIFIED",
        native_compile=False,
        main_linked=True,
        ld_networks=len(ld["networks"]),
        offline_cycle=ld["tests"]["status"],
        variables=len(variables),
        subprograms=list(programs),
        cli_static=check.get("ok"),
        changed=sorted(changed),
    )
    write(root / "result.json", dump(dict(result, sha256=hashes)))
    return result


CODES = {"BOOL": 1, "INT": 4, "DINT": 16, "REAL": 32}


def encode_table(seed, variables):
    c.need(
        c.digest(seed)
        == "a3bbd62648fba60e610e1788943c5958b73770e36a67abd095868157985b380f",
        "GVT_BASELINE",
    )
    body = bytearray(seed[:217] + len(variables).to_bytes(4, "little"))
    for key, typ in variables.items():
        c.need(
            typ in CODES and re.fullmatch("[A-Za-z][A-Za-z0-9_]{0,30}", key), "GVT_TYPE"
        )
        body.extend(CODES[typ].to_bytes(4, "little") * 2)
        for value in [key, "OFF" if typ == "BOOL" else "0"]:
            body.extend(bytes([len(value)]) + value.encode("ascii"))
        body.extend(seed[-21:].replace(bytes.fromhex("00002002"), b"\xff" * 4))
    return bytes(body)


def decode_table(b):
    n = int.from_bytes(b[217:221], "little")
    c.need(0 < n <= 5000, "GVT_COUNT")
    rows = []
    pos = 221
    for _ in range(n):
        code = int.from_bytes(b[pos : pos + 4], "little")
        c.need(
            b[pos : pos + 4] == b[pos + 4 : pos + 8] and code in CODES.values(),
            "BAD_RECORD",
        )
        pos += 8
        length = b[pos]
        name = b[pos + 1 : pos + 1 + length].decode("ascii")
        pos += 1 + length
        pos += 1 + b[pos] + 21
        rows.append((name, next(k for k, v in CODES.items() if v == code)))
    c.need(pos == len(b), "TABLE_LENGTH")
    return rows
