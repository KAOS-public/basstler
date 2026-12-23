"""Reads one command per line from standard input and answers each on standard output."""
import json
import sys

from tracker import Tracker


def main():
    tracker = Tracker()
    for line in sys.stdin:
        print(json.dumps(tracker.answer(json.loads(line))), flush=True)


if __name__ == "__main__":
    main()
