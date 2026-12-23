"""Books rooms: one JSON command per input line, one JSON answer per output line."""
import json
import sys

from commands import answer
from state import State


def serve(lines, output):
    state = State()
    for line in lines:
        if line.strip():
            print(json.dumps(answer(state, json.loads(line))), file=output, flush=True)


if __name__ == "__main__":
    serve(sys.stdin, sys.stdout)
