"""Bound incomplete HTTP requests so signals can stop the server."""

import socket
import threading
import time

from test_api import running_server

from practice3.model import Model
from practice3.server import make_server

EXPECTED_TIMEOUT = 1
SHUTDOWN_TIMEOUT = 3


def test_accepted_connection_has_a_finite_timeout():
    """Apply the timeout to the accepted socket."""
    server = make_server(Model(None), port=0)
    accepted = []
    thread = threading.Thread(
        target=lambda: accepted.append(server.get_request()[0])
    )
    thread.start()
    client = socket.create_connection(
        ("127.0.0.1", server.server_port), timeout=1
    )
    try:
        thread.join(timeout=3)
        assert accepted
        assert accepted[0].gettimeout() == EXPECTED_TIMEOUT
    finally:
        client.close()
        for connection in accepted:
            connection.close()
        server.server_close()


def test_incomplete_request_does_not_block_shutdown(tmp_path):
    """Stop the server and worker despite an incomplete header."""
    with running_server(tmp_path, worker=True) as (port, process):
        client = socket.create_connection(("127.0.0.1", port), timeout=1)
        try:
            client.sendall(
                b"GET /api/read/member?uid=1 HTTP/1.1\r\nHost: localhost\r\n"
            )
            time.sleep(0.3)
            process.terminate()
            process.wait(timeout=SHUTDOWN_TIMEOUT)
        finally:
            client.close()
    log = (tmp_path / "server.log").read_text(encoding="utf-8")
    assert "event=worker_stop" in log
    assert "event=server_stop" in log
