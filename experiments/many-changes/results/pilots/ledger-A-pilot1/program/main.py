import json
import sys

from bank import Bank
from commands import answer


def serve(lines, output):
    """Answers each command line before reading the next one."""
    bank = Bank()
    for line in lines:
        reply = answer(bank, json.loads(line))
        output.write(json.dumps(reply) + "\n")
        output.flush()


if __name__ == "__main__":
    serve(sys.stdin, sys.stdout)
