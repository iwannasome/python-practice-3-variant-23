"""Exercise the background worker through real OS processes."""

import os
import subprocess
import sys
import time
from contextlib import contextmanager

import pytest

from practice3.storage import Storage

ZERO = 0
DONE = 1
TWO = 2
TIMEOUT = 15
INTERVAL = 0.1


def seed(path, inputs):
    """Persist work before starting any worker process."""
    with Storage(path) as storage:
        storage.save("member", 1, {"ip": "127.0.0.1"})
        for uid, payload in enumerate(inputs, start=1):
            storage.save("task", uid, {"member": 1, "input": payload})
        assert storage.collect("response", {}) == []


@contextmanager
def running_worker(path, output, interval=INTERVAL):
    """Start a CLI worker and guarantee bounded cleanup."""
    with output.open("w", encoding="utf-8") as log:
        process = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "practice3",
                "worker",
                "--database",
                str(path),
                "--interval",
                str(interval),
            ],
            stdout=log,
            stderr=subprocess.STDOUT,
        )
        try:
            yield process
        finally:
            process.terminate()
            process.wait(timeout=TIMEOUT)


def wait_completed(path, count):
    """Wait for committed results with a hard failure deadline."""
    deadline = time.monotonic() + TIMEOUT
    while time.monotonic() < deadline:
        with Storage(path) as storage:
            tasks = storage.collect("task", {"completed": DONE})
            if len(tasks) == count:
                return storage.collect("response", {})
        time.sleep(INTERVAL)
    raise AssertionError("Worker failed to commit all results")


def test_worker_executes_two_tasks_sequentially(tmp_path):
    """A worker drains the durable queue with real CLI children."""
    path = tmp_path / "queue.sqlite3"
    output = tmp_path / "worker.log"
    seed(path, ['{"ean13":"590123412345"}', '{"ean13":"4006381333931"}'])
    with running_worker(path, output) as process:
        responses = wait_completed(path, TWO)
        assert process.pid != os.getpid()
        assert [row["task"] for row in responses] == [1, 2]
        assert all(row["status"] == "success" for row in responses)
        assert all("<svg" in row["response"] for row in responses)
    log = output.read_text(encoding="utf-8")
    assert log.index("event=result_committed task=1") < log.index(
        "event=task_claimed task=2"
    )
    assert "event=input_file task=1" in log
    assert "event=cli_exit task=2" in log
    assert "event=empty_wait" in log
    inputs = list(path.parent.glob("inputs/*.json"))
    assert len(inputs) == TWO


def test_worker_records_error_then_continues(tmp_path):
    """A failing CLI creates an error response, not a stuck queue."""
    path = tmp_path / "queue.sqlite3"
    seed(path, ['{"ean13":"bad"}', '{"ean13":"4006381333931"}'])
    with running_worker(path, tmp_path / "worker.log"):
        rows = wait_completed(path, TWO)
    assert rows[0]["status"] == "error"
    assert rows[0]["failure"]
    assert not rows[0]["response"]
    assert rows[1]["status"] == "success"


def wait_log(output, text):
    """Wait for a flushed event without timing-based startup guesses."""
    deadline = time.monotonic() + TIMEOUT
    while time.monotonic() < deadline:
        if output.exists() and text in output.read_text(encoding="utf-8"):
            return
        time.sleep(INTERVAL)
    raise AssertionError(f"Missing event: {text}")


def test_only_one_worker_may_own_database(tmp_path):
    """A second process fails explicitly and never runs a task."""
    path = tmp_path / "queue.sqlite3"
    output = tmp_path / "worker.log"
    seed(path, [])
    with running_worker(path, output):
        wait_log(output, "event=empty_wait")
        result = subprocess.run(
            [
                sys.executable,
                "-m",
                "practice3",
                "worker",
                "--database",
                str(path),
                "--interval",
                "0.1",
            ],
            capture_output=True,
            text=True,
            timeout=3,
        )
        assert result.returncode != ZERO
        assert "Worker already active" in result.stdout


@pytest.mark.parametrize("interval", ["0", "-1", "nan", "inf"])
def test_worker_rejects_invalid_interval(tmp_path, interval):
    """Polling requires a finite strictly positive CLI interval."""
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "practice3",
            "worker",
            "--database",
            str(tmp_path / "queue.db"),
            "--interval",
            interval,
        ],
        capture_output=True,
        text=True,
        timeout=2,
    )
    assert result.returncode != ZERO
    assert "finite positive" in result.stderr
