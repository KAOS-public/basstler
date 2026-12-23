"""Reads one JSON command per line and answers each with one JSON line."""

import json
import sys

from commands import answer
from journal import Journal


def serve(lines, output):
    # Amounts have no upper limit; Python otherwise refuses very long integers.
    sys.set_int_max_str_digits(0)
    journal = Journal()
    for line in lines:
        reply = answer(journal, json.loads(line))
        output.write(json.dumps(reply) + "\n")
        output.flush()


if __name__ == "__main__":
    serve(sys.stdin.buffer, sys.stdout)
