"""Explicit public input and response validation."""

from typing import Any

from .planning import finite


def check(value: Any, schema: dict[str, Any], path: str = "arguments") -> None:
    kind = schema.get("type")
    expected = {
        "object": dict,
        "array": list,
        "string": str,
        "boolean": bool,
        "number": (int, float),
        "integer": int,
    }.get(kind)
    if expected and (
        not isinstance(value, expected)
        or (kind in ("number", "integer") and isinstance(value, bool))
    ):
        raise ValueError(f"{path} must be {kind}")
    if "enum" in schema and value not in schema["enum"]:
        raise ValueError(f"{path} has an unsupported value")
    if kind == "object":
        missing = set(schema.get("required", [])) - value.keys()
        if missing:
            raise ValueError(f"{path} missing: {sorted(missing)}")
        props = schema.get("properties", {})
        if schema.get("additionalProperties") is False and value.keys() - props.keys():
            raise ValueError(f"{path} has unknown properties")
        for key, item in value.items():
            if key in props:
                check(item, props[key], path + "." + key)
    if kind == "array":
        if not schema.get("minItems", 0) <= len(value) <= schema.get("maxItems", 10000):
            raise ValueError(f"{path} has invalid length")
        for i, item in enumerate(value):
            if "items" in schema:
                check(item, schema["items"], f"{path}[{i}]")
    if kind in ("number", "integer"):
        finite(value, path, schema.get("minimum", -1e15), schema.get("maximum", 1e15))
    if kind == "string" and not schema.get("minLength", 0) <= len(value) <= schema.get(
        "maxLength", 4096
    ):
        raise ValueError(f"{path} has invalid length")
