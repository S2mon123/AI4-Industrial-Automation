"""Validate documented InoTouchPad variable CSV without assigning addresses."""

import csv
import io
import re

from . import core as c


def check(file, encoding):
    raw = c.read(file, [".csv"])
    text, enc = c.decode(raw, encoding)
    lines = text.splitlines(keepends=True)
    c.need(len(lines) <= 20050, "CSV_LIMIT")
    start = next(
        (
            i
            for i, x in enumerate(lines)
            if x.strip() and not x.startswith("#") and not x.startswith("{")
        ),
        len(lines),
    )
    reader = csv.reader(io.StringIO("".join(lines[start:])), strict=True)
    header = next(reader, [])
    norm = [
        x.strip()
        .replace("上限值", "上限")
        .replace("下限值", "下限")
        .replace("起始值", "初始值")
        for x in header
    ]
    c.need(norm == c.HEADER, "UNSUPPORTED_HMI_HEADER")
    sizes = {
        "Bool": 1,
        "Int16": 2,
        "UInt16": 2,
        "Int32": 4,
        "UInt32": 4,
        "Float": 4,
        "Double": 8,
        "Int64": 8,
        "UInt64": 8,
        "DateTime": 8,
    }
    periods = {"1h", "1min", "10s", "5s", "2s", "1s", "500ms", "100ms"}
    issues = []
    names = {}
    count = 0
    for row in reader:
        number = start + reader.line_num

        def error(code):
            issues.append(dict(row=number, code=code))

        if not row:
            continue
        count += 1
        if len(row) != 13:
            error("COLUMN_COUNT")
            continue
        (
            name,
            connection,
            typ,
            length,
            array,
            address,
            period,
            mode,
            upper,
            lower,
            initial,
            comment,
            group,
        ) = row
        if any(x.lstrip().startswith(("=", "+", "@")) for x in row):
            error("FORMULA")
        if not name:
            error("EMPTY_NAME")
        if name in names:
            error("DUPLICATE_NAME")
        names[name] = number
        if not re.fullmatch("[1-9][0-9]*", array) or not re.fullmatch(
            "[1-9][0-9]*", length
        ):
            error("INVALID_SIZE")
            continue
        n, byte_length = int(array), int(length)
        if n > 2000:
            error("ARRAY_LIMIT")
        if typ in sizes:
            if byte_length != sizes[typ] * n:
                error("LENGTH_MISMATCH")
        elif typ in ("String", "WString"):
            if n != 1 or not (
                (12 <= byte_length <= 255) if typ == "String" else (4 <= byte_length <= 512 and byte_length % 2 == 0)
            ):
                error("STRING_LENGTH")
        else:
            error("UNKNOWN_TYPE")
        if not address:
            error("MISSING_ADDRESS")
        if period not in periods:
            error("CUSTOM_PERIOD_REQUIRES_CONFIRMATION")
        if mode not in ("0", "1", "2"):
            error("INVALID_MODE")
        if not group.isdigit():
            error("INVALID_GROUP")
        try:
            from decimal import Decimal

            if (
                upper
                and lower
                and (
                    not Decimal(upper).is_finite()
                    or not Decimal(lower).is_finite()
                    or Decimal(upper) < Decimal(lower)
                )
            ):
                error("INVALID_RANGE")
        except Exception:
            error("INVALID_RANGE")
        if typ in ("Bool", "String", "WString", "DateTime") and (upper or lower):
            error("RANGE_NOT_SUPPORTED")
    c.need(count > 0, "EMPTY_TABLE")
    return dict(
        status="FAIL" if issues else "PASS",
        rows=count,
        issues=issues,
        sha256=c.digest(raw),
        encoding=enc,
        native_import=False,
        missing_information=[
            "connection exists in target project",
            "address syntax for selected protocol",
            "import in isolated InoTouchPad project",
        ],
    )
