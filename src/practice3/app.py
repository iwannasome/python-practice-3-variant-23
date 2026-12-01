"""Start a web process and one explicitly spawned queue process."""

import multiprocessing

from practice3.events import emit
from practice3.lifecycle import StopState, install_signals
from practice3.model import Model
from practice3.server import make_server
from practice3.storage import Storage
from practice3.worker import run_worker

POLL_SECONDS = 0.1
JOIN_SECONDS = 15
SUCCESS = 0


def close_worker(process, shared):
    """Wait for an accepted computation before closing its parent."""
    shared.set()
    if process is not None:
        process.join(JOIN_SECONDS)
        if process.is_alive():
            process.terminate()
            process.join(JOIN_SECONDS)
        if process.is_alive():
            process.kill()
            process.join()


def serve(args):
    """Bind HTTP first, spawn a worker, then service queued writes."""
    context = multiprocessing.get_context("spawn")
    shared = context.Event()
    stop = StopState(shared)
    install_signals(stop)
    process = None
    with Storage(args.database) as storage:
        server = make_server(Model(storage), args.host, args.port)
        server.timeout = POLL_SECONDS
        try:
            if not args.no_worker:
                process = context.Process(
                    target=run_worker,
                    args=(args.database, args.interval, shared),
                )
                process.start()
            emit("server_ready", port=server.server_port)
            service_loop(server, process, stop)
        finally:
            close_worker(process, shared)
            server.server_close()
            emit("server_stop")


def service_loop(server, process, stop):
    """Notice worker crashes instead of serving an orphaned queue."""
    while not stop.is_set():
        if process is not None and process.exitcode is not None:
            if process.exitcode != SUCCESS:
                raise RuntimeError("Background worker stopped unexpectedly")
            stop.requested = True
        else:
            server.handle_request()
