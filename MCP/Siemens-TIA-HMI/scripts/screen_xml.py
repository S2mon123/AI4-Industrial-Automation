"""Neutral reader for exported classic HMI screen geometry and text."""
from pathlib import Path
from xml.etree import ElementTree as ET


def local_name(tag):
    return tag.split("}")[-1]


def attributes(node):
    values = node.find("{*}AttributeList")
    return {} if values is None else {local_name(v.tag): "".join(v.itertext()) for v in values}


def read_screen(path):
    root = ET.parse(Path(path)).getroot()
    pages = [el for el in root.iter()
             if local_name(el.tag).split(".")[-1] in {"Screen", "ScreenTemplate", "ScreenPopup", "ScreenGlobalElements"}]
    if len(pages) != 1:
        raise ValueError("Expected one exported HMI screen or template.")
    page = pages[0]
    controls = []
    for element in page.iter():
        props = attributes(element)
        identity = props.get("ObjectName")
        if not identity:
            continue
        labels = list(dict.fromkeys(
            "".join(ref.itertext()).strip()
            for ref in element.iter()
            if local_name(ref.tag) == "Text" and "".join(ref.itertext()).strip()
        ))
        controls.append({"name": identity, "kind": local_name(element.tag).split(".")[-1],
                         "properties": props, "text": labels, "xml": ET.tostring(element, encoding="unicode")})
    return attributes(page), controls


def geometry(properties):
    def pick(key):
        try:
            return round(float(properties.get(key, "0")))
        except ValueError:
            return 0
    return tuple(pick(key) for key in ("Left", "Top", "Width", "Height"))
