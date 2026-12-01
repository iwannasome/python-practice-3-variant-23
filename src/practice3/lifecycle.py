"""Keep signal handlers free of synchronization locks."""

import signal
import time
from functools import partial

CHECK_SECONDS = 0.1


class StopState:
    """Combine a local signal flag with the parent's shared event."""

    def __init__(self, shared):
        """Receive the shared event; never set it inside signals."""
        self.shared = shared
        self.requested = False

    def is_set(self):
        """Check either source of shutdown requests."""
        return self.requested or self.shared.is_set()

    def wait(self, seconds):
        """Wait N seconds while checking the local signal flag."""
        deadline = time.monotonic() + seconds
        while not self.is_set():
            remaining = deadline - time.monotonic()
            if remaining <= CHECK_SECONDS:
                self.shared.wait(max(remaining, 0.0))
                break
            self.shared.wait(CHECK_SECONDS)


def request_stop(stop, _signum, _frame):
    """Set only a plain Python flag from a signal handler."""
    stop.requested = True


def install_signals(stop):
    """Handle Ctrl+C and SIGTERM without reentering an Event lock."""
    handler = partial(request_stop, stop)
    for number in (signal.SIGINT, signal.SIGTERM):
        signal.signal(number, handler)
