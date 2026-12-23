"""Reads one JSON request per line and writes one JSON answer per line."""

import json
import sys

from commands import answer
from stock import Stock


def to_number(digits):
    """Return the number written by the digits of a JSON integer."""
    try:
        return int(digits)
    except ValueError:
        # Python refuses to make an int of thousands of digits. As a float it
        # is still a number, and no amount.
        return float(digits)


def parse(line):
    """Return the request on the line, or None if the line is not JSON."""
    try:
        return json.loads(line, parse_int=to_number)
    except ValueError:
        return None


def serve(lines, output):
    stock = Stock()
    for line in lines:
        reply = answer(stock, parse(line))
        print(json.dumps(reply), file=output, flush=True)


if __name__ == "__main__":
    # Bytes, so that JSON is read as UTF-8 whatever the locale is.
    serve(sys.stdin.buffer, sys.stdout)
