import json
from unittest.mock import patch

import pytest

from engiaxis_rs import service


def config(tmp_path):
    return {
        "port": 47765,
        "token": "x" * 44,
        "workspace": str(tmp_path / "work"),
        "runtime_workspace": str(tmp_path / "runtime"),
        "robotstudio_root": str(tmp_path / "ABB"),
        "allow_offline_writes": True,
    }


def test_worker_mutation_replay_is_durable_and_never_recreates(tmp_path):
    args = {"directory": "controllers/new", "name": "NewVC"}
    with (
        patch.object(service, "settings", return_value=config(tmp_path)),
        patch.object(service.assets, "verify"),
        patch.object(
            service, "provision", return_value={"ok": True, "result": {"type": "VC"}}
        ) as worker,
    ):
        first = service.dispatch("rs_controller_create", args, "worker_same_id")
        replay = service.dispatch("rs_controller_create", args, "worker_same_id")
        conflict = service.dispatch(
            "rs_controller_create", {**args, "name": "Other"}, "worker_same_id"
        )
        queried = service.dispatch("rs_request_status", {"request_id": "worker_same_id"})
    assert first == replay == queried
    assert conflict["error"]["code"] == "REQUEST_ID_CONFLICT"
    worker.assert_called_once()
    receipt = json.loads(
        (tmp_path / "work/requests/worker_same_id.json").read_text(encoding="utf-8")
    )
    assert receipt["phase"] == "completed" and "token" not in receipt


@pytest.mark.parametrize("damaged", ["null", "[]", '"wrong"', '{"phase":"completed"}'])
def test_damaged_receipt_never_resubmits_or_crashes(tmp_path, damaged):
    folder = tmp_path / "work/requests"
    folder.mkdir(parents=True)
    (folder / "damaged.json").write_text(damaged, encoding="utf-8")
    with (
        patch.object(service, "settings", return_value=config(tmp_path)),
        patch.object(service.assets, "verify"),
        patch.object(service, "provision") as worker,
    ):
        value = service.dispatch(
            "rs_controller_create", {"directory": "controllers/new", "name": "NewVC"}, "damaged"
        )
    assert value["error"]["code"] == "OUTCOME_UNKNOWN"
    worker.assert_not_called()


def test_unknown_worker_outcome_is_not_retried(tmp_path):
    args = {"directory": "controllers/new", "name": "NewVC"}
    with (
        patch.object(service, "settings", return_value=config(tmp_path)),
        patch.object(service.assets, "verify"),
        patch.object(
            service, "provision", side_effect=service.SubmittedOutcomeUnknown("fixture timeout")
        ) as worker,
    ):
        first = service.dispatch("rs_controller_create", args, "worker_timeout")
        second = service.dispatch("rs_controller_create", args, "worker_timeout")
        query = service.dispatch("rs_request_status", {"request_id": "worker_timeout"})
    assert (
        first["error"]["code"]
        == second["error"]["code"]
        == query["error"]["code"]
        == "OUTCOME_UNKNOWN"
    )
    worker.assert_called_once()
