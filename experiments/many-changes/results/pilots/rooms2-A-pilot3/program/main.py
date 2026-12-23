"""Reads one JSON command per line and writes one JSON answer per line."""

import json
import sys

from booker import Booker


def main():
    booker = Booker()
    for line in sys.stdin:
        print(json.dumps(booker.answer(json.loads(line))), flush=True)


if __name__ == "__main__":
    main()
