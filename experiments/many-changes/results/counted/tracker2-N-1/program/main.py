"""Reads one JSON command per line and writes one JSON answer per line."""
import json
import sys

from tracker.commands import answer
from tracker.store import Store


def main():
    sys.stdin.reconfigure(encoding="utf-8")
    store = Store()
    for line in sys.stdin:
        print(json.dumps(answer(store, json.loads(line))), flush=True)


if __name__ == "__main__":
    main()
