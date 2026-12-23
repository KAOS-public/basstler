"""Answer the JSON commands on standard input, one line each."""
import json
import sys

from tracker import Tracker


def main():
    tracker = Tracker()
    for line in sys.stdin.buffer:
        print(json.dumps(tracker.answer(json.loads(line))), flush=True)


if __name__ == "__main__":
    main()
