"""Demonstrate HTTP persistence and two real sequential computations."""

import json
from pathlib import Path

from test_api import running_server
from test_worker import running_worker, wait_completed

from practice3.client import ApiClient

COUNT = 2
ZERO = 0


def perform(client, directory):
    """Submit two examples before any executor has been started."""
    client.save_member(1, {"ip": "127.0.0.1", "locale": "ru"})
    queued = []
    for uid in (1, 2):
        content = Path(f"examples/case_{uid}.json").read_text("utf-8")
        queued.append(
            client.save_task(
                uid,
                {
                    "member": 1,
                    "input": content,
                    "tags": f"example-{uid}",
                },
            )
        )
    assert all(row["completed"] == ZERO for row in queued)
    assert all(row["launched"] == ZERO for row in queued)
    assert client.collect_response(1) == []
    assert client.collect_response(2) == []
    (directory / "queued.json").write_text(
        json.dumps(queued, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print("PASS: HTTP saved 2 tasks; no CLI and no Response before worker")


def inspect_results(client, directory):
    """Validate complete EAN-13 captions and save the actual SVGs."""
    expected = ("5901234123457", "4006381333931")
    report = []
    for uid, code in enumerate(expected, start=1):
        task = client.read_task(uid)
        response = client.collect_response(uid)[0]
        assert response["status"] == "success"
        assert code in response["response"]
        target = directory / f"example-{uid}.svg"
        target.write_text(response["response"], encoding="utf-8")
        report.append({"task": task, "response": response})
        print(f"PASS: task={uid} EAN13={code} SVG={target}")
    (directory / "results.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
    )


def main():
    """Use fresh persistent data and real HTTP/worker processes."""
    import tempfile

    base = Path("data/demo").resolve()
    base.mkdir(parents=True, exist_ok=True)
    directory = Path(tempfile.mkdtemp(prefix="run-", dir=base))
    with running_server(directory) as (port, server):
        client = ApiClient(f"http://127.0.0.1:{port}")
        perform(client, directory)
        with running_worker(
            directory / "queue.sqlite3", directory / "worker.log"
        ) as worker:
            wait_completed(directory / "queue.sqlite3", COUNT)
            assert worker.pid != server.pid
            inspect_results(client, directory)
        log = (directory / "worker.log").read_text(encoding="utf-8")
        assert log.index("event=result_committed task=1") < log.index(
            "event=task_claimed task=2"
        )
        print(
            f"PASS: sequential worker pid={worker.pid}, HTTP pid={server.pid}"
        )
    print(f"Evidence: {directory}")


if __name__ == "__main__":
    main()
