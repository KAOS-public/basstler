"""Books rooms: one JSON command per input line, one JSON answer per line."""

import json
import sys

from commands import answer
from store import Store


def serve(lines, output):
    store = Store()
    for line in lines:
        reply = answer(store, json.loads(line))
        output.write(json.dumps(reply) + "\n")
        output.flush()


if __name__ == "__main__":
    serve(sys.stdin, sys.stdout)
