"""Reads one JSON command per line and writes one JSON answer per line."""

import json
import sys

from session import Session


def main():
    session = Session()
    for line in sys.stdin:
        print(json.dumps(session.answer(json.loads(line))), flush=True)


if __name__ == "__main__":
    main()
