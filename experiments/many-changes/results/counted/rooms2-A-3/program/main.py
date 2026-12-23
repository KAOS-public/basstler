"""Room booking program: one JSON command per input line, one answer per line."""
import json
import sys

from commands import answer
from store import Store


def main():
    sys.stdin.reconfigure(encoding="utf-8")
    store = Store()
    for line in sys.stdin:
        print(json.dumps(answer(store, json.loads(line))), flush=True)


if __name__ == "__main__":
    main()
