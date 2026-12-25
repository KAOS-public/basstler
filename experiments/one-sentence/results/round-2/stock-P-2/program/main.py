"""Reads one JSON request per line and writes one JSON answer per line."""

import json
import sys

from commands import answer
from shop import Shop


def read_whole_number(digits):
    """Read a number written without decimal point or exponent.

    int() refuses thousands of digits. Such a number is beyond every bound, so
    it is read as a float, which no check accepts as an amount.
    """
    try:
        return int(digits)
    except ValueError:
        return float(digits)


def serve(lines, output):
    shop = Shop()
    for line in lines:
        reply = answer(shop, json.loads(line, parse_int=read_whole_number))
        # Flush so that the answer is out before the next request is read.
        print(json.dumps(reply), file=output, flush=True)


if __name__ == "__main__":
    sys.stdin.reconfigure(encoding="utf-8")
    serve(sys.stdin, sys.stdout)
