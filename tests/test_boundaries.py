"""Verify JSON errors at SQLite and Python integer boundaries."""

import sqlite3
import threading

from test_api import request, running_server

from practice3.model import Model
from practice3.server import make_server

BAD_REQUEST = 400
UNAVAILABLE = 503
HUGE_UID = 10**30


def test_oversized_uid_is_a_json_bad_request(tmp_path):
    """An out-of-range SQLite integer must not drop the connection."""
    with running_server(tmp_path) as (port, _process):
        status, body = request(port, "GET", f"/api/read/member?uid={HUGE_UID}")
    assert status == BAD_REQUEST
    assert body["error"]


def test_database_error_is_a_json_response(monkeypatch):
    """SQLite failures use 503 without leaking internal details."""

    def fail(_self, _uid):
        """Simulate a database error at the external I/O boundary."""
        raise sqlite3.OperationalError("sensitive database failure")

    monkeypatch.setattr(Model, "read_member", fail)
    server = make_server(Model(None), port=0)
    thread = threading.Thread(target=server.handle_request)
    thread.start()
    try:
        status, body = request(
            server.server_port, "GET", "/api/read/member?uid=1"
        )
    finally:
        thread.join(timeout=3)
        server.server_close()
    assert status == UNAVAILABLE
    assert body["error"]
    assert "sensitive" not in body["error"]
