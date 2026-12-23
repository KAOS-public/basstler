"""Room booking: one JSON command per input line, one JSON answer per output line."""

import json
import sys

from commands import answer
from store import Store


def main():
    store = Store()
    for line in sys.stdin.buffer:
        print(json.dumps(answer(store, json.loads(line))), flush=True)


if __name__ == "__main__":
    main()
