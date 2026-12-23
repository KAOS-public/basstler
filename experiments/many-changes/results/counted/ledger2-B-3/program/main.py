"""Read one JSON command per line and answer each before reading the next."""

import json
import sys

from bank import Bank
from commands import execute


def not_json(constant):
    """Python's decoder takes NaN and Infinity, which JSON does not have."""
    raise ValueError(constant)


def decode(line):
    """The request on this line, or None if the line is not JSON."""
    try:
        return json.loads(line, parse_constant=not_json)
    except (ValueError, RecursionError):  # RecursionError: nested too deeply
        return None


def serve(source, sink):
    bank = Bank()
    for line in source:
        sink.write(json.dumps(execute(bank, decode(line))) + "\n")
        sink.flush()


if __name__ == "__main__":
    sys.set_int_max_str_digits(0)  # amounts have no upper limit
    sys.stdin.reconfigure(encoding="utf-8", errors="replace")
    serve(sys.stdin, sys.stdout)
