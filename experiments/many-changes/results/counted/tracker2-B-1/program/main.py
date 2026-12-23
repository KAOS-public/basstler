"""Entry point: one JSON command per input line, one JSON answer per output line."""
import json
import sys

from tracker import Tracker


def serve(lines, out):
    tracker = Tracker()
    for line in lines:
        answer = tracker.handle(json.loads(line))
        out.write(json.dumps(answer) + "\n")
        out.flush()


if __name__ == "__main__":
    serve(sys.stdin, sys.stdout)
