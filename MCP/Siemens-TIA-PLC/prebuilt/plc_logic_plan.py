"""Analyze PLC engineering exports and build new V21 documents from an editable plan.

Only analyze reads the baseline bundle. Generate takes the standalone plan, and
places new block declarations, instructions, operands, and wires into fresh
documents. It never opens a baseline XML file or a TIA project.
"""
import argparse
from collections import Counter
from copy import deepcopy
from itertools import count
import json
from pathlib import Path
import xml.etree.ElementTree as ET


INTERFACE = "http://www.siemens.com/automation/Openness/SW/Interface/v5"
LAD = "http://www.siemens.com/automation/Openness/SW/NetworkSource/FlgNet/v5"
SCL = "http://www.siemens.com/automation/Openness/SW/NetworkSource/StructuredText/v4"

OBJECT_TYPES = {
    "SW.Tags.PlcTagTable": "tagTable", "SW.Types.PlcStruct": "type",
    "SW.Blocks.FC": "function", "SW.Blocks.FB": "functionBlock",
    "SW.Blocks.OB": "organizationBlock", "SW.Blocks.GlobalDB": "globalDb",
    "SW.Blocks.InstanceDB": "instanceDb",
}
PROPERTIES = set("""
Name Namespace AutoNumber HeaderAuthor HeaderFamily HeaderName HeaderVersion
IsIECCheckEnabled MemoryLayout Number ProgrammingLanguage SetENOAutomatically
UDABlockProperties UDAEnableTagReadback IsOnlyStoredInLoadMemory IsRetainMemResEnabled
IsWriteProtectedInAS MemoryReserve SecondaryType IsFailsafeCompliant InstanceOfName
OfSystemLibElement OfSystemLibVersion DataTypeName ExternalAccessible ExternalVisible
ExternalWritable LogicalAddress
""".split())
DECLARATION_CHILDREN = {
    "Sections": {"Section"}, "Section": {"Member", "Sections"},
    "Member": {"AttributeList", "Comment", "StartValue", "Sections", "Subelement"},
    "AttributeList": {"BooleanAttribute"}, "Comment": {"MultiLanguageText"},
    "Subelement": {"Comment", "StartValue"}, "BooleanAttribute": set(),
    "StartValue": set(), "MultiLanguageText": set(),
}
DECLARATION_FIELDS = {"Name", "Datatype", "Version", "Accessibility", "Informative",
                      "Remanence", "SystemDefined", "Lang", "Path"}
EXPRESSION_CHILDREN = {
    "Symbol": {"Component", "Token"}, "Component": {"Access", "Token", "BooleanAttribute"},
    "Access": {"Symbol", "Constant"}, "Constant": {"ConstantType", "ConstantValue"},
    "ConstantType": set(), "ConstantValue": set(), "BooleanAttribute": set(), "Token": set(),
}
EXPRESSION_FIELDS = {"Scope", "Name", "AccessModifier", "Text"}


def local(tag):
    return tag.rsplit("}", 1)[-1]


def json_read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def json_write(path, obj):
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def empty_attributes(node, accepted):
    require(not (set(node.attrib) - set(accepted)), f"Unsupported attributes on {local(node.tag)}: {node.attrib}")


def scalar(node):
    require(len(node) == 0, f"Unexpected children in {local(node.tag)}")
    return node.text or ""


def insert(parent, name, attrs=None, value=None):
    node = ET.SubElement(parent, name, attrs if attrs is not None else {})
    node.text = value or None
    return node


def read_tree(node, vocabulary, fields):
    kind = local(node.tag)
    require(kind in vocabulary, f"Unsupported declaration or expression: {kind}")
    empty_attributes(node, fields | {"UId"})
    require(all(local(x.tag) in vocabulary[kind] for x in node), f"Unsupported contents of {kind}")
    item = {"kind": kind}
    attrs = {k: v for k, v in node.attrib.items() if k != "UId"}
    if attrs:
        item["fields"] = attrs
    if "UId" in node.attrib:
        item["uid"] = True
    if len(node):
        item["children"] = [read_tree(x, vocabulary, fields) for x in node]
    elif node.text is not None:
        item["value"] = node.text
    return item


def emit_tree(parent, item, vocabulary, fields, next_uid=None):
    kind = item["kind"]
    attrs = dict(item.get("fields", {}))
    children = item.get("children", [])
    require(kind in vocabulary and set(attrs) <= fields, f"Invalid declaration or expression: {kind}")
    require(all(x["kind"] in vocabulary[kind] for x in children), f"Invalid children in {kind}")
    if item.get("uid"):
        require(next_uid is not None, f"Unexpected UID on {kind}")
        attrs["UId"] = str(next(next_uid))
    if kind == "Sections" and parent.tag == "Interface":
        attrs["xmlns"] = INTERFACE
    node = insert(parent, kind, attrs, item.get("value"))
    for child in children:
        emit_tree(node, child, vocabulary, fields, next_uid)
    return node


def read_labels(parent):
    labels = []
    for text in parent.findall("./ObjectList/MultilingualText"):
        lines = []
        for attrs in text.findall("./ObjectList/MultilingualTextItem/AttributeList"):
            lines.append({"culture": attrs.findtext("Culture"), "text": attrs.findtext("Text", "")})
        labels.append({"role": text.attrib["CompositionName"], "lines": lines})
    return labels


def check_object_list(node, allowed):
    objects = node.find("ObjectList")
    if objects is not None:
        require(all(child.tag in allowed for child in objects),
                f"Unsupported nested object in {node.tag}")


def emit_labels(objects, labels, next_id):
    for label in labels:
        text = insert(objects, "MultilingualText", {"ID": format(next(next_id), "X"), "CompositionName": label["role"]})
        items = insert(text, "ObjectList")
        for line in label["lines"]:
            item = insert(items, "MultilingualTextItem", {"ID": format(next(next_id), "X"), "CompositionName": "Items"})
            attrs = insert(item, "AttributeList")
            insert(attrs, "Culture", value=line["culture"])
            insert(attrs, "Text", value=line["text"])


def read_properties(node):
    result = {}
    for entry in node.find("AttributeList"):
        name = local(entry.tag)
        if name == "Interface":
            require(len(entry) == 1 and entry[0].tag == f"{{{INTERFACE}}}Sections", "Unsupported block interface")
            result["declarations"] = read_tree(entry[0], DECLARATION_CHILDREN, DECLARATION_FIELDS)
        else:
            require(name in PROPERTIES and name not in result, f"Unsupported or repeated property {name}")
            result[name] = scalar(entry)
    return result


def emit_properties(owner, props):
    attrs = insert(owner, "AttributeList")
    for name, value in props.items():
        if name == "declarations":
            emit_tree(insert(attrs, "Interface"), value, DECLARATION_CHILDREN, DECLARATION_FIELDS)
        else:
            require(name in PROPERTIES and isinstance(value, str), f"Invalid property {name}")
            insert(attrs, name, value=value)


def read_graph(network):
    require(network.tag == f"{{{LAD}}}FlgNet", "Unsupported ladder namespace")
    nodes = network.find(f"{{{LAD}}}Parts")
    uid_map = {n.attrib["UId"]: f"e{index}" for index, n in enumerate(nodes, 1)}
    require(len(uid_map) == len(nodes), "Repeated element ID")
    elements = []
    for node in nodes:
        role = local(node.tag)
        key = uid_map[node.attrib["UId"]]
        if role == "Access":
            model = read_tree(node, EXPRESSION_CHILDREN, EXPRESSION_FIELDS)
            model.pop("uid", None)
            elements.append({"id": key, "operand": model})
        elif role == "Part":
            empty_attributes(node, {"UId", "Name", "Version", "DisabledENO"})
            part = {"id": key, "instruction": node.attrib["Name"], "settings": []}
            for attr, field in (("Version", "version"), ("DisabledENO", "disabledENO")):
                if attr in node.attrib:
                    part[field] = node.attrib[attr]
            for option in node:
                option_type = local(option.tag)
                if option_type == "Instance":
                    empty_attributes(option, {"Scope", "UId"})
                    require(all(local(x.tag) == "Component" for x in option), "Unsupported instance reference")
                    part["settings"].append({"instance": {"scope": option.attrib["Scope"],
                        "components": [read_tree(x, EXPRESSION_CHILDREN, EXPRESSION_FIELDS) for x in option]}})
                elif option_type == "TemplateValue":
                    empty_attributes(option, {"Name", "Type"})
                    part["settings"].append({"template": option.attrib["Name"], "type": option.attrib["Type"],
                                             "value": scalar(option)})
                else:
                    require(option_type in {"Negated", "AutomaticTyped"}, f"Unsupported instruction setting {option_type}")
                    empty_attributes(option, {"Name"})
                    require(not scalar(option), f"Unexpected text in {option_type}")
                    part["settings"].append({"negatePin" if option_type == "Negated" else "automaticTypePin": option.attrib["Name"]})
            elements.append(part)
        elif role == "Call":
            empty_attributes(node, {"UId"})
            require(len(node) == 1 and local(node[0].tag) == "CallInfo", "Unsupported block call")
            empty_attributes(node[0], {"Name", "BlockType"})
            require(not scalar(node[0]), "Unsupported parameter declaration in block call")
            elements.append({"id": key, "call": node[0].attrib["Name"], "blockType": node[0].attrib["BlockType"]})
        else:
            raise ValueError(f"Unsupported ladder element {role}")
    connections = []
    for wire in network.find(f"{{{LAD}}}Wires"):
        require(local(wire.tag) == "Wire", "Unexpected ladder wire")
        empty_attributes(wire, {"UId"})
        endpoints = []
        for end in wire:
            kind = local(end.tag)
            require(not scalar(end), f"Unexpected content at ladder terminal {kind}")
            if kind == "Powerrail":
                empty_attributes(end, set())
                endpoints.append({"rail": True})
            elif kind == "NameCon":
                empty_attributes(end, {"UId", "Name"})
                endpoints.append({"element": uid_map[end.attrib["UId"]], "pin": end.attrib["Name"]})
            elif kind == "IdentCon":
                empty_attributes(end, {"UId"})
                endpoints.append({"operand": uid_map[end.attrib["UId"]]})
            elif kind == "OpenCon":
                empty_attributes(end, {"UId"})
                endpoints.append({"unconnected": True})
            else:
                raise ValueError(f"Unsupported terminal {kind}")
        connections.append(endpoints)
    return {"elements": elements, "connections": connections}


def write_graph(source, plan):
    graph = insert(source, "FlgNet", {"xmlns": LAD})
    parts = insert(graph, "Parts")
    uids = count(21)
    index = {}
    for part in plan["elements"]:
        key = part["id"]
        require(key and key not in index, f"Missing or duplicate element ID: {key}")
        uid = str(next(uids))
        index[key] = (uid, "operand" in part)
        require(sum(field in part for field in ("operand", "instruction", "call")) == 1, f"Invalid element {key}")
        if "operand" in part:
            access = emit_tree(parts, part["operand"], EXPRESSION_CHILDREN, EXPRESSION_FIELDS, uids)
            require(access.tag == "Access", f"Expected a variable or constant at {key}")
            access.set("UId", uid)
        elif "call" in part:
            block = insert(parts, "Call", {"UId": uid})
            insert(block, "CallInfo", {"Name": part["call"], "BlockType": part["blockType"]})
        else:
            props = {"Name": part["instruction"], "UId": uid}
            if "version" in part:
                props["Version"] = part["version"]
            if "disabledENO" in part:
                props["DisabledENO"] = part["disabledENO"]
            instruction = insert(parts, "Part", props)
            for setting in part.get("settings", []):
                if "instance" in setting:
                    db = setting["instance"]
                    instance = insert(instruction, "Instance", {"Scope": db["scope"], "UId": str(next(uids))})
                    for component in db["components"]:
                        emit_tree(instance, component, EXPRESSION_CHILDREN, EXPRESSION_FIELDS, uids)
                elif "template" in setting:
                    insert(instruction, "TemplateValue", {"Name": setting["template"], "Type": setting["type"]},
                           setting["value"])
                elif "negatePin" in setting:
                    insert(instruction, "Negated", {"Name": setting["negatePin"]})
                elif "automaticTypePin" in setting:
                    insert(instruction, "AutomaticTyped", {"Name": setting["automaticTypePin"]})
                else:
                    raise ValueError(f"Unsupported option in {key}")
    wires = insert(graph, "Wires")
    occupied_pins = set()
    referenced_elements = set()
    for terminals in plan["connections"]:
        require(len(terminals) >= 2, "A wire must connect at least two endpoints")
        wire = insert(wires, "Wire", {"UId": str(next(uids))})
        for end in terminals:
            keys = set(end)
            if keys == {"rail"} and end["rail"] is True:
                insert(wire, "Powerrail")
            elif keys == {"unconnected"} and end["unconnected"] is True:
                insert(wire, "OpenCon", {"UId": str(next(uids))})
            elif keys == {"operand"}:
                key = end["operand"]
                require(key in index and index[key][1], f"Unknown operand {key}")
                referenced_elements.add(key)
                insert(wire, "IdentCon", {"UId": index[key][0]})
            elif keys == {"element", "pin"}:
                key, pin = end["element"], end["pin"]
                require(key in index and not index[key][1] and pin, f"Invalid pin {key}.{pin}")
                require((key, pin) not in occupied_pins, f"Pin connected twice: {key}.{pin}")
                occupied_pins.add((key, pin))
                referenced_elements.add(key)
                insert(wire, "NameCon", {"UId": index[key][0], "Name": pin})
            else:
                raise ValueError(f"Invalid wire endpoint {end}")
    require(set(index) == referenced_elements, f"Unwired ladder elements: {set(index) - referenced_elements}")


def read_scl(network):
    require(network.tag == f"{{{SCL}}}StructuredText", "Unsupported SCL namespace")
    tokens = []
    for item in network:
        kind = local(item.tag)
        if kind == "Token":
            tokens.append({"token": item.attrib["Text"]})
        elif kind in {"Blank", "NewLine"}:
            tokens.append({"spaces" if kind == "Blank" else "newlines": int(item.attrib["Num"])})
        elif kind == "LineComment":
            require(len(item) == 1 and local(item[0].tag) == "Text", "Unsupported SCL comment")
            tokens.append({"comment": scalar(item[0]), "inserted": item.attrib["Inserted"],
                           "noClosingBracket": item.attrib["NoClosingBracket"]})
        elif kind == "Access":
            tokens.append({"operand": read_tree(item, EXPRESSION_CHILDREN, EXPRESSION_FIELDS)})
        else:
            raise ValueError(f"Unsupported SCL token {kind}")
    return tokens


def write_scl(source, tokens):
    text = insert(source, "StructuredText", {"xmlns": SCL})
    uids = count(21)
    for token in tokens:
        if "operand" in token:
            emit_tree(text, token["operand"], EXPRESSION_CHILDREN, EXPRESSION_FIELDS, uids)
            continue
        uid = {"UId": str(next(uids))}
        if "token" in token:
            insert(text, "Token", {"Text": token["token"], **uid})
        elif "spaces" in token or "newlines" in token:
            space = "spaces" in token
            count_value = token["spaces" if space else "newlines"]
            require(isinstance(count_value, int) and count_value > 0, "Invalid SCL whitespace count")
            insert(text, "Blank" if space else "NewLine", {"Num": str(count_value), **uid})
        elif "comment" in token:
            comment = insert(text, "LineComment", {"Inserted": token["inserted"],
                "NoClosingBracket": token["noClosingBracket"], **uid})
            insert(comment, "Text", {"UId": str(next(uids))}, token["comment"])
        else:
            raise ValueError(f"Unsupported SCL entry {token}")


def read_network(node):
    check_object_list(node, {"MultilingualText"})
    attrs = node.find("AttributeList")
    source = attrs.find("NetworkSource")
    language = attrs.findtext("ProgrammingLanguage")
    require(len(source) <= 1 and language in {"LAD", "SCL"}, f"Unsupported network source for {language}")
    return {"language": language, "labels": read_labels(node),
            "logic": None if len(source) == 0 else
                read_graph(source[0]) if language == "LAD" else read_scl(source[0])}


def read_object(path):
    root = ET.parse(path).getroot()
    candidates = [n for n in root if n.tag not in {"Engineering", "DocumentInfo"}]
    require(root.tag == "Document" and len(candidates) == 1 and candidates[0].tag in OBJECT_TYPES,
            f"Expected one supported PLC software object at {path}")
    node = candidates[0]
    model = {"objectType": OBJECT_TYPES[node.tag], "properties": read_properties(node)}
    if node.tag == "SW.Tags.PlcTagTable":
        check_object_list(node, {"SW.Tags.PlcTag"})
        tags = node.findall("./ObjectList/SW.Tags.PlcTag")
        for tag in tags:
            check_object_list(tag, {"MultilingualText"})
        model["variables"] = [{"properties": read_properties(tag), "labels": read_labels(tag)} for tag in tags]
    else:
        check_object_list(node, {"MultilingualText", "SW.Blocks.CompileUnit"})
        model["labels"] = read_labels(node)
        model["networks"] = [read_network(n) for n in node.findall("./ObjectList/SW.Blocks.CompileUnit")]
    return model


def emit_object(model, target):
    tag = next((key for key, name in OBJECT_TYPES.items() if name == model["objectType"]), None)
    require(tag is not None, f"Invalid PLC object type {model['objectType']}")
    doc = ET.Element("Document")
    insert(doc, "Engineering", {"version": "V21"})
    next_id = count()
    entry = insert(doc, tag, {"ID": format(next(next_id), "X")})
    emit_properties(entry, model["properties"])
    objects = insert(entry, "ObjectList")
    if tag == "SW.Tags.PlcTagTable":
        for variable in model["variables"]:
            item = insert(objects, "SW.Tags.PlcTag", {"ID": format(next(next_id), "X"), "CompositionName": "Tags"})
            emit_properties(item, variable["properties"])
            emit_labels(insert(item, "ObjectList"), variable["labels"], next_id)
    else:
        labels = model["labels"]
        emit_labels(objects, [t for t in labels if t["role"] == "Comment"], next_id)
        for net in model["networks"]:
            unit = insert(objects, "SW.Blocks.CompileUnit",
                          {"ID": format(next(next_id), "X"), "CompositionName": "CompileUnits"})
            attrs = insert(unit, "AttributeList")
            source = insert(attrs, "NetworkSource")
            language = net["language"]
            require(language in {"LAD", "SCL"}, f"Invalid network language {language}")
            if net["logic"] is not None:
                if language == "LAD":
                    write_graph(source, net["logic"])
                else:
                    write_scl(source, net["logic"])
            insert(attrs, "ProgrammingLanguage", value=language)
            emit_labels(insert(unit, "ObjectList"), net["labels"], next_id)
        emit_labels(objects, [t for t in labels if t["role"] != "Comment"], next_id)
    ET.indent(doc)
    ET.ElementTree(doc).write(target, encoding="utf-8", xml_declaration=True)


def analyze(manifest_path, plan_path):
    manifest = json_read(manifest_path)
    plan = {"planVersion": 1, "configuration": {k: v for k, v in manifest.items() if k not in {"software", "reference"}},
            "software": []}
    require(not manifest.get("captureFailures"), "Baseline capture is incomplete")
    for item in manifest["software"]:
        entry = {k: v for k, v in item.items() if k != "asset"}
        if item["asset"]:
            source = (manifest_path.parent / item["asset"]).resolve(strict=True)
            source.relative_to(manifest_path.parent.resolve())
            entry["design"] = read_object(source)
            require(entry["design"]["properties"]["Name"] == entry["name"], "Baseline identity disagrees")
        plan["software"].append(entry)
    with plan_path.open("x", encoding="utf-8") as out:
        json.dump(plan, out, ensure_ascii=False, indent=2)
        out.write("\n")


def describe(model):
    stats = Counter()
    stats["variables"] = len(model.get("variables", []))
    for net in model.get("networks", []):
        if net["logic"] is None:
            stats["empty networks"] += 1
            continue
        stats[net["language"] + " networks"] += 1
        if net["language"] != "LAD":
            continue
        stats["wires"] += len(net["logic"]["connections"])
        for element in net["logic"]["elements"]:
            if "operand" in element:
                stats["variable/constant occurrences"] += 1
            elif "call" in element:
                stats["block calls"] += 1
            else:
                name = element["instruction"]
                if name == "Contact":
                    closed = any(s.get("negatePin") == "operand" for s in element["settings"])
                    name = "Normally closed contact" if closed else "Normally open contact"
                stats[name] += 1
    return dict(stats)


def normalized_element_ids(design):
    result = deepcopy(design)
    for net in result.get("networks", []):
        if net["language"] != "LAD" or net["logic"] is None:
            continue
        graph = net["logic"]
        names = {part["id"]: f"e{index}" for index, part in enumerate(graph["elements"], 1)}
        for part in graph["elements"]:
            part["id"] = names[part["id"]]
        for endpoints in graph["connections"]:
            for end in endpoints:
                for field in ("element", "operand"):
                    if field in end:
                        end[field] = names[end[field]]
    return result


def generate(plan_path, output):
    plan = json_read(plan_path)
    require(plan["planVersion"] == 1, "Unsupported standalone plan version")
    output.mkdir(parents=True, exist_ok=False)
    docs = output / "generated"
    docs.mkdir()
    manifest = {**plan["configuration"], "reference": "", "software": []}
    assets = []
    for index, item in enumerate(plan["software"]):
        entry = {k: v for k, v in item.items() if k != "design"}
        entry["asset"] = ""
        if "design" in item:
            design = item["design"]
            require(design["properties"]["Name"] == entry["name"], "Plan object identity disagrees")
            path = docs / f"{index:03d}.xml"
            emit_object(design, path)
            require(read_object(path) == normalized_element_ids(design),
                    f"Generated object does not match plan: {entry['name']}")
            entry["asset"] = path.relative_to(output).as_posix()
            assets.append({"name": entry["name"], "asset": entry["asset"], **describe(design)})
        manifest["software"].append(entry)
    json_write(output / "rebuild.json", manifest)
    json_write(output / "generation.json", {"materialization": "fresh documents from standalone plan", "objects": assets})


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("command", choices=["analyze", "generate"])
    cli.add_argument("input", type=Path)
    cli.add_argument("output", type=Path)
    args = cli.parse_args()
    (analyze if args.command == "analyze" else generate)(args.input, args.output)


if __name__ == "__main__":
    main()
