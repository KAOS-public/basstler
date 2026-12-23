"""Reads one JSON command per line and writes one JSON answer per line."""

import json
import sys

from bank import Bank
from commands import answer


def serve(lines, output):
    bank = Bank()
    for line in lines:
        reply = answer(bank, json.loads(line))
        print(json.dumps(reply), file=output, flush=True)


if __name__ == "__main__":
    serve(sys.stdin, sys.stdout)
