"""Read one JSON command per line and write its JSON answer before reading the next."""

import json
import sys

from bank import Bank


def serve(source, target):
    bank = Bank()
    for line in iter(source.readline, ""):
        print(json.dumps(bank.answer(json.loads(line))), file=target, flush=True)


if __name__ == "__main__":
    serve(sys.stdin, sys.stdout)
