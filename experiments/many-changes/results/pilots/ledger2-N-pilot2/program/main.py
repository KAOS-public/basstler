"""Reads one JSON command per line and writes one JSON answer per line."""

import json
import sys

from session import Session


def serve(lines, output):
    session = Session()
    for line in lines:
        reply = session.answer(json.loads(line))
        # Flush so the answer is out before the next line is read.
        print(json.dumps(reply), file=output, flush=True)


if __name__ == "__main__":
    serve(sys.stdin, sys.stdout)
