import math

import pytest

from powerfactory_bridge.contracts import TOOLS, validate_call
from powerfactory_bridge.errors import BridgeError


@pytest.mark.parametrize(
    "name,arguments",
    [
        ("pf_health", {"unexpected": True}),
        ("pf_list_objects", {"class_name": "*.ElmTerm"}),
        ("pf_list_objects", {"class_name": "ElmTerm", "limit": True}),
        ("pf_list_objects", {"class_name": "ElmTerm", "limit": 1001}),
        ("pf_create_demo", {"name": "Test", "confirm": False}),
        ("pf_create_demo", {"name": "Test/Unsafe", "confirm": True}),
        ("pf_bess_case", {"name": "Test", "active_power_mw": math.nan, "confirm": True}),
        ("pf_get_attributes", {"object_path": "x", "attributes": []}),
        ("pf_set_attributes", {"object_path": "x", "attributes": {}, "confirm": True}),
        (
            "pf_set_attributes",
            {"object_path": "x", "attributes": {"plini": math.nan}, "confirm": True},
        ),
        ("unknown", {}),
    ],
)
def test_invalid_inputs_are_rejected(name, arguments):
    with pytest.raises(BridgeError):
        validate_call(name, arguments)


def test_all_tool_schemas_are_valid_json_schema():
    from jsonschema import Draft202012Validator

    for tool in TOOLS.values():
        Draft202012Validator.check_schema(tool.schema)
