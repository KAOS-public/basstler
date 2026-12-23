"""Read one JSON command per line and answer each with one JSON line."""

import json
import sys

from tracker import Tracker


def main():
    tracker = Tracker()
    for line in sys.stdin:
        print(json.dumps(tracker.answer(json.loads(line))), flush=True)


if __name__ == "__main__":
    main()
