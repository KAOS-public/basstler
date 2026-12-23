"""Answers each JSON command on standard input with a JSON line on standard output."""

import json
import sys

from tracker import Tracker


def serve(lines, output):
    tracker = Tracker()
    for line in lines:
        answer = tracker.execute(json.loads(line))
        print(json.dumps(answer), file=output, flush=True)


if __name__ == "__main__":
    serve(sys.stdin, sys.stdout)
