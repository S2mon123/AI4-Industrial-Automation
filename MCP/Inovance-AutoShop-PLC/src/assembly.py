"""Offline component assembly. Operate on a blank model or a prior transaction."""

from . import core as c
from .migration import summary


def instructions(g):
    for t in g["tags"]:
        yield ["tag", t]
    for b in g["blocks"]:
        k = b["name"]
        yield ["block", k, b["kind"], b["language"], b["source"]]
        for v in b["members"]:
            yield ["member", k, v]
        for i, n in enumerate(b["networks"], 1):
            yield ["network", k, i]
            for u, x in n["nodes"].items():
                yield ["insert", k, i, u, x]
    for b in g["blocks"]:
        for i, n in enumerate(b["networks"], 1):
            for w in n["wires"]:
                yield ["connect", b["name"], i, w["id"], w["ends"]]
    for t in g["panels"]:
        yield ["panel", t]
    for s in g["screens"]:
        p = s["source"]
        yield ["screen", p, s["name"], s.get("width"), s.get("height")]
        for t in s["items"]:
            yield ["widget", p, {k: v for k, v in t.items() if k != "actions"}]
            for a in t["actions"]:
                yield ["event", p, t["id"], a]
        for a in s["events"]:
            yield ["screen_action", p, a]
    for b in g["blocks"]:
        for body in b["scl"]:
            yield ["source", b["name"], body]


def assemble(ops, files):
    g = dict(files=files, tags=[], panels=[], blocks=[], screens=[])
    blocks = {}
    screens = {}
    widgets = {}
    nets = {}
    wires = set()
    c.need(isinstance(ops, list) and 0 < len(ops) <= 50000, "INVALID_OPERATION_COUNT")
    for row, op in enumerate(ops, 1):
        try:
            kind, *args = op
            key = args[0]
            if kind == "tag":
                g["tags"].append(key)
            elif kind == "panel":
                g["panels"].append(key)
            elif kind == "block":
                k, typ, lang, source = args
                c.need(k not in blocks, "DUPLICATE_BLOCK", row)
                blocks[k] = dict(
                    name=k,
                    kind=typ,
                    source=source,
                    language=lang,
                    members=[],
                    networks=[],
                    scl=[],
                )
                g["blocks"].append(blocks[k])
            elif kind == "network":
                k, i = args
                c.need(i == len(blocks[k]["networks"]) + 1, "NETWORK_ORDER", row)
                nets[k, i] = dict(nodes={}, wires=[])
                blocks[k]["networks"].append(nets[k, i])
            elif kind in ("source", "member"):
                blocks[key]["scl" if kind == "source" else "members"].append(args[1])
            elif kind == "insert":
                k, i, u, node = args
                nodes = nets[k, i]["nodes"]
                c.need(u not in nodes and node["op"], "INVALID_NODE", row)
                nodes[u] = node
            elif kind == "connect":
                k, i, u, ends = args
                net = nets[k, i]
                c.need((k, i, u) not in wires and len(ends) >= 2, "INVALID_WIRE", row)
                for typ, part, pin in ends:
                    c.need(
                        typ in ("OpenCon", "Powerrail")
                        or (part in net["nodes"] and typ in ("NameCon", "IdentCon")),
                        "DANGLING_WIRE",
                        row,
                    )
                wires.add((k, i, u))
                net["wires"].append(dict(id=u, ends=ends))
            elif kind == "screen":
                k, name, width, height = args
                c.need(k not in screens, "DUPLICATE_SCREEN", row)
                screens[k] = dict(
                    source=k, name=name, width=width, height=height, items=[], events=[]
                )
                g["screens"].append(screens[k])
            elif kind == "widget":
                w = args[1]
                c.need((key, w["id"]) not in widgets, "DUPLICATE_WIDGET", row)
                item = dict(w, actions=[])
                widgets[key, w["id"]] = item
                screens[key]["items"].append(item)
            elif kind == "event":
                widgets[key, args[1]]["actions"].append(args[2])
            elif kind == "screen_action":
                screens[key]["events"].append(args[1])
            else:
                raise c.Problem("UNKNOWN_OPERATION", row)
        except (KeyError, TypeError, IndexError, ValueError) as e:
            if isinstance(e, c.Problem):
                raise
            raise c.Problem("INVALID_OPERATION row=" + str(row)) from None
    summary(g)
    return g
