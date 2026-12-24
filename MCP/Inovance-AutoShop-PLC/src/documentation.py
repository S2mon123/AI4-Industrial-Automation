"""Search explicitly configured local vendor help. Never execute document content."""

import hashlib
import os
import re
from html.parser import HTMLParser
from pathlib import Path

from . import core as c


class Text(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.hidden = 0
        self.parts = []

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style"):
            self.hidden += 1
        elif tag in ("p", "li", "tr", "h1", "h2", "h3", "br"):
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag in ("script", "style"):
            self.hidden = max(0, self.hidden - 1)

    def handle_data(self, value):
        if not self.hidden:
            self.parts.append(value)


def help_root(product):
    path = Path(
        os.environ.get(
            {"autoshop": "AUTOSHOP_HELP_ROOT", "inotouchpad": "INOTOUCHPAD_HELP_ROOT"}[
                product
            ],
            "",
        )
    )
    c.need(path.is_absolute() and path.is_dir(), "HELP_ROOT_NOT_CONFIGURED")
    for parent in (path, *path.parents):
        c.need(not parent.is_symlink() and not parent.is_junction(), "LINK_DENIED")
    return path


def document(path, base):
    c.need(
        path.resolve().is_relative_to(base.resolve())
        and not path.is_symlink()
        and not path.is_junction(),
        "LINK_DENIED",
    )
    with path.open("rb") as stream:
        raw = stream.read(1024 * 1024 + 1)
    c.need(len(raw) <= 1024 * 1024, "DOCUMENT_LIMIT")
    declared = re.search(rb"charset\s*=\s*[\"\x27]?([a-zA-Z0-9_-]+)", raw[:2048])
    encoding = declared[1].decode("ascii").lower() if declared else "utf-8-sig"
    c.need(
        encoding in ("utf-8", "utf-8-sig", "gb2312", "gbk", "gb18030"), "HELP_ENCODING"
    )
    parser = Text()
    parser.feed(raw.decode(encoding))
    lines = [
        re.sub(r"\s+", " ", line).strip() for line in "".join(parser.parts).splitlines()
    ]
    return [line for line in lines if line], hashlib.sha256(raw).hexdigest()


def search(product, query, limit=5):
    base = help_root(product)
    terms = query.casefold().split()
    c.need(0 < len(terms) <= 8 and all(len(t) <= 80 for t in terms), "QUERY_LIMIT")
    candidates = list(base.glob("*.htm")) + list(base.glob("*.html"))
    c.need(len(candidates) <= 5000, "HELP_FILE_LIMIT")
    hits = []
    for path in sorted(candidates):
        lines, sha = document(path, base)
        for number, line in enumerate(lines, 1):
            if all(term in line.casefold() for term in terms):
                hits.append(
                    dict(
                        document=path.name,
                        text_line=number,
                        excerpt=line[:800],
                        sha256=sha,
                    )
                )
                break
    return dict(
        product=product,
        query=query,
        matches=len(hits),
        results=hits[:limit],
        interpretation="Help text evidence only. No callable interface inferred.",
    )


def capabilities():
    roots = {
        "autoshop": (
            "AUTOSHOP_ROOT",
            "AutoShop.exe",
            ["APipe.dll", "InterfaceMgr.dll", "ProjectConvert.dll"],
        ),
        "inotouchpad": (
            "INOTOUCHPAD_ROOT",
            "InoTouchPad.exe",
            ["ITPSDK.dll", "ItpInterfaceManager.dll", "ScriptModule.dll"],
        ),
    }
    result = {}
    for product, (env, exe, hints) in roots.items():
        root = Path(os.environ.get(env, ""))
        configured = root.is_absolute() and root.is_dir()
        result[product] = dict(
            configured=configured,
            installed=bool(configured and (root / exe).is_file()),
            component_hints=[
                name for name in hints if configured and (root / name).is_file()
            ],
            authoring="NOT_VERIFIED",
            native_compile="NOT_VERIFIED",
            computer_use_authoring=False,
        )
    return dict(
        products=result,
        interface_evidence_required=[
            "documented entry point and parameter contract",
            "runtime version and permitted distribution",
            "isolated write, reopen and compile evidence",
        ],
        policy="Computer Use is permitted for inspection only.",
    )
