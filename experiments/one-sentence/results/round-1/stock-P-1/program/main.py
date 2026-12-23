"""Answer one JSON request per line of standard input."""

import json
import sys

from commands import answer
from stock import Stock


def parse_whole(text):
    """Read a JSON whole number, however long it is."""
    try:
        return int(text)
    except ValueError:
        # int() refuses thousands of digits. As a float it is no valid amount.
        return float(text)


def serve(lines, output):
    stock = Stock()
    for line in lines:
        reply = answer(stock, json.loads(line, parse_int=parse_whole))
        output.write(json.dumps(reply) + "\n")
        output.flush()


if __name__ == "__main__":
    # Bytes, so that json decodes UTF-8 whatever the locale says.
    serve(sys.stdin.buffer, sys.stdout)
