"""Read public Openness XML exports, rebuild their object graph and emit offline assets."""

import json
import os
import shutil
import subprocess
import uuid
from pathlib import Path
from xml.etree import ElementTree as ET

from . import core as c

STAGES = ["components", "connections", "screens", "code"]


def dump(v):
    return json.dumps(v, ensure_ascii=False, indent=2)


def write(path, data):
    with path.open("xb") as f:
        f.write(data if isinstance(data, bytes) else data.encode("utf-8"))


def directory():
    name = "builds/" + uuid.uuid4().hex
    c.safe("builds").mkdir(exist_ok=True)
    p = c.safe(name)
    p.mkdir()
    return name, p


def capture(project):
    """Only a locally selected, exact project can be opened. Always open a fresh copy."""
    src = c.safe(project)
    c.need(
        src.is_file()
        and src.suffix.lower() == ".ap21"
        and str(src) == os.getenv("AUTOSHOP_TIA_SOURCE"),
        "SOURCE_NOT_CONFIGURED",
    )
    api = Path(os.environ.get("SIEMENS_TIA_V21_ROOT", "")) / "PublicAPI/V21/net48"
    c.need(
        api.is_absolute() and (api / "Siemens.Engineering.Base.dll").is_file(),
        "NO_V21_API",
    )
    c.need(
        src.parent != c.ROOT and not (c.ROOT / "builds").is_relative_to(src.parent),
        "DEDICATED_SOURCE_REQUIRED",
    )
    name, p = directory()
    compiler = (
        Path(os.environ["SystemRoot"]) / "Microsoft.NET/Framework64/v4.0.30319/csc.exe"
    )
    exe = p / "Capture.exe"
    args = (
        [str(compiler), "/nologo", "/platform:x64", "/out:" + str(exe)]
        + [
            "/r:" + str(api / ("Siemens.Engineering." + k + ".dll"))
            for k in ("Base", "Step7", "WinCC")
        ]
        + [str(Path(__file__).resolve().parents[1] / "bridge/Capture.cs")]
    )
    try:
        r = subprocess.run(args, cwd=p, capture_output=True, timeout=60)
        c.need(r.returncode == 0, "CAPTURE_BUILD_FAILED")
        total = 0
        for path in src.parent.rglob("*"):
            c.need(
                not path.is_symlink()
                and not path.is_junction()
                and not getattr(path.lstat(), "st_file_attributes", 0) & 1024
                and path.resolve().is_relative_to(src.parent),
                "LINK_DENIED",
            )
            if path.is_file():
                total += path.stat().st_size
                c.need(total < 1024**3 and path.stat().st_nlink == 1, "SOURCE_LIMIT")
        shutil.copytree(
            src.parent, p / "copy", ignore=shutil.ignore_patterns("~$*.xlsx", "*.lock")
        )
        r = subprocess.run(
            [str(exe), str(p / "copy" / src.name), str(p / "assets")],
            env=dict(os.environ, TIA_API=str(api)),
            cwd=p,
            capture_output=True,
            timeout=300,
        )
        write(p / "capture.log", r.stdout + r.stderr)
        c.need(r.returncode == 0 and b"SKIP " not in r.stdout, "PARTIAL_CAPTURE")
    except subprocess.TimeoutExpired:
        raise c.Problem("CAPTURE_TIMEOUT") from None
    return name + "/assets"


def xml(raw):
    c.need(b"<!DOCTYPE" not in raw.upper() and b"\0" not in raw, "UNSAFE_XML")
    try:
        a = ET.fromstring(raw)
    except ET.ParseError:
        raise c.Problem("INVALID_XML") from None
    for node in a.iter():
        node.tag = node.tag.split("}")[-1]
    c.need(
        a.tag == "Document"
        and a.find("Engineering") is not None
        and a.find("Engineering").get("version") == "V21",
        "EXPECTED_V21_EXPORT",
    )
    return a[-1]


def attr(x, key):
    return x.findtext("AttributeList/" + key, "")


def access(x):
    if x.find("Constant") is not None:
        return x.findtext("Constant/ConstantValue", "?")
    parts = []
    for comp in x.findall("Symbol/Component"):
        idx = comp.findall("Access")
        parts.append(
            comp.get("Name")
            + ("[" + ",".join(access(t) for t in idx) + "]" if idx else "")
        )
    parts.extend(
        t.get("Text")
        for t in x.findall("Symbol/Token")
        if t.get("Text", "").startswith("%")
    )
    return ("#" if x.get("Scope") == "LocalVariable" else "") + ".".join(parts)


def st(x):
    out = []
    for t in x:
        if t.tag == "Access":
            out.append(access(t))
        elif t.tag == "Token":
            out.append(t.get("Text"))
        elif t.tag in ("NewLine", "Blank"):
            out.append(
                ("\n" if t.tag == "NewLine" else " ") * min(100, int(t.get("Num", "1")))
            )
        elif t.tag == "LineComment":
            out.append("//" + "".join(t.itertext()).strip().replace("\n", " "))
        else:
            raise c.Problem("UNSUPPORTED_ST_TOKEN")
    return "".join(out)


def network(n):
    nodes = {}
    for t in n.find("Parts"):
        uid = t.get("UId")
        c.need(
            uid and uid not in nodes and t.tag in ("Part", "Call", "Access"),
            "INVALID_COMPONENT",
        )
        op = t.get("Name") if t.tag == "Part" else t.tag
        nodes[uid] = dict(
            op=op,
            value=access(t)
            if op == "Access"
            else t.find("CallInfo").get("Name")
            if op == "Call"
            else "",
            negated=[z.get("Name") for z in t.findall("Negated")],
            scope=t.get("Scope"),
            detail=ET.tostring(t, encoding="unicode").strip(),
        )
    wires = []
    for w in n.find("Wires"):
        ends = []
        for t in w:
            uid = t.get("UId")
            c.need(
                t.tag in ("Powerrail", "OpenCon")
                or (uid in nodes and t.tag in ("NameCon", "IdentCon")),
                "DANGLING_WIRE",
            )
            ends.append([t.tag, uid, t.get("Name", "")])
        c.need(len(ends) >= 2, "EMPTY_WIRE")
        wires.append(dict(id=w.get("UId"), ends=ends))
    return dict(nodes=nodes, wires=wires)


def events(x):
    result = []
    for e in x.iter("Hmi.Event.Event"):
        for action in e.iter("Hmi.Event.FunctionListEntry"):
            params = {}
            for t in action.iter("Hmi.Event.FunctionListEntryParameter"):
                params[attr(t, "Name")] = t.findtext("LinkList/Value/Name") or attr(
                    t, "Value"
                )
            result.append(
                dict(
                    event=attr(e, "Name"),
                    action=attr(action, "Name"),
                    parameters=params,
                )
            )
    return result


def screen(x, source):
    items = []
    for t in x.iter():
        if t.get("CompositionName") != "ScreenItems":
            continue
        fields = {e.tag: e.text for e in t.find("AttributeList") if e.text}
        texts = list(
            dict.fromkeys(
                "".join(e.itertext()).strip()
                for e in t.iter("p")
                if "".join(e.itertext()).strip()
            )
        )
        items.append(
            dict(
                id=t.get("ID"),
                kind=t.tag.split(".")[-1],
                name=attr(t, "ObjectName"),
                properties=fields,
                texts=texts,
                actions=events(t),
                links=[z.text for z in t.findall(".//LinkList/*/Name") if z.text],
                animations=[
                    ET.tostring(z, encoding="unicode")
                    for z in t.iter()
                    if "Animation" in z.tag and z.get("ID")
                ],
            )
        )
    return dict(
        source=source,
        name=attr(x, "Name"),
        width=attr(x, "Width"),
        height=attr(x, "Height"),
        items=items,
        events=events(x),
    )


def load(folder):
    files = sorted(c.safe(folder).glob("*.xml"), key=lambda x: x.name)
    c.need(0 < len(files) <= 200, "EXPORT_COUNT")
    g = dict(files={}, tags=[], panels=[], blocks=[], screens=[])
    total = 0
    for f in files:
        raw = c.read(folder + "/" + f.name, [".xml"])
        total += len(raw)
        c.need(total < 32 * 1024**2, "EXPORT_SIZE")
        g["files"][f.name] = c.digest(raw)
        a = xml(raw)
        name = attr(a, "Name")
        if a.tag.startswith("SW.Blocks."):
            b = dict(
                name=name,
                kind=a.tag,
                source=f.name,
                language=attr(a, "ProgrammingLanguage"),
                members=[],
                networks=[network(t) for t in a.iter("FlgNet")],
                scl=[st(t) for t in a.iter("StructuredText")],
            )
            for t in a.findall("AttributeList/Interface/Sections/Section"):
                for v in t.findall("Member"):
                    b["members"].append(
                        dict(
                            scope=t.get("Name"),
                            name=v.get("Name"),
                            type=v.get("Datatype"),
                            initial=v.findtext("StartValue"),
                        )
                    )
            g["blocks"].append(b)
        elif a.tag == "Hmi.Screen.Screen":
            g["screens"].append(screen(a, f.name))
        elif a.tag in ("SW.Tags.PlcTagTable", "Hmi.Tag.TagTable"):
            for t in a.iter():
                if t.tag == "SW.Tags.PlcTag":
                    g["tags"].append(
                        dict(
                            table=name,
                            name=attr(t, "Name"),
                            type=attr(t, "DataTypeName"),
                            address=attr(t, "LogicalAddress"),
                        )
                    )
                if t.tag == "Hmi.Tag.Tag":
                    g["panels"].append(
                        dict(
                            source=f.name,
                            table=name,
                            name=attr(t, "Name"),
                            type=t.findtext("LinkList/HmiDataType/Name"),
                            connection=t.findtext("LinkList/Connection/Name"),
                        )
                    )
        else:
            raise c.Problem("UNSUPPORTED_EXPORT")
    c.need(
        g["blocks"] and len({b["name"] for b in g["blocks"]}) == len(g["blocks"]),
        "BLOCK_SET",
    )
    return g


def summary(g):
    ns = [n for b in g["blocks"] for n in b["networks"]]
    return dict(
        files=len(g["files"]),
        blocks=len(g["blocks"]),
        networks=len(ns),
        nodes=sum(len(n["nodes"]) for n in ns),
        wires=sum(len(n["wires"]) for n in ns),
        plc_tags=len(g["tags"]),
        panel_tags=len(g["panels"]),
        screens=len(g["screens"]),
        widgets=sum(len(s["items"]) for s in g["screens"]),
        actions=sum(len(s["events"]) for s in g["screens"]),
        scl=sum(len(b["scl"]) for b in g["blocks"]),
    )


def project_digest(project):
    """Fingerprint all files in a dedicated project directory, including nested databases."""
    src = c.safe(project)
    c.need(
        src.is_file()
        and src.suffix.lower() == ".ap21"
        and str(src) == os.getenv("AUTOSHOP_TIA_SOURCE"),
        "SOURCE_NOT_CONFIGURED",
    )
    c.need(
        src.parent != c.ROOT and not (c.ROOT / "builds").is_relative_to(src.parent),
        "DEDICATED_SOURCE_REQUIRED",
    )
    import hashlib

    result = {}
    total = 0
    for path in src.parent.rglob("*"):
        c.need(
            not path.is_symlink()
            and not path.is_junction()
            and not getattr(path.lstat(), "st_file_attributes", 0) & 1024
            and path.resolve().is_relative_to(src.parent),
            "LINK_DENIED",
        )
        if path.is_file():
            total += path.stat().st_size
            c.need(total < 1024**3 and path.stat().st_nlink == 1, "SOURCE_LIMIT")
            with path.open("rb") as f:
                result[path.relative_to(src.parent).as_posix()] = hashlib.file_digest(
                    f, "sha256"
                ).hexdigest()
    return c.digest(json.dumps(result, sort_keys=True).encode())


def verified_export(project, receipt):
    evidence = json.loads(c.read(receipt, [".json"]))
    c.need(
        evidence["project"] == project
        and evidence["project_sha256"] == project_digest(project),
        "PROJECT_CHANGED",
    )
    folder = evidence["folder"]
    c.need(load(folder)["files"] == evidence["files"], "EXPORT_CHANGED")
    return folder
