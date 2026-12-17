from ingestion.checkpoint import (
    is_completed,
    load_checkpoint,
    mark_completed,
    save_checkpoint,
)


def test_load_checkpoint_when_file_does_not_exist(tmp_path):
    path = tmp_path / "checkpoint.json"

    result = load_checkpoint(path)

    assert result == {}


def test_save_and_load_checkpoint(tmp_path):
    path = tmp_path / "checkpoint.json"

    data = {
        "50:openaq:2026-01-01:2026-01-31": {
            "status": "completed",
            "records": 100,
        }
    }

    save_checkpoint(path, data)
    result = load_checkpoint(path)

    assert result == data


def test_mark_completed():
    checkpoint = {}
    key = "50:openaq:2026-01-01:2026-01-31"
    metadata = {"records": 100}

    mark_completed(checkpoint, key, metadata)

    assert checkpoint[key]["status"] == "completed"
    assert checkpoint[key]["records"] == 100


def test_is_completed():
    checkpoint = {
        "task-1": {"status": "completed"},
        "task-2": {"status": "in_progress"},
    }

    assert is_completed(checkpoint, "task-1") is True
    assert is_completed(checkpoint, "task-2") is False
    assert is_completed(checkpoint, "missing-task") is False