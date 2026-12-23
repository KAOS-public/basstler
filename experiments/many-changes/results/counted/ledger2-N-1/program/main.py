"""Answer one JSON command per input line with one JSON line."""

import json
import sys

from bank import Bank


def serve(lines, output):
    bank = Bank()
    for line in lines:
        answer = bank.handle(json.loads(line))
        # Flush so the caller has the answer before sending the next command.
        print(json.dumps(answer), file=output, flush=True)


if __name__ == "__main__":
    serve(sys.stdin, sys.stdout)
