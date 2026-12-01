"""Check failure containment and short signal-safe idle shutdown."""

import time

from test_worker import running_worker, seed, wait_log

from practice3.storage import Storage
from practice3.worker import execute

DONE = 1
MAX_SHUTDOWN = 3


def test_worker_exits_during_long_idle_wait(tmp_path):
    """SIGTERM must not deadlock by reentering an Event condition."""
    path = tmp_path / "queue.sqlite3"
    output = tmp_path / "worker.log"
    seed(path, [])
    with running_worker(path, output, interval=3600):
        wait_log(output, "event=empty_wait")
        started = time.monotonic()
    assert time.monotonic() - started < MAX_SHUTDOWN
    assert "event=worker_stop" in output.read_text(encoding="utf-8")


def test_unwritable_input_records_error(tmp_path):
    """Input-file errors must become committed task failures."""
    path = tmp_path / "queue.sqlite3"
    seed(path, ['{"ean13":"590123412345"}'])
    (tmp_path / "inputs").write_text("not a directory", encoding="utf-8")
    with Storage(path) as storage:
        execute(storage, storage.read("task", 1))
        assert storage.read("task", 1)["completed"] == DONE
        response = storage.collect("response", {})[0]
        assert response["status"] == "error"
        assert response["failure"]
