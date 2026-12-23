"""Read one JSON command per line and write one JSON answer per line."""

import json
import sys

from bank import Bank


def main():
    bank = Bank()
    for line in sys.stdin:
        answer = bank.answer(json.loads(line))
        # Flush so the answer is out before the next command is read.
        print(json.dumps(answer), flush=True)


if __name__ == "__main__":
    main()
