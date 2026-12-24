"""Materialize a staged, immutable offline build, with a reproducible manifest."""

import csv
import io
import json
import re
from pathlib import Path

from . import core as c
from .assembly import assemble, instructions
from .migration import STAGES, directory, dump, load, summary, write
from .translate import compile_graph


def sequence():
    boxes = [0, 0]
    steps = []
    for station in range(1, 5):
        for cmd, box, loading in [
            (1, 1, True),
            (3, 1, False),
            (2, 2, True),
            (4, 2, False),
        ]:
            c.need(
                boxes[box - 1] == (0 if loading else station), "INVALID_FIXTURE_STATE"
            )
            boxes[box - 1] = station if loading else 0
            steps.append(
                dict(
                    step=len(steps) + 1,
                    station=station,
                    command=cmd,
                    box=box,
                    action="上料" if loading else "下料",
                    after=boxes.copy(),
                )
            )
    return steps


def display(g, flow):
    networks = []
    for b in g["blocks"]:
        for i, n in enumerate(b["networks"], 1):

            def pin(t):
                a, uid, port = t
                if a == "Powerrail":
                    return "L"
                if a == "OpenCon":
                    return "○"
                v = n["nodes"][uid]
                return (
                    uid
                    + " "
                    + ("NOT " if v.get("negated") else "")
                    + (v["value"] or v["op"])
                    + ("." + port if port else "")
                )

            networks.append(
                dict(
                    title=b["name"] + " / " + str(i),
                    text="\n".join(
                        w["id"] + "   " + " → ".join(map(pin, w["ends"]))
                        for w in n["wires"]
                    ),
                )
            )
    data = dict(screens=g["screens"], flow=flow, networks=networks)
    return (
        Path(__file__)
        .with_name("panel.html")
        .read_text(encoding="utf8")
        .replace(
            "__DATA__",
            json.dumps(data, ensure_ascii=False, sort_keys=True).replace(
                "<", r"\u003c"
            ),
        )
    )


def table(rows, columns, delimiter=","):
    buf = io.StringIO(newline="")
    writer = csv.writer(buf, delimiter=delimiter)
    writer.writerow(columns)
    for row in rows:
        fields = [str(row.get(k) or "") for k in columns]
        c.need(
            not any(
                t.strip().startswith(("=", "+", "-", "@"))
                and not re.fullmatch(r"-?\d+(\.\d+)?", t)
                for t in fields
            ),
            "UNSAFE_TABLE",
        )
        writer.writerow(fields)
    return buf.getvalue().encode("utf-8-sig")


def build(folder, stage="code", prior="", humidity=False, direct=False):
    if folder.endswith(".json"):
        raw = c.read(folder, [".json"])
        g = assemble(json.loads(raw), {folder: c.digest(raw)})
    else:
        g = load(folder)
    level = STAGES.index(stage)
    if level and not direct:
        c.need(re.fullmatch(r"builds/[0-9a-f]{32}", prior), "PREVIOUS_STAGE_REQUIRED")
        prev = json.loads(c.read(prior + "/manifest.json", [".json"]))
        c.need(
            prev["stage"] == STAGES[level - 1]
            and prev["files"] == g["files"]
            and prev["humidity"] == humidity,
            "STALE_STAGE",
        )
        for file, sha in prev["outputs"].items():
            c.need(
                re.fullmatch(r"[\w.-]+", file)
                and c.digest(
                    c.read(prior + "/" + file, [".json", ".csv", ".html", ".txt"])
                )
                == sha,
                "ARTIFACT_CHANGED",
            )
    name, p = directory()

    def save(f, v):
        write(p / f, dump(v) if isinstance(v, (dict, list)) else v)

    original = g
    ops = list(instructions(g))
    phases = [
        ["tag", "block", "member", "network", "insert"],
        ["connect"],
        ["panel", "screen", "widget", "event", "screen_action"],
        ["source"],
    ]
    if not direct:
        applied = (
            json.loads(c.read(prior + "/assembly.json", [".json"])) if level else []
        )
        applied.extend(t for t in ops if t[0] in phases[level])
        g = assemble(applied, g["files"])
        if level == 3:
            c.need(g == original, "REBUILD_MISMATCH")
        save("assembly.json", applied)
    stats = summary(g)
    save(
        "01-components.json",
        [t for t in ops if t[0] in ("tag", "member", "block", "network", "insert")],
    )
    save("PLC-source.csv", table(g["tags"], ["table", "name", "type", "address"]))
    if level >= 1:
        save("02-connections.json", [t for t in ops if t[0] == "connect"])
        save("networks.json", g["blocks"])
    if level >= 2:
        for s in g["screens"]:
            s["group"] = s["source"].split("__")[0] if "__" in s["source"] else "HMI"
            if humidity:
                s["group"] = "KTP1200" if s.get("width") == "1280" else "WinCC"
        flow = sequence() if humidity else []
        save("03-screens.json", g["screens"])
        save(
            "HMI-source.csv",
            table(g["panels"], ["source", "table", "name", "type", "connection"]),
        )
        save("preview.html", display(g, flow))
        if flow:
            save("fixture-flow.json", flow)
    if level >= 3:
        outputs, symbols, gaps, count = compile_graph(g)
        save("04-code.json", outputs)
        for i, (block, body) in enumerate(outputs.items(), 1):
            save(
                "LiteST-%02d.txt" % i,
                "// " + block.replace("\n", " ").replace("\r", " ") + "\n" + body,
            )
        save("symbols.csv", table(symbols, ["name", "type", "source"]))
        mapped = mappings(g, symbols)
        save(
            "HMI-candidates.csv",
            table(
                mapped,
                ["table", "hmi", "type", "variable", "plc", "plc_type", "status"],
            ),
        )
        stats["candidate_bindings"] = sum(t["status"] == "candidate" for t in mapped)
        save("review-required.json", gaps)
        save("operations.json", ops)
        stats.update(
            translated_parts=count, review_items=len(gaps), variables=len(symbols)
        )
    manifest = dict(
        stage=stage,
        source=folder,
        files=g["files"],
        humidity=humidity,
        prior=prior,
        statistics=stats,
        outputs={f.name: c.digest(f.read_bytes()) for f in sorted(p.iterdir())},
    )
    save("manifest.json", manifest)
    return dict(
        status="OFFLINE_REVIEW",
        native_verified=False,
        stage=stage,
        directory=name,
        statistics=stats,
    )


def filter_export(source, symbols, encoding="gb2312"):
    """Use a vendor export as the only authority for addresses and preamble."""
    data = c.parse(source, encoding)
    c.need(
        data["kind"] == "H5uTcpMonitor" and data["delimiter"] == ",",
        "CLASSIC_EXPORT_REQUIRED",
    )
    rows = data["variables"]
    names = [r["values"]["symbol"] for r in rows]
    c.need(
        len(set(names)) == len(names) and set(symbols) <= set(names),
        "UNKNOWN_OR_DUPLICATE_SYMBOL",
    )
    raw = c.read(source, [".csv"])
    c.need(c.digest(raw) == data["sha256"], "STALE_EXPORT")
    text = c.decode(raw, encoding)[0]
    lines = text.splitlines(keepends=True)
    c.need(
        rows[0]["source_row"] == 19 and len(lines) == 18 + len(rows),
        "UNSUPPORTED_LAYOUT",
    )
    body = "".join(
        lines[:18]
        + [lines[r["source_row"] - 1] for r in rows if r["values"]["symbol"] in symbols]
    )
    name, p = directory()
    write(p / "HMI.csv", body.encode(data["encoding"]))
    result = c.parse(name + "/HMI.csv", encoding)
    c.need(len(result["variables"]) == len(set(symbols)), "ROUNDTRIP_ERROR")
    return dict(
        status="CSV_ROUNDTRIP_ONLY",
        file=name + "/HMI.csv",
        sha256=result["sha256"],
        count=len(result["variables"]),
    )


def mappings(g, symbols):
    """Name-based candidates only. Require fresh H5U export for real addresses."""
    byname = {t["source"]: t for t in symbols}
    candidates = {}
    for key, t in byname.items():
        alias = key.replace(".", "_").replace("[", "{").replace("]", "}")
        candidates.setdefault(alias, []).append(t)
    mapped = []
    for tag in g["panels"]:
        found = candidates.get(tag["name"], [])
        x = found[0] if len(found) == 1 else {}
        want = {"UInt": "WORD", "USInt": "BYTE"}.get(
            tag["type"], str(tag["type"]).upper()
        )
        state = "unresolved"
        if x:
            state = (
                "candidate"
                if x["type"] in (want, str(tag["type"]).upper())
                else "check_type"
            )
        mapped.append(
            dict(
                table=tag["source"],
                hmi=tag["name"],
                type=tag["type"],
                variable=x.get("name"),
                plc=x.get("source"),
                plc_type=x.get("type"),
                status=state,
            )
        )
    return mapped


def append_steps(steps, prior):
    from .assembly import assemble

    if prior:
        c.need(re.fullmatch(r"builds/[0-9a-f]{32}", prior), "INVALID_ASSEMBLY")
        old = json.loads(c.read(prior + "/assembly.json", [".json"]))
    else:
        old = []
    all_steps = old + steps
    graph = assemble(all_steps, {})
    data = dump(all_steps).encode()
    c.need(len(data) <= c.LIMIT, "ASSEMBLY_LIMIT")
    name, p = directory()
    write(p / "assembly.json", data)
    return dict(
        status="OFFLINE_ASSEMBLY",
        directory=name,
        operation_count=len(all_steps),
        statistics=summary(graph),
        sha256=c.digest(data),
    )
