"""Reads one JSON command per line and writes one JSON answer per line."""
import json
import sys

from tracker import Tracker


def serve(lines, out):
    tracker = Tracker()
    for line in lines:
        out.write(json.dumps(tracker.handle(json.loads(line))) + "\n")
        out.flush()


if __name__ == "__main__":
    serve(sys.stdin, sys.stdout)
