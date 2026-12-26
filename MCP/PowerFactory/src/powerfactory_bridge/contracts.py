"""One parameter contract for both MCP and CLI entry points."""

import json
import math
import re
from dataclasses import dataclass

from .errors import BridgeError


def string(description="", **kwargs):
    return {
        "type": "string",
        "minLength": 1,
        "maxLength": 1024,
        "description": description,
        **kwargs,
    }


def obj(properties, required=()):
    return {
        "type": "object",
        "properties": properties,
        "required": list(required),
        "additionalProperties": False,
    }


CONFIRM = {
    "type": "boolean",
    "const": True,
    "description": "Explicit authorization for this offline operation",
}
PATH = string("Exact object path returned by this session")
NAME = string("Object name without path separators", maxLength=100, pattern=r"^[^\\/\x00-\x1f]+$")
LIMIT = {"type": "integer", "minimum": 1, "maximum": 1000}
ATTRS = {
    "type": "object",
    "minProperties": 1,
    "maxProperties": 64,
    "description": 'Input attribute values. Use {"ref": "object_path"} for references',
}


@dataclass(frozen=True)
class Tool:
    description: str
    schema: dict
    read_only: bool = True


TOOLS = {
    "pf_export_diagram": Tool(
        "Export an offline project's native single-line diagram to SVG through IntGrfnet.Show and ComWr.ExportGraphicTab. Native renderer availability is checked. No screen automation or chart substitution is used.",
        obj(
            {"diagram_path": PATH, "run_id": string(), "confirm": CONFIRM},
            ["diagram_path", "confirm"],
        ),
        False,
    ),
    "pf_prepare_load_flow": Tool(
        "Create or configure the active offline study case's ComLdf for balanced AC load flow. This is an explicit write operation.",
        obj({"confirm": CONFIRM}, ["confirm"]),
        False,
    ),
    "pf_import_project": Tool(
        "Import an explicitly selected PFD through native ComPfdimport into a new empty folder in the authorized offline workspace. The original file is preserved and hashed.",
        obj(
            {
                "file_path": string("Path of the authorized PFD source file"),
                "folder_name": NAME,
                "confirm": CONFIRM,
            },
            ["file_path", "folder_name", "confirm"],
        ),
        False,
    ),
    "pf_health": Tool(
        "Discover installation and interpreter without loading PowerFactory or consuming a licence.",
        obj({}),
    ),
    "pf_connect": Tool(
        "Start one owned native API engine. Default database mode is read-only. Does not attach to an existing GUI.",
        obj({}),
    ),
    "pf_disconnect": Tool(
        "Close this bridge's worker. Unflushed native changes may already exist in the sandbox database.",
        obj({}),
    ),
    "pf_context": Tool(
        "Read session identity, active project, study case, licence capabilities, and result freshness.",
        obj({}),
    ),
    "pf_list_projects": Tool(
        "List projects visible to the current PowerFactory user.", obj({"limit": LIMIT})
    ),
    "pf_activate_project": Tool(
        "Select one exact project name or full path in this session.",
        obj({"project": PATH}, ["project"]),
        False,
    ),
    "pf_list_study_cases": Tool(
        "List study cases inside the active project.", obj({"limit": LIMIT})
    ),
    "pf_activate_study_case": Tool(
        "Select an exact study case name or full path inside the active project.",
        obj({"study_case": PATH}, ["study_case"]),
        False,
    ),
    "pf_list_objects": Tool(
        "Query project objects by documented class. Returns exact paths and object references.",
        obj(
            {
                "class_name": string(pattern=r"^[A-Za-z][A-Za-z0-9]{1,40}$"),
                "limit": LIMIT,
                "calculation_relevant": {"type": "boolean"},
            },
            ["class_name"],
        ),
    ),
    "pf_list_types": Tool(
        "Query equipment types in the project or vendor library. Only observed references may be inspected outside the active project.",
        obj(
            {
                "class_name": string(
                    enum=["TypLne", "TypTr2", "TypTr3", "TypSym", "TypLod", "TypPvpanel"]
                ),
                "scope": string(enum=["project", "vendor"]),
                "limit": LIMIT,
            },
            ["class_name"],
        ),
    ),
    "pf_get_attributes": Tool(
        "Read named attributes with native units, type, description, and reference paths. Result attributes require a current bridge run.",
        obj(
            {
                "object_path": PATH,
                "attributes": {
                    "type": "array",
                    "items": string(maxLength=100),
                    "minItems": 1,
                    "maxItems": 64,
                },
            },
            ["object_path", "attributes"],
        ),
    ),
    "pf_topology": Tool(
        "Read terminal and equipment connectivity using native cubicle references.",
        obj({"limit": LIMIT}),
    ),
    "pf_list_diagrams": Tool(
        "List native single-line diagram containers and their graphic object references.",
        obj({"limit": LIMIT}),
    ),
    "pf_create_diagram": Tool(
        "Create a native IntGrfnet container in the offline project's diagram folder. Full automatic layout is not implemented.",
        obj({"name": NAME, "confirm": CONFIRM}, ["name", "confirm"]),
        False,
    ),
    "pf_run_load_flow": Tool(
        "Run the native ComLdf command. Only a zero return code plus IsLdfValid permits result extraction. No automatic replay.",
        obj({}),
        False,
    ),
    "pf_read_results": Tool(
        "Read terminal voltages and line flows from the exact successful run_id, with native units and sign convention.",
        obj({"run_id": string(), "limit": LIMIT}, ["run_id"]),
    ),
    "pf_export_results": Tool(
        "Export a successful run to local JSON, CSV, HTML, and SVG under artifact_root. SVG is a connector chart.",
        obj({"run_id": string()}, ["run_id"]),
        False,
    ),
    "pf_create_demo": Tool(
        "Create a synthetic two-bus 20 kV network in an explicitly initialized offline workspace. No real equipment ratings are asserted.",
        obj({"name": NAME, "confirm": CONFIRM}, ["name", "confirm"]),
        False,
    ),
    "pf_copy_project": Tool(
        "Copy an existing sandbox project to a new name in the same isolated workspace.",
        obj(
            {"source_project": PATH, "name": NAME, "confirm": CONFIRM},
            ["source_project", "name", "confirm"],
        ),
        False,
    ),
    "pf_project_folders": Tool(
        "Read standard project folders without creating missing folders.", obj({})
    ),
    "pf_create_object": Tool(
        "Create one allowlisted offline model object and validate named attributes through the native API. Not an arbitrary command executor.",
        obj(
            {
                "parent_path": PATH,
                "class_name": string(),
                "name": NAME,
                "attributes": ATTRS,
                "confirm": CONFIRM,
            },
            ["parent_path", "class_name", "name", "confirm"],
        ),
        False,
    ),
    "pf_set_attributes": Tool(
        "Edit input attributes of one allowlisted model object in a marked offline project. Attempts restoration on an attribute failure.",
        obj(
            {"object_path": PATH, "attributes": ATTRS, "confirm": CONFIRM},
            ["object_path", "attributes", "confirm"],
        ),
        False,
    ),
    "pf_save_project": Tool(
        "Flush sandbox changes with WriteChangesToDb and read back the active project. Persistence requires separate reopen verification.",
        obj({"confirm": CONFIRM}, ["confirm"]),
        False,
    ),
    "pf_native_report": Tool(
        "Record the current native load-flow snapshot in ElmRes and export it with ComRes. Requires offline write authorization.",
        obj({"run_id": string(), "confirm": CONFIRM}, ["run_id", "confirm"]),
        False,
    ),
    "pf_bess_case": Tool(
        "Add a synthetic ElmGenstat injection for a static battery charge/discharge study. No SOC, controller, or dynamic battery model is implied.",
        obj(
            {
                "name": NAME,
                "active_power_mw": {"type": "number", "minimum": -5, "maximum": 5},
                "reactive_power_mvar": {"type": "number", "minimum": -5, "maximum": 5},
                "confirm": CONFIRM,
            },
            ["name", "active_power_mw", "confirm"],
        ),
        False,
    ),
}


def validate_value(value, schema, path="arguments"):
    kind = schema.get("type")
    matches = {
        "object": isinstance(value, dict),
        "array": isinstance(value, list),
        "string": isinstance(value, str),
        "boolean": type(value) is bool,
        "integer": type(value) is int,
        "number": type(value) in (int, float) and math.isfinite(value),
    }
    if kind and not matches.get(kind, False):
        raise BridgeError("INVALID_ARGUMENT", f"{path} must be {kind}")
    if "const" in schema and value != schema["const"]:
        raise BridgeError("AUTHORIZATION_REQUIRED", f"{path} must be explicitly true")
    if "enum" in schema and value not in schema["enum"]:
        raise BridgeError("INVALID_ARGUMENT", f"{path} is outside the allowed values")
    if kind == "object":
        props = schema.get("properties", {})
        if schema.get("additionalProperties") is False and set(value) - set(props):
            raise BridgeError(
                "INVALID_ARGUMENT", f"Unknown fields in {path}: {sorted(set(value) - set(props))}"
            )
        for required in schema.get("required", []):
            if required not in value:
                raise BridgeError("INVALID_ARGUMENT", f"Missing {path}.{required}")
        if not schema.get("minProperties", 0) <= len(value) <= schema.get("maxProperties", 1000):
            raise BridgeError("INVALID_ARGUMENT", f"Invalid number of fields in {path}")
        for key, field in props.items():
            if key in value:
                validate_value(value[key], field, f"{path}.{key}")
    elif kind == "array":
        if not schema.get("minItems", 0) <= len(value) <= schema.get("maxItems", 1000):
            raise BridgeError("INVALID_ARGUMENT", f"Invalid array length for {path}")
        for i, entry in enumerate(value):
            validate_value(entry, schema.get("items", {}), f"{path}[{i}]")
    elif kind == "string":
        if not schema.get("minLength", 0) <= len(value) <= schema.get("maxLength", 10000):
            raise BridgeError("INVALID_ARGUMENT", f"Invalid string length for {path}")
        if "pattern" in schema and not re.fullmatch(schema["pattern"], value):
            raise BridgeError("INVALID_ARGUMENT", f"Invalid characters in {path}")
    elif kind in ["integer", "number"]:
        if not schema.get("minimum", -math.inf) <= value <= schema.get("maximum", math.inf):
            raise BridgeError("INVALID_ARGUMENT", f"Value outside allowed range for {path}")


def validate_call(name, arguments):
    if name not in TOOLS:
        raise BridgeError("UNKNOWN_TOOL", f"Unknown tool {name}")
    validate_value(arguments, TOOLS[name].schema)
    try:
        encoded = json.dumps(arguments, allow_nan=False)
    except (TypeError, ValueError) as exc:
        raise BridgeError("INVALID_ARGUMENT", "Arguments must contain finite JSON values") from exc
    if len(encoded) > 1_000_000:
        raise BridgeError("REQUEST_TOO_LARGE", "Arguments exceed the worker request limit")
