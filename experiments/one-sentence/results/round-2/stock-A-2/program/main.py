"""Reads one JSON request per line and writes one JSON answer per line."""
import json
import sys

from commands import answer
from store import Store


def parse(line):
    """Return the JSON value of the line, or None if it is not JSON."""
    try:
        return json.loads(line, parse_int=parse_integer)
    except ValueError:
        return None


def parse_integer(digits):
    """Return the value of a JSON number without decimal point or exponent.

    int() refuses thousands of digits. Such a number is read as a float, so
    that the line stays a request and the number is refused as an amount.
    """
    try:
        return int(digits)
    except ValueError:
        return float(digits)


def serve(lines, output):
    store = Store()
    for line in lines:
        output.write(json.dumps(answer(store, parse(line))) + "\n")
        output.flush()


if __name__ == "__main__":
    serve(sys.stdin.buffer, sys.stdout)
