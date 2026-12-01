"""Exercise the actual HTTP service without a worker."""

import json
import subprocess
import sys
import time
from contextlib import contextmanager
from http.client import HTTPConnection
from urllib.parse import urlencode

import pytest

from practice3.storage import Storage

OK = 200
ZERO = 0
TIMEOUT = 15
HEADERS = {"Accept": "text/json", "Accept-Language": "ru"}


def request(port, method, path, values=None, headers=None):
    """Send query parameters and decode the JSON response."""
    query = urlencode(values or {})
    target = f"{path}?{query}" if query else path
    connection = HTTPConnection("127.0.0.1", port, timeout=3)
    connection.request(
        method, target, headers=HEADERS if headers is None else headers
    )
    response = connection.getresponse()
    result = response.status, json.loads(response.read())
    connection.close()
    return result


def wait_server(output, process):
    """Read the bound ephemeral port from flushed stdout."""
    deadline = time.monotonic() + TIMEOUT
    while time.monotonic() < deadline:
        text = output.read_text(encoding="utf-8")
        for line in text.splitlines():
            if "event=server_ready" in line:
                return int(line.rsplit("port=", 1)[1].split()[0])
        assert process.poll() is None, text
        time.sleep(0.05)
    raise AssertionError("Server did not become ready")


@contextmanager
def running_server(tmp_path, worker=False, interval="0.1"):
    """Run the actual public command with a fresh database."""
    output = tmp_path / "server.log"
    with output.open("w", encoding="utf-8") as log:
        command = [
            sys.executable,
            "-m",
            "practice3",
            "server",
            "--port",
            "0",
            "--database",
            str(tmp_path / "queue.sqlite3"),
            "--interval",
            interval,
        ]
        if not worker:
            command.append("--no-worker")
        process = subprocess.Popen(command, stdout=log, stderr=log)
        try:
            yield wait_server(output, process), process
        finally:
            process.terminate()
            process.wait(timeout=TIMEOUT)


@pytest.fixture
def api(tmp_path):
    """Provide a bound service and the durable database path."""
    with running_server(tmp_path) as (port, _process):
        yield port, tmp_path / "queue.sqlite3"


def test_http_save_only_queues_task(api):
    """PUT commits Task with zero flags and never launches a CLI."""
    port, path = api
    status, member = request(port, "PUT", "/api/save/member/1")
    assert status == OK
    status, task = request(
        port,
        "PUT",
        "/api/save/task/23",
        {
            "member": member["uid"],
            "input": '{"ean13":"590123412345"}',
        },
    )
    assert status == OK
    assert task["completed"] == ZERO
    assert task["launched"] == ZERO
    with Storage(path) as storage:
        assert storage.read("task", 23) == task
        assert storage.collect("response", {}) == []
    assert request(port, "GET", "/api/read/task", {"uid": 23}) == (
        OK,
        task,
    )
