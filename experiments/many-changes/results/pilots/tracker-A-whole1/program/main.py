"""Reads one JSON command per line and answers each before reading the next."""

import json
import sys

from tracker import Tracker


def main():
    tracker = Tracker()
    for line in sys.stdin:
        if line.strip():
            print(json.dumps(tracker.handle(json.loads(line))), flush=True)


if __name__ == "__main__":
    main()
