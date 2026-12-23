"""Room booking: one JSON command per input line, one JSON answer per line."""
import json
import sys

from commands import answer
from store import Store


def serve(lines, output):
    store = Store()
    for line in lines:
        if not line.strip():
            continue
        output.write(json.dumps(answer(store, json.loads(line))) + "\n")
        output.flush()


if __name__ == "__main__":
    sys.stdin.reconfigure(encoding="utf-8")
    serve(sys.stdin, sys.stdout)
