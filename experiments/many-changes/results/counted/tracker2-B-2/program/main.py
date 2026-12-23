"""Reads one JSON command per line and writes one JSON answer per line."""

import json
import sys

from tracker import Tracker


def main():
    tracker = Tracker()
    for line in sys.stdin:
        answer = tracker.answer(json.loads(line))
        print(json.dumps(answer), flush=True)


if __name__ == "__main__":
    main()
