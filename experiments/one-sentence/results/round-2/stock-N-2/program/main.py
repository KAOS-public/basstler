"""Answer one JSON request per line of standard input. See README.md."""

import json
import sys

from commands import answer
from shop import Shop


def read_integer(digits):
    """Read a whole number of a request, however long it is."""
    try:
        return int(digits)
    except ValueError:
        # int() refuses thousands of digits. As a float the number is still
        # read, and refused as an amount like any other that is too large.
        return float(digits)


def main():
    shop = Shop()
    for line in sys.stdin.buffer:
        # Flush so that the caller has the answer before sending the next line.
        print(json.dumps(answer(shop, json.loads(line, parse_int=read_integer))), flush=True)


if __name__ == "__main__":
    main()
