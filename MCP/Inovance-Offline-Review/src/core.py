"""Offline export adapters. No vendor runtime or UI dependencies."""

import codecs
import csv
import hashlib
import io
import os
import re
import stat
from decimal import Decimal, InvalidOperation
from pathlib import Path, PureWindowsPath

ROOT = Path(
    os.environ.get("INOVANCE_OFFLINE_WORKSPACE")
    or os.environ.get("AUTOSHOP_MCP_WORKSPACE")
    or Path(__file__).resolve().parents[1] / "examples"
)
LIMIT = 4 * 1024 * 1024
HEADER = "名称 连接 数据类型 长度 数组计数 地址 采集周期 采集模式 上限 下限 初始值 注释 变量组Id".split()
FIELDS = "symbol connection type length count address period mode max min initial comment group".split()
TYPES = dict(
    zip(
        "Bool Int16 UInt16 Int32 UInt32 Float Double String WString DateTime".split(),
        "BOOL INT UINT DINT UDINT REAL LREAL STRING WSTRING DATETIME".split(),
    )
)
EXTRA = "scope access namespace unit scale device".split()


class Problem(ValueError):
    pass


def need(ok, code, row=0):
    if not ok:
        raise Problem(f"{code} row={row}" if row else code)


def safe(name):
    need(ROOT.is_absolute() and not str(ROOT).startswith("\\\\"), "INVALID_ROOT")
    parts = name.replace("\\", "/").split("/")
    need(
        len(parts) <= 20
        and all(
            p
            and p not in (".", "..")
            and p == p.rstrip(" .")
            and not re.search(r'[:*?"<>|\x00-\x1f~]', p)
            and not PureWindowsPath(p).is_reserved()
            for p in parts
        ),
        "PATH_DENIED",
    )
    path = ROOT.joinpath(*parts)
    for p in [path, *path.parents]:
        if p.exists() or p.is_symlink() or p.is_junction():
            s = p.lstat()
            need(
                not (
                    stat.S_ISLNK(s.st_mode)
                    or getattr(s, "st_file_attributes", 0) & 1024
                ),
                "LINK_DENIED",
            )
    need(path.resolve().is_relative_to(ROOT.resolve()), "PATH_DENIED")
    return path


def digest(b):
    return hashlib.sha256(b).hexdigest()


def read(name, ext):
    p = safe(name)
    need(
        p.suffix.lower() in ext and p.is_file() and p.stat().st_nlink == 1,
        "INPUT_DENIED",
    )
    with p.open("rb") as f:
        b = f.read(LIMIT + 1)
    need(0 < len(b) <= LIMIT, "SIZE_INVALID")
    return b


def decode(b, encoding):
    for bom, enc, label in [
        (codecs.BOM_UTF8, "utf-8-sig", "utf-8-sig"),
        (codecs.BOM_UTF16_LE, "utf-16", "utf-16le"),
        (codecs.BOM_UTF16_BE, "utf-16", "utf-16be"),
    ]:
        if b.startswith(bom):
            return b.decode(enc), label
    need(encoding in ("gb2312", "gbk", "utf-8"), "ENCODING_REQUIRED")
    return b.decode(encoding), encoding


def parse(name, encoding="gb2312", mapping=None):
    b = read(name, [".csv", ".tsv"])
    text, enc = decode(b, encoding)
    need(not re.search("[\x00\ufffd\ufeff]", text), "INVALID_TEXT")
    lines = text.splitlines(keepends=True)
    need(len(lines) <= 20050 and max(map(len, lines)) <= 16384, "LIMIT")
    native = any(line.startswith("#AutoShop:H5uTcpMonitor") for line in lines[:4])
    skip = 0
    if native:
        while skip < len(lines) and (
            lines[skip].startswith("#")
            or not lines[skip].strip()
            or re.match(r"^\{[a-fA-F0-9-]{36}\}#列A:", lines[skip])
        ):
            skip += 1
    need(skip < len(lines), "NO_HEADER")
    sep = "\t" if "\t" in lines[skip] else ","
    reader = csv.reader(
        io.StringIO("".join(lines[skip:]), newline=""), delimiter=sep, strict=True
    )
    header = next(reader)
    need(
        all(header) and len(header) == len(set(header)) and len(header) <= 32,
        "BAD_HEADER",
    )
    if native:
        need(set(header) == set(HEADER), "UNSUPPORTED_NATIVE_HEADER")
        keys = [FIELDS[HEADER.index(k)] for k in header]
    else:
        keys = [(mapping or {}).get(h, h) for h in header]
        need(
            len(set(keys)) == len(keys)
            and {"scope", "symbol", "type"} <= set(keys) <= set(FIELDS + EXTRA),
            "MAPPING_REQUIRED",
        )
    rows = []
    while True:
        n = skip + reader.line_num + 1
        raw = next(reader, None)
        if raw is None:
            break
        need(len(raw) == len(keys) and all(len(x) <= 2048 for x in raw), "BAD_ROW", n)
        need(
            not any(
                x.lstrip().startswith(("=", "+", "-", "@"))
                and not re.fullmatch(r"[+-]\d+(\.\d+)?", x.strip())
                for x in raw
            ),
            "FORMULA",
            n,
        )
        v = dict(zip(keys, [x.strip() for x in raw]))
        if native:
            need(
                v["type"] in TYPES
                and all(
                    re.fullmatch("[1-9][0-9]{0,7}", v[k]) for k in ("count", "length")
                ),
                "UNSUPPORTED_TYPE_OR_SIZE",
                n,
            )
            v.update(
                type=TYPES[v["type"]],
                scope="global",
                namespace="H5uTcpMonitor",
                device=v["connection"] or "internal",
            )
        need(v["scope"] and v["symbol"] and v["type"], "EMPTY_KEY", n)
        v.setdefault("access", "unknown")
        v.setdefault("namespace", "unknown")
        rows.append(dict(values=v, source_row=n, raw=dict(zip(header, raw))))
    need(rows, "EMPTY_TABLE")
    return dict(
        source=name,
        sha256=digest(b),
        encoding=enc,
        delimiter=sep,
        kind="H5uTcpMonitor" if native else "mapped",
        variables=rows,
    )


def snapshot(
    file,
    peer="",
    encoding="gb2312",
    cpu_model="unknown",
    project_id="unknown",
    tool_build="unknown",
    firmware_target="unknown",
    mapping=None,
    peer_encoding="",
):
    a = parse(file, encoding, mapping)
    rows = a.pop("variables")
    sources = [a]
    if peer:
        b = parse(peer, peer_encoding, mapping)
        other = b.pop("variables")
        need(
            safe(file) != safe(peer)
            and a["kind"] == b["kind"]
            and [r["values"] for r in rows] == [r["values"] for r in other],
            "DUPLICATE_EXPORT_CONFLICT",
        )
        for r, s in zip(rows, other):
            r.update(peer_row=s["source_row"], peer_raw=s["raw"])
        sources.append(b)
    return dict(
        schema_version=1,
        adapter="inovance-offline-review/0.1.0",
        backend="offline_export",
        sources=sources,
        variables=rows,
        cpu_model=cpu_model,
        project_id=project_id,
        tool_build=tool_build,
        firmware_target=firmware_target,
    )


def index(s):
    result = {}
    issues = []
    addresses = {}
    for r in s["variables"]:
        v = r["values"]
        key = (v["scope"], v["symbol"])
        n = r["source_row"]
        if key in result:
            issues.append(
                dict(code="DUPLICATE_SYMBOL", rows=[result[key]["source_row"], n])
            )
        result[key] = r
        if v.get("address"):
            a = tuple(v.get(k) for k in ("device", "namespace", "address"))
            if not a[0] or a[1] in ("", "unknown", "symbolic"):
                issues.append(dict(code="UNKNOWN_MAPPING", row=n))
            elif a in addresses:
                issues.append(dict(code="DUPLICATE_ADDRESS", rows=[addresses[a], n]))
            addresses[a] = n
    return result, issues


def diff(a, b, migration=False):
    need(migration or a["cpu_model"] == b["cpu_model"], "CPU_MISMATCH")
    x, i = index(a)
    y, j = index(b)
    changes = []
    for k in sorted(x.keys() | y.keys()):
        left = x.get(k, {})
        r = y.get(k, {})
        old = left.get("values", {})
        new = r.get("values", {})
        delta = {
            f: [old.get(f), new.get(f)]
            for f in sorted(old.keys() | new.keys())
            if old.get(f) != new.get(f)
        }
        if delta:
            changes.append(
                dict(
                    scope=k[0],
                    symbol=k[1],
                    action="added" if not left else "removed" if not r else "changed",
                    rows=[left.get("source_row"), r.get("source_row")],
                    fields=delta,
                )
            )
    candidates = []
    by_address = {}
    for k in y.keys() - x.keys():
        v = y[k]["values"]
        addr = tuple(
            v.get(f) for f in ("scope", "device", "namespace", "address", "type")
        )
        if all(addr) and addr[2] not in ("unknown", "symbolic"):
            by_address.setdefault(addr, []).append(k)
    for k in sorted(x.keys() - y.keys()):
        v = x[k]["values"]
        matches = by_address.get(
            tuple(
                v.get(f) for f in ("scope", "device", "namespace", "address", "type")
            ),
            [],
        )
        if len(matches) == 1:
            candidates.append(
                dict(before=k, after=matches[0], requires_confirmation=True)
            )
    return dict(
        possible_renames=candidates,
        mode="cross_metadata_compare" if migration else "export_only",
        changes=changes,
        baseline_issues=i,
        candidate_issues=j,
        sources=[a["sources"], b["sources"]],
        metadata=[
            {
                k: s[k]
                for k in ("cpu_model", "project_id", "tool_build", "firmware_target")
            }
            for s in (a, b)
        ],
    )


def bounds(values):
    try:
        low, high = (Decimal(values[k]) for k in ("min", "max"))
        need(low.is_finite() and high.is_finite() and low <= high, "BAD_RANGE")
        return low, high
    except (KeyError, InvalidOperation):
        raise Problem("BAD_RANGE")


def check(s, bindings):
    idx, issues = index(s)
    missing = []
    evidence = []
    used = set()
    ids = set()
    for t in bindings:
        key = t.scope, t.symbol
        r = idx.get(key)

        def issue(code):
            issues.append(dict(id=t.id, code=code, row=r and r["source_row"]))

        if t.id in ids:
            issue("DUPLICATE_ID")
        ids.add(t.id)
        if not r:
            issue("MISSING_SYMBOL")
            continue
        used.add(key)
        evidence.append(
            dict(
                id=t.id,
                scope=t.scope,
                symbol=t.symbol,
                row=r["source_row"],
                peer_row=r.get("peer_row"),
            )
        )
        v = r["values"]
        for f in (
            "type",
            "unit",
            "scale",
            "namespace",
            "address",
            "device",
            "count",
            "length",
            "period",
        ):
            want = getattr(t, f)
            if want is not None and v.get(f) != want:
                issue(f.upper() + "_MISMATCH")
        if t.minimum is not None or t.maximum is not None:
            lo, hi = bounds(dict(min=t.minimum or "", max=t.maximum or ""))
            if not v.get("min") or not v.get("max"):
                missing.append([t.id, "range"])
            else:
                lower, upper = bounds(v)
                if lo < lower or hi > upper:
                    issue("RANGE_EXCEEDED")
        if v["type"] not in TYPES.values():
            missing.append([t.id, "type"])
        if v["access"] not in ("read", "write", "read_write"):
            missing.append([t.id, "access"])
        elif v["access"] not in (t.direction, "read_write"):
            issue("DIRECTION_MISMATCH")
        if t.namespace != "symbolic":
            if not all(
                (t.address, t.device, v.get("address"), v.get("device"))
            ) or t.namespace not in ("H5uTcpMonitor", "soft_element"):
                missing.append([t.id, "mapping"])
            if t.namespace == "H5uTcpMonitor" and not re.fullmatch(
                r"[A-Z]+ [0-9A-Fa-f]+", v.get("address", "")
            ):
                issue("INVALID_MONITOR_ADDRESS")
        if int(v.get("count") or 1) > 1 and t.count is None:
            missing.append([t.id, "count"])
    return dict(
        status="FAIL" if issues else "UNKNOWN" if missing else "PASS",
        issues=issues,
        missing_information=missing,
        unused=sorted(idx.keys() - used),
        sources=s["sources"],
        evidence=evidence,
        checked=len(bindings),
    )
