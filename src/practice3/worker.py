"""Drain the database queue sequentially in a separate OS process."""

import fcntl
import subprocess
import sys
import time
from contextlib import contextmanager
from pathlib import Path

from practice3.events import emit
from practice3.lifecycle import StopState, install_signals
from practice3.storage import Storage

MILLISECONDS = 1000
SUCCESS = 0
CLI_TIMEOUT = 10


def run_cli(source, uid, timeout=CLI_TIMEOUT):
    """Capture one child process, enforcing a bounded execution time."""
    command = [sys.executable, "-m", "practice3", "compute", str(source)]
    with subprocess.Popen(
        command,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
    ) as process:
        emit("cli_start", uid, child_pid=process.pid)
        try:
            stdout, stderr = process.communicate(timeout=timeout)
        except subprocess.TimeoutExpired:
            process.kill()
            process.communicate()
            emit("cli_timeout", uid, seconds=timeout)
            raise
        emit("cli_exit", uid, returncode=process.returncode)
        return {
            "response": stdout,
            "status": "success" if process.returncode == SUCCESS else "error",
            "failure": stderr,
        }


def compute_result(storage, task):
    """Save file, encoding and subprocess failures as task results."""
    started = time.monotonic()
    uid = task["uid"]
    try:
        directory = storage.path.parent / "inputs"
        directory.mkdir(parents=True, exist_ok=True)
        source = directory / f"{storage.path.name}-task-{uid}.json"
        source.write_text(task["input"], encoding="utf-8")
        emit("input_file", uid, path=source)
        result = run_cli(source, uid)
    except (OSError, UnicodeError, subprocess.TimeoutExpired) as error:
        result = {"response": "", "status": "error", "failure": str(error)}
    result = dict(
        result, duration=int((time.monotonic() - started) * MILLISECONDS)
    )
    if result["status"] == "error":
        emit("task_error", uid, failure=str(result["failure"]).strip())
    return result


def execute(storage, task):
    """Commit launch state, compute, then atomically finalize."""
    uid = task["uid"]
    task = storage.claim(uid)
    emit("task_claimed", uid, launched=task["launched"])
    row = storage.finish(uid, compute_result(storage, task))
    emit("result_committed", uid, response_uid=row["uid"])


@contextmanager
def worker_lock(database):
    """Hold an advisory OS lock for the worker's entire lifetime."""
    path = Path(database).resolve()
    path.parent.mkdir(parents=True, exist_ok=True)
    with Path(f"{path}.worker.lock").open("a", encoding="utf-8") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as error:
            raise RuntimeError("Worker already active for database") from error
        yield


def run_worker(database, interval, shared):
    """Poll all incomplete tasks; sleep only for an empty queue."""
    stop = StopState(shared)
    install_signals(stop)
    emit("worker_start", database=database, interval=interval)
    with worker_lock(database), Storage(database) as storage:
        while not stop.is_set():
            tasks = storage.pending()
            emit("poll", count=len(tasks))
            if not tasks:
                emit("empty_wait", seconds=interval)
                stop.wait(interval)
                continue
            for task in tasks:
                if stop.is_set():
                    break
                execute(storage, task)
    emit("worker_stop")
