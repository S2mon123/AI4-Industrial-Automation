"""Apply an editable layout plan to a classic WinCC SimaticML screen export."""
import argparse
import json
from pathlib import Path
from xml.dom import Node, minidom

LAYOUT = {
    "Left", "Top", "Width", "Height", "Radius", "BackColor", "ForeColor", "BorderColor",
    "BorderWidth", "BackFillStyle", "FirstGradientColor", "MiddleGradientColor", "SecondGradientColor",
    "FirstGradientOffset", "SecondGradientOffset", "UseFirstGradient", "UseSecondGradient",
    "CornerRadius", "FocusWidth", "HorizontalAlignment", "VerticalAlignment", "Visible",
    "TopMargin", "BottomMargin", "LeftMargin", "RightMargin", "UseDesignColorSchema",
}
CLONABLE = {"Hmi.Screen.Button", "Hmi.Screen.TextField", "Hmi.Screen.Circle", "Hmi.Screen.Rectangle"}


def local(node):
    return node.localName or node.nodeName


def children(parent, name=None):
    return [el for el in parent.childNodes if el.nodeType == Node.ELEMENT_NODE and
            (name is None or local(el) == name)]


def one(parent, name):
    hits = children(parent, name)
    if len(hits) != 1:
        raise ValueError(f"{local(parent)} needs exactly one {name}")
    return hits[0]


def value(node):
    return "".join(child.data for child in node.childNodes if child.nodeType in (Node.TEXT_NODE, Node.CDATA_SECTION_NODE))


def set_value(node, text):
    if children(node):
        raise ValueError(f"Nested XML content cannot be replaced as a scalar: {local(node)}")
    while node.firstChild:
        node.removeChild(node.firstChild)
    node.appendChild(node.ownerDocument.createTextNode(text))


def attr(owner, name, text):
    attrs = one(owner, "AttributeList")
    old = children(attrs, name)
    if old:
        set_value(one(attrs, name), text)
        return
    prefix = f"{attrs.prefix}:" if attrs.prefix else ""
    node = owner.ownerDocument.createElementNS(attrs.namespaceURI, prefix + name)
    set_value(node, text)
    before = next((el for el in children(attrs) if local(el).casefold() > name.casefold()), None)
    attrs.insertBefore(node, before)


def by_name(screen):
    result = {}
    for node in screen.getElementsByTagName("*"):
        if not local(node).startswith("Hmi.Screen.") or not children(node, "AttributeList"):
            continue
        attrs = one(node, "AttributeList")
        names = children(attrs, "ObjectName")
        if names:
            name = value(names[0])
            if name in result:
                raise ValueError(f"Ambiguous HMI object name: {name}")
            result[name] = node
    return result


def text_entry(owner, role, culture, text):
    matches = []
    for label in owner.getElementsByTagName("*"):
        if local(label) != "MultilingualText" or label.getAttribute("CompositionName") != role:
            continue
        for item in label.getElementsByTagName("*"):
            if local(item) != "MultilingualTextItem":
                continue
            attrs = one(item, "AttributeList")
            if value(one(attrs, "Culture")) == culture:
                matches.append(one(attrs, "Text"))
    if len(matches) != 1:
        raise ValueError(f"No unique existing label for {role}/{culture}")
    label = matches[0]
    if not children(label):
        set_value(label, text)
        return
    body = one(label, "body")
    while body.firstChild:
        body.removeChild(body.firstChild)
    paragraph = body.ownerDocument.createElementNS(body.namespaceURI, f"{body.prefix}:p" if body.prefix else "p")
    paragraph.appendChild(body.ownerDocument.createTextNode(text))
    body.appendChild(paragraph)


def edit_font(item, change):
    keys = {"family": "FontFamily", "size": "FontSize", "style": "FontStyle"}
    if not change or set(change) - set(keys):
        raise ValueError("Font changes use family, size or style.")
    fonts = [child for child in item.getElementsByTagName("*") if local(child).endswith(".FontItem")]
    if not fonts:
        raise ValueError("This object has no existing font declaration.")
    for font in fonts:
        for key, setting in change.items():
            if key == "size" and (type(setting) is not int or setting < 1):
                raise ValueError("Font size must be a positive integer.")
            set_value(one(one(font, "AttributeList"), keys[key]), str(setting))


def clone_unbound(document, source, destination, name):
    if local(source) not in CLONABLE:
        raise ValueError(f"Cloning not supported for {local(source)}")
    clone = document.importNode(source, deep=True)
    for el in reversed(list(clone.getElementsByTagName("*"))):
        kind = local(el)
        if kind == "LinkList" or kind.startswith(("Hmi.Event.", "Hmi.Dynamic.")):
            el.parentNode.removeChild(el)
    used = {int(el.getAttribute("ID"), 16) for el in document.getElementsByTagName("*") if el.hasAttribute("ID")}
    uid = max(used, default=-1) + 1
    for item in [clone, *clone.getElementsByTagName("*")]:
        if item.hasAttribute("ID"):
            item.setAttribute("ID", f"{uid:X}")
            uid += 1
    attr(clone, "ObjectName", name)
    destination.appendChild(clone)
    return clone


def screen_root(document, accepted):
    screens = [el for el in document.getElementsByTagName("*") if local(el) in accepted]
    if len(screens) != 1:
        raise ValueError("Expected one compatible classic HMI screen or template export.")
    return screens[0]


def apply(input_path, plan_path, output_path):
    data = json.loads(plan_path.read_text(encoding="utf-8-sig"))
    if data["version"] != 1 or not (data.get("edits") or data.get("screenName") or data.get("detachTemplate")):
        raise ValueError("A version 1 layout plan with changes is required")
    document = minidom.parse(str(input_path))
    screen = screen_root(document, {"Hmi.Screen.Screen"})
    if data.get("screenName"):
        attr(screen, "Name", data["screenName"])
    if "screenNumber" in data:
        number = data["screenNumber"]
        if type(number) is not int or number < 1 or not data.get("screenName"):
            raise ValueError("To create a separate screen, supply a new name and positive screen number.")
        attr(screen, "Number", str(number))
    if data.get("detachTemplate"):
        for links in children(screen, "LinkList"):
            for item in children(links, "Template"):
                links.removeChild(item)
            if not children(links):
                screen.removeChild(links)
    sources = {
        name: by_name(screen_root(minidom.parse(str(plan_path.parent / filename)),
                                  {"Hmi.Screen.Screen", "Hmi.Screen.ScreenTemplate"}))
        for name, filename in data.get("sources", {}).items()
    }
    items = by_name(screen)
    for edit in data.get("edits", []):
        operation = edit.get("op", "update")
        name = edit["object"]
        if operation == "cloneStatic":
            if not name.strip() or name in items:
                raise ValueError(f"Duplicate or empty object name: {name}")
            if "source" in edit:
                donor = sources[edit["source"]][edit["from"]]
                destination = items[edit["anchor"]].parentNode
            else:
                donor = items[edit["from"]]
                destination = donor.parentNode
            items[name] = clone_unbound(document, donor, destination, name)
        item = items[name]
        if operation == "remove":
            item.parentNode.removeChild(item)
            del items[name]
            continue
        if operation not in {"update", "cloneStatic"}:
            raise ValueError(f"Unknown edit: {operation}")
        for key, val in edit.get("properties", {}).items():
            if key not in LAYOUT or (key == "BorderWidth" and local(item) == "Hmi.Screen.Circle"):
                raise ValueError(f"Unsupported layout property {key} for {local(item)}")
            if isinstance(val, bool):
                val = str(val).lower()
            elif isinstance(val, int) or isinstance(val, str):
                val = str(val)
            else:
                raise ValueError("Layout values must be scalar text, integers or booleans")
            attr(item, key, val)
        for entry in edit.get("labels", []):
            text_entry(item, entry["role"], entry["culture"], entry["text"])
        if "font" in edit:
            edit_font(item, edit["font"])
    with output_path.open("xb") as out:
        out.write(document.toxml(encoding="utf-8"))


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    for argument in ("screen", "plan", "output"):
        cli.add_argument(argument, type=Path)
    args = cli.parse_args()
    apply(args.screen, args.plan, args.output)


if __name__ == "__main__":
    main()
