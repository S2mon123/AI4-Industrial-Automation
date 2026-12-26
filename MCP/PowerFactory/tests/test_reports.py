import json

import pytest

from powerfactory_bridge.errors import BridgeError
from powerfactory_bridge.reports import compare_native_csv, export_results, run_directory


def test_native_csv_crosscheck_uses_native_column_identity(tmp_path):
    file = tmp_path / "native.csv"
    file.write_text("Result,Line,Bus\nIndex,Power,Voltage\n0,1.200000,0.999450\n", encoding="utf-8")
    columns = [{"path": "line", "attribute": "m:P:bus1"}, {"path": "bus", "attribute": "m:u"}]
    measurements = [
        {"object_path": "bus", "attribute": "m:u", "value": 0.999450011, "unit": "p.u."},
        {"object_path": "line", "attribute": "m:P:bus1", "value": 1.20000001, "unit": "MW"},
    ]
    assert compare_native_csv(file, measurements, columns)["status"] == "PASS"
    measurements[0]["value"] = 1.05
    assert compare_native_csv(file, measurements, columns)["status"] == "FAIL"


def test_csv_malformed_or_missing_results_are_errors(tmp_path):
    file = tmp_path / "bad.csv"
    file.write_text("header\n", encoding="utf-8")
    with pytest.raises(BridgeError):
        compare_native_csv(file, [], [])


def test_report_escapes_model_names_and_preserves_numeric_values(tmp_path):
    run_id = "a" * 32
    snapshot = {
        "run": {"run_id": run_id, "project": "<script>alert(1)</script>"},
        "groups": {
            "ElmTerm": [
                {
                    "object": {"name": "<img onerror=x>", "path": "bus"},
                    "attributes": {"m:u": {"value": 0.9994, "unit": "p.u."}},
                }
            ]
        },
        "truncated": False,
    }
    result = export_results(snapshot, tmp_path)
    page = (tmp_path / run_id / "report.html").read_text(encoding="utf-8")
    assert "<script>" not in page
    assert "<img onerror" not in page
    assert (
        json.loads((tmp_path / run_id / "results.json").read_text(encoding="utf-8"))["groups"]
        == snapshot["groups"]
    )
    assert len(result["files"]) == 4
    with pytest.raises(BridgeError):
        run_directory(tmp_path, "../escape")
