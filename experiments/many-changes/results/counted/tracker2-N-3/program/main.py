"""Read one JSON command per line and answer each before reading the next."""
import json
import sys

from commands import execute
from items import Items


def serve(lines, out):
    items = Items()
    for line in lines:
        if line.strip():
            answer = execute(items, json.loads(line))
            print(json.dumps(answer), file=out, flush=True)


if __name__ == "__main__":
    serve(sys.stdin, sys.stdout)
