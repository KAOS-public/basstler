"""Reads one JSON command per line and answers each with one JSON line."""

import json
import sys

from tracker import Tracker


def main():
    sys.stdin.reconfigure(encoding="utf-8")
    tracker = Tracker()
    for line in sys.stdin:
        answer = tracker.execute(json.loads(line))
        print(json.dumps(answer), flush=True)


if __name__ == "__main__":
    main()
