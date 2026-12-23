import json
import sys

from bank import Bank
from protocol import answer


def serve(lines, output):
    """Answers each line before reading the next one."""
    bank = Bank()
    for line in lines:
        output.write(json.dumps(answer(bank, json.loads(line))) + "\n")
        output.flush()


if __name__ == "__main__":
    # Bytes, so that json reads UTF-8 names whatever the locale says.
    serve(sys.stdin.buffer, sys.stdout)
