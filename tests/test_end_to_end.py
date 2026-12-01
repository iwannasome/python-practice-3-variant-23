"""Exercise the full app command and preserved public HTTP contract."""

import os
import re

import pytest
from test_api import request, running_server
from test_worker import wait_completed

from practice3.client import ApiClient, ApiError

OK = 200
BAD_REQUEST = 400
NOT_FOUND = 404
METHOD_NOT_ALLOWED = 405
NOT_ACCEPTABLE = 406
CONFLICT = 409
TWO = 2
ZERO = 0
TASK_UID = 23


def test_server_spawns_distinct_worker_and_cli_processes(tmp_path):
    """The web command propagates N to a real independent executor."""
    with running_server(tmp_path, worker=True, interval="0.2") as session:
        port, process = session
        client = ApiClient(f"http://127.0.0.1:{port}")
        client.save_member(1, {"ip": "127.0.0.1"})
        for uid, value in enumerate(("590123412345", "4006381333931"), 1):
            client.save_task(
                uid,
                {
                    "member": 1,
                    "input": '{"ean13":"' + value + '"}',
                },
            )
        rows = wait_completed(tmp_path / "queue.sqlite3", TWO)
        assert all(row["status"] == "success" for row in rows)
        assert process.pid != os.getpid()
    log = (tmp_path / "server.log").read_text(encoding="utf-8")
    worker = re.search(r"pid=(\d+) event=worker_start .*interval=0.2", log)
    assert worker is not None
    assert int(worker[1]) != process.pid
    children = re.findall(r"event=cli_start .*child_pid=(\d+)", log)
    assert len(set(children)) == TWO
    assert all(
        int(pid) not in {process.pid, int(worker[1])} for pid in children
    )
    assert "event=worker_stop" in log


@pytest.mark.parametrize(
    ("method", "path", "headers", "expected"),
    [
        ("GET", "/api/read/member?uid=1", {}, NOT_ACCEPTABLE),
        (
            "POST",
            "/api/collect/report",
            {"Accept": "text/json"},
            NOT_ACCEPTABLE,
        ),
        ("PATCH", "/api/read/member?uid=1", None, METHOD_NOT_ALLOWED),
        ("GET", "/missing", None, NOT_FOUND),
        ("GET", "/api/read/member?uid=no", None, BAD_REQUEST),
        ("GET", "/api/read/member?uid=1&uid=2", None, BAD_REQUEST),
        ("GET", "/api/read/member?uid=999", None, NOT_FOUND),
        ("POST", "/api/collect/member?unknown=x", None, BAD_REQUEST),
    ],
)
def test_http_rejects_invalid_requests(
    tmp_path, method, path, headers, expected
):
    """Real HTTP failures return their documented JSON status."""
    with running_server(tmp_path) as (port, _process):
        status, payload = request(port, method, path, headers=headers)
    assert status == expected
    assert payload["error"]


def test_all_client_routes_and_duplicate_conflicts(tmp_path):
    """The client retains all nine names and route shapes."""
    with running_server(tmp_path) as (port, _process):
        client = ApiClient(f"http://127.0.0.1:{port}")
        member = client.save_member(1, {"ip": "example"})
        assert client.read_member(1) == member
        assert client.collect_member({"ip": "example"}) == [member]
        task = client.save_task(23, {"member": 1, "input": "{}"})
        assert task["uid"] == TASK_UID
        assert client.read_task(23) == task
        assert client.collect_task(1) == [task]
        assert client.collect_response(23) == []
        assert client.collect_report() == []
        with pytest.raises(ApiError) as caught:
            client.read_response(23)
        assert caught.value.status == NOT_FOUND
        with pytest.raises(ApiError) as caught:
            client.save_task(23, {"member": 1, "input": "{}"})
        assert caught.value.status == CONFLICT
