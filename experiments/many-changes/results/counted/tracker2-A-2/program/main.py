"""Reads one JSON command per line and writes one JSON answer per line."""

import json
import sys

from tracker import Tracker


def serve(lines, out):
    """Answer each command before the next line is read."""
    tracker = Tracker()
    for line in lines:
        answer = tracker.handle(json.loads(line))
        out.write(json.dumps(answer) + "\n")
        out.flush()


if __name__ == "__main__":
    serve(sys.stdin, sys.stdout)
