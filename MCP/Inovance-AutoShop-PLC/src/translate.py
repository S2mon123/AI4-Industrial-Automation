"""Emit isolated internal variable LiteST review sources. Never assign physical I/O."""

import re
from collections import defaultdict

# H5U has no unsigned WORD/UINT/USINT variable type; the native table stores
# these values in an INT container.  Treat them as INT for conversion checks.
H5U_TYPE = {
    "WORD": "INT",
    "UINT": "INT",
    "USINT": "INT",
    "BYTE": "INT",
    "DWORD": "DINT",
    "UDINT": "DINT",
}
CONVERSIONS = {
    ("BOOL", "INT"): "BOOL_TO_INT",
    ("BOOL", "DINT"): "BOOL_TO_DINT",
    ("BOOL", "REAL"): "BOOL_TO_REAL",
    ("INT", "BOOL"): "INT_TO_BOOL",
    ("INT", "DINT"): "INT_TO_DINT",
    ("INT", "REAL"): "INT_TO_REAL",
    ("DINT", "BOOL"): "DINT_TO_BOOL",
    ("DINT", "INT"): "DINT_TO_INT",
    ("DINT", "REAL"): "DINT_TO_REAL",
    ("REAL", "BOOL"): "REAL_TO_BOOL",
    ("REAL", "INT"): "REAL_TO_INT",
    ("REAL", "DINT"): "REAL_TO_DINT",
}


def convert_value(expr, source, target):
    """Insert an explicit H5U conversion when a scalar assignment changes type."""
    source = H5U_TYPE.get(str(source).upper(), str(source).upper())
    target = H5U_TYPE.get(str(target).upper(), str(target).upper())
    if source == target or source == "UNKNOWN" or target == "UNKNOWN":
        return expr
    function = CONVERSIONS.get((source, target))
    return f"{function}({expr})" if function else expr


def compile_graph(g):
    symbols = {}
    vtypes = {}
    types = {t["name"]: t["type"] for t in g["tags"]}
    for b in g["blocks"]:
        for m in b["members"]:
            prefix = b["name"] + "." if b["language"] == "DB" else b["name"] + ".#"
            types[prefix + m["name"]] = m["type"]

    def var(key, typ=None):
        if key not in symbols:
            base = re.sub(r"\[\d+\]", "", key)
            data = typ or types.get(base, "UNKNOWN")
            data = re.sub(r"(?i)^array\[.*\] of ", "", data)
            symbols[key] = dict(
                name="V%04d" % (len(symbols) + 1), type=data.upper(), source=key
            )
            vtypes[symbols[key]["name"]] = data.upper()
        return symbols[key]["name"]

    for t in types:
        if not re.match(r"(?i)array", types[t]) and types[t] != "Void":
            var(t)
    outputs = {}
    gaps = []
    translated = 0
    for b in g["blocks"]:
        name = b["name"]
        if not b["networks"] and not b["scl"]:
            continue
        lines = ["// Offline source review only"]

        def sym(k):
            return var(name + "." + k if k.startswith("#") else k)

        for body in b["scl"]:
            for line in body.splitlines():
                if not line.strip() or line.strip().startswith("//"):
                    continue

                def replace(m):
                    v = m.group()
                    if v in (
                        "IF",
                        "THEN",
                        "ELSIF",
                        "ELSE",
                        "END_IF",
                        "AND",
                        "NOT",
                        "OR",
                        "TRUE",
                        "FALSE",
                    ):
                        return v
                    if v.endswith(".%X0"):
                        return sym(v[:-4]) + ".0"
                    return sym(v)

                line = re.sub(
                    r"#?(?:[^\W\d]|\d+_)\w*(?:\.\w+|\[\d+\]|\.\%X0)*", replace, line
                )
                lines.append(
                    re.sub(
                        r"\b(V\d{4})(\s*:=\s*)(V\d{4})(?![\w.])",
                        lambda m: m[1]
                        + m[2]
                        + convert_value(
                            m[3],
                            vtypes.get(m[3], "UNKNOWN"),
                            vtypes.get(m[1], "UNKNOWN"),
                        ),
                        line,
                    )
                )
        for i, n in enumerate(b["networks"], 1):
            lines.append("// Network " + str(i))
            nodes = n["nodes"]
            incoming = {}
            targets = defaultdict(list)
            for w in n["wires"]:
                start, *ends = w["ends"]
                for end in ends:
                    if end[0] == "NameCon":
                        incoming[end[1], end[2]] = start
                    if end[0] == "IdentCon":
                        targets[start[1], start[2]].append(end[1])
            results = {}

            def val(uid):
                node = nodes[uid]
                if node["scope"] in ("LiteralConstant", "TypedConstant"):
                    value = node["value"]
                    if not re.fullmatch(r"-?\d+(\.\d+)?", value):
                        raise ValueError("typed literal")
                    return value
                return sym(node["value"])

            def pin(k):
                t, u, p = incoming[uid, k]
                if t == "Powerrail":
                    return "TRUE"
                if t == "IdentCon":
                    return val(u)
                return results[u, p]

            def temp(typ="BOOL"):
                return var("TEMP_" + name + "/" + str(i) + "/" + uid, typ)

            def assign(condition, left, right):
                atom = right.strip()
                if re.fullmatch(r"V\d{4}", atom):
                    right = convert_value(
                        atom, vtypes.get(atom, "UNKNOWN"), vtypes.get(left, "UNKNOWN")
                    )
                if condition == "TRUE":
                    return left + " := " + right + ";"
                return (
                    "IF " + condition + " THEN " + left + " := " + right + "; END_IF;"
                )

            def dest(p):
                ids = targets[uid, p]
                if len(ids) != 1:
                    raise ValueError("output cardinality")
                return val(ids[0])

            for uid, node in nodes.items():
                op = node["op"]
                if op == "Access":
                    continue
                try:
                    text = []
                    if op in (
                        "Contact",
                        "Eq",
                        "Ne",
                        "Gt",
                        "Le",
                        "Ge",
                        "O",
                        "Not",
                        "PContact",
                        "PBox",
                    ):
                        if op == "Contact":
                            expr = (
                                pin("in")
                                + " AND "
                                + ("NOT " if node["negated"] else "")
                                + pin("operand")
                            )
                        elif op in ("PContact", "PBox"):
                            x = pin("operand" if op == "PContact" else "in")
                            expr = (
                                (pin("pre") + " AND " if op == "PContact" else "")
                                + x
                                + " AND NOT "
                                + pin("bit")
                            )
                        elif op == "Not":
                            expr = "NOT " + pin("in")
                        elif op == "O":
                            expr = " OR ".join(pin(k) for u, k in incoming if u == uid)
                        else:
                            sign = {
                                "Eq": "=",
                                "Ne": "<>",
                                "Gt": ">",
                                "Le": "<=",
                                "Ge": ">=",
                            }[op]
                            expr = (
                                f"{pin('pre')} AND ({pin('in1')} {sign} {pin('in2')})"
                            )
                        text.append(assign("TRUE", temp(), expr))
                        if op in ("PContact", "PBox"):
                            text.append(assign("TRUE", pin("bit"), x))
                        results[uid, "out"] = temp()
                    elif op in ("Coil", "SCoil", "RCoil"):
                        cond = pin("in")
                        text.append(
                            assign("TRUE", pin("operand"), cond)
                            if op == "Coil"
                            else assign(
                                cond,
                                pin("operand"),
                                "TRUE" if op == "SCoil" else "FALSE",
                            )
                        )
                        results[uid, "out"] = cond
                    elif op in ("Move", "Mul", "Div", "Add", "Sub", "Convert", "Mux"):
                        cond = pin("en")
                        target = dest("out1" if op == "Move" else "out")
                        if op == "Mux":
                            choices = [
                                k
                                for u, k in incoming
                                if u == uid and k.startswith("in")
                            ]
                            text.append("IF " + cond + " THEN CASE " + pin("k") + " OF")
                            for k in choices:
                                text.append(
                                    k[2:] + ": " + assign("TRUE", target, pin(k))
                                )
                            if incoming[uid, "else"][0] == "OpenCon":
                                gaps.append(
                                    [
                                        name,
                                        i,
                                        uid,
                                        op,
                                        "unconnected ELSE: review out-of-range behavior",
                                    ]
                                )
                            else:
                                text.append(
                                    "ELSE " + assign("TRUE", target, pin("else"))
                                )
                            text.append("END_CASE; END_IF;")
                        else:
                            if op in ("Move", "Convert"):
                                expr = pin("in")
                            else:
                                expr = (
                                    pin("in1")
                                    + " "
                                    + {"Mul": "*", "Div": "/", "Add": "+", "Sub": "-"}[
                                        op
                                    ]
                                    + " "
                                    + pin("in2")
                                )
                            text.append(assign(cond, target, expr))
                            if op == "Convert":
                                gaps.append(
                                    [name, i, uid, op, "check numeric conversion"]
                                )
                        results[uid, "eno"] = cond
                    elif op == "TON":
                        pt = nodes[incoming[uid, "PT"][1]]["value"]
                        match = re.fullmatch(r"(?i)t#(\d+)(ms|s)", pt)
                        if not match:
                            raise ValueError("timer literal")
                        ms = int(match[1]) * (1000 if match[2].lower() == "s" else 1)
                        clock = var("TEMP_elapsed_ms", "DINT")
                        elapsed = var(
                            "TEMP_et" + name + "/" + str(i) + "/" + uid, "DINT"
                        )
                        text.append(
                            f"IF {pin('IN')} THEN IF {elapsed} < {ms} THEN {elapsed} := {elapsed} + {clock}; END_IF; ELSE {elapsed} := 0; END_IF;"
                        )
                        text.append(f"{temp()} := {elapsed} >= {ms};")
                        results[uid, "Q"] = temp()
                        gaps.append([name, i, uid, op, "supply scan interval in ms"])
                    elif op == "Call":
                        text.append(
                            "// CALL "
                            + node["value"].replace("\n", " ")
                            + " when "
                            + pin("en")
                        )
                        gaps.append([name, i, uid, op, "link " + node["value"]])
                    else:
                        raise ValueError("native adapter required")
                    lines.extend(text)
                    if op != "Call":
                        translated += 1
                except (KeyError, ValueError) as e:
                    gaps.append([name, i, uid, op, str(e)])
                    lines.append("// BLOCKED " + uid + " " + op)
        outputs[name] = "\n".join(lines) + "\n"
    # Expose declared array elements even if they are only referenced by a panel.
    for key, typ in types.items():
        m = re.fullmatch(r"(?i)array\[(\d+)\.\.(\d+)\] of (\w+)", typ)
        if m:
            start, stop = int(m[1]), int(m[2])
            if 0 <= stop - start < 2000 and len(symbols) + stop - start < 20000:
                for i in range(start, stop + 1):
                    var(f"{key}[{i}]", m[3])
            else:
                gaps.append([key, 0, "", "Array", "check bounds"])
    return outputs, list(symbols.values()), gaps, translated
