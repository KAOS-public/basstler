"""Read one JSON command per line and answer each before reading the next."""

import json
import sys

from bank import Bank


def run(lines, output):
    bank = Bank()
    for line in lines:
        answer = bank.handle(json.loads(line))
        output.write(json.dumps(answer) + "\n")
        output.flush()


if __name__ == "__main__":
    run(sys.stdin, sys.stdout)
