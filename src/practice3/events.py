"""Small stdout event log shared by server and worker processes."""

import os
import time


def emit(event, task="-", **fields):
    """Flush an event with time, OS process and task identifiers."""
    details = " ".join(f"{key}={value}" for key, value in fields.items())
    print(
        f"time={time.time():.6f} pid={os.getpid()} "
        f"event={event} task={task} {details}",
        flush=True,
    )
