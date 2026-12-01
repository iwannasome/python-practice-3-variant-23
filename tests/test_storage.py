"""Verify durable queued writes without starting computation."""

import importlib

import pytest

from practice3.schema import ConflictError, MissingError
from practice3.storage import Storage

ZERO = 0


def test_save_task_is_only_persisted(tmp_path):
    """Independent connections observe a queue, not a result."""
    module = importlib.import_module("practice3.storage")
    path = tmp_path / "queue.sqlite3"
    with module.Storage(path) as storage:
        storage.save("member", 1, {"ip": "127.0.0.1"})
        task = storage.save(
            "task",
            23,
            {"member": 1, "input": '{"ean13":"590123412345"}'},
        )
        assert task["completed"] == ZERO
        assert task["launched"] == ZERO
    with module.Storage(path) as reopened:
        assert reopened.read("task", 23) == task
        assert reopened.collect("response", {}) == []
        assert reopened.pending() == [task]


@pytest.mark.parametrize(
    ("entity", "uid", "values", "error"),
    [
        ("member", 1, {}, ConflictError),
        ("task", 2, {"member": 99, "input": "{}"}, MissingError),
        ("task", 2, {"member": 1}, ValueError),
        ("member", -1, {}, ValueError),
        ("member", 2, {"uid": 3}, ValueError),
        ("member", 2, {"other": 3}, ValueError),
        ("member", 2, {"datetime": True}, ValueError),
        ("task", 2, {"member": 1, "input": "{}", "completed": 1}, ValueError),
        ("task", 2, {"member": 1, "input": "{}", "launched": 1}, ValueError),
    ],
)
def test_storage_rejects_invalid_writes(tmp_path, entity, uid, values, error):
    """Invalid writes never add records or hide relational errors."""
    with Storage(tmp_path / "queue.sqlite3") as storage:
        storage.save("member", 1, {})
        with pytest.raises(error):
            storage.save(entity, uid, values)
        assert storage.collect("task", {}) == []
