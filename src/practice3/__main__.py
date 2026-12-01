"""Run the web service, separate worker or file-based EAN-13 CLI."""

import argparse
import json
import math
import multiprocessing
import sys
from pathlib import Path

from practice3.barcode import generate
from practice3.worker import run_worker

ZERO = 0
FAILURE = 2
DEFAULT_PORT = 8026


def positive_interval(value):
    """Require a finite, strictly positive idle polling interval."""
    interval = float(value)
    if not math.isfinite(interval) or interval <= ZERO:
        raise argparse.ArgumentTypeError("Expected finite positive interval")
    return interval


def argument_parser():
    """Describe every public command and the web polling argument N."""
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    compute = commands.add_parser("compute")
    compute.add_argument("input", type=Path)
    for name in ("worker", "server"):
        command = commands.add_parser(name)
        command.add_argument(
            "--database", type=Path, default=Path("data/practice3.sqlite3")
        )
        command.add_argument("--interval", type=positive_interval, default=1)
        if name == "server":
            command.add_argument("--host", default="127.0.0.1")
            command.add_argument("--port", type=int, default=DEFAULT_PORT)
            command.add_argument("--no-worker", action="store_true")
    return parser


def dispatch(args):
    """Keep pure SVG stdout separate from runtime event logging."""
    if args.command == "compute":
        print(generate(json.loads(args.input.read_text(encoding="utf-8"))))
    elif args.command == "worker":
        stop = multiprocessing.get_context("spawn").Event()
        run_worker(args.database, args.interval, stop)
    else:
        from practice3.app import serve

        serve(args)


def main():
    """Return a nonzero code for input or runtime errors."""
    args = argument_parser().parse_args()
    try:
        dispatch(args)
    except (ValueError, OSError, UnicodeError, RuntimeError) as error:
        destination = sys.stderr if args.command == "compute" else sys.stdout
        print(str(error), file=destination, flush=True)
        return FAILURE
    return ZERO


if __name__ == "__main__":
    sys.exit(main())
