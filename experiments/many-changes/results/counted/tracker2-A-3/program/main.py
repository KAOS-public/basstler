"""Reads one JSON command per line and answers each with one JSON line."""

import json
import sys

from tracker import Tracker


def serve(lines, output):
    tracker = Tracker()
    for line in lines:
        answer = tracker.handle(json.loads(line))
        output.write(json.dumps(answer) + "\n")
        output.flush()


if __name__ == "__main__":
    serve(sys.stdin.buffer, sys.stdout)
