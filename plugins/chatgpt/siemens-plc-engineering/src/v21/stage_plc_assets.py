"""Stage a V21 PLC rebuild bundle and normalize fixed two-input DIV templates."""
import hashlib
import json
from pathlib import Path
import re
import shutil
import sys
import xml.etree.ElementTree as ET


def local_name(tag):
    return tag.rsplit("}", 1)[-1]


def normalize_xml(data):
    root = ET.fromstring(data)
    edits = []
    for network in root.iter():
        if local_name(network.tag) != "FlgNet":
            continue
        connections = {}
        for connector in network.iter():
            if local_name(connector.tag) == "NameCon":
                uid = connector.get("UId")
                connections.setdefault(uid, set()).add(connector.get("Name", "").lower())
        for part in network.iter():
            if local_name(part.tag) != "Part" or part.get("Name") != "Div":
                continue
            uid = part.get("UId")
            pins = connections.get(uid, set())
            if not {"in1", "in2", "out"} <= pins or any(p.startswith("in") and p not in ("in1", "in2") for p in pins):
                continue
            cardinality = [x for x in part if local_name(x.tag) == "TemplateValue" and
                           x.get("Name") == "Card" and x.get("Type", "").lower() == "cardinality"]
            if len(cardinality) == 1 and (cardinality[0].text or "").strip() == "2":
                part.remove(cardinality[0])
                edits.append(uid)
    if not edits:
        return data, edits

    # Keep the vendor's namespace declarations and XML formatting intact.
    div = re.compile(rb'<Part\b(?=[^>]*\bName="Div")(?=[^>]*\bUId="(\d+)")[^>]*>.*?</Part>', re.DOTALL)
    card = re.compile(rb'<TemplateValue\b(?=[^>]*\bName="Card")(?=[^>]*\bType="Cardinality")[^>]*>\s*2\s*</TemplateValue>', re.IGNORECASE)
    replacements = []

    def rewrite(match):
        uid = match.group(1).decode("ascii")
        if uid not in edits:
            return match.group(0)
        result, count = card.subn(b"", match.group(0))
        replacements.extend([uid] * count)
        return result

    staged = div.sub(rewrite, data)
    expected_xml = ET.canonicalize(ET.tostring(root), strip_text=True, rewrite_prefixes=True)
    staged_xml = ET.canonicalize(staged, strip_text=True, rewrite_prefixes=True)
    if sorted(edits) != sorted(replacements) or expected_xml != staged_xml:
        raise ValueError("The source DIV metadata could not be normalized without modifying other XML.")
    return staged, edits


def main(source, output):
    manifest = json.loads(source.read_text(encoding="utf-8-sig"))
    output.mkdir(parents=True, exist_ok=False)
    log = []
    for entry in manifest["software"]:
        if not entry["asset"]:
            continue
        rel = Path(entry["asset"])
        if rel.is_absolute() or ".." in rel.parts:
            raise ValueError(f"Asset must be inside the bundle: {rel}")
        original = (source.parent / rel).resolve(strict=True)
        original.relative_to(source.parent.resolve(strict=True))
        dest = output / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        data = original.read_bytes()
        staged, edits = normalize_xml(data)
        dest.write_bytes(staged)
        if edits:
            log.append({"asset": str(rel), "block": entry["name"],
                        "fixedDivPartUids": edits, "inputSha256": hashlib.sha256(data).hexdigest(),
                        "stagedSha256": hashlib.sha256(staged).hexdigest()})
    shutil.copyfile(source, output / "rebuild.json")
    (output / "compatibility.json").write_text(json.dumps(log, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit("Usage: python stage_plc_assets.py <rebuild.json> <new-directory>")
    main(Path(sys.argv[1]), Path(sys.argv[2]))

