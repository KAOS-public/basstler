"""Read one command per line from standard input and answer each on standard output."""

import json
import sys

from commands import answer
from items import Items


def main():
    sys.stdin.reconfigure(encoding="utf-8")
    items = Items()
    for line in sys.stdin:
        print(json.dumps(answer(items, json.loads(line))), flush=True)


if __name__ == "__main__":
    main()
