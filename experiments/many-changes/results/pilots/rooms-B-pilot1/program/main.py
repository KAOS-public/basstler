"""Room booking: one JSON command per input line, one JSON answer per line."""
import json
import sys

from booking.commands import answer
from booking.rooms import Building


def serve(lines, out):
    building = Building()
    for line in lines:
        if not line.strip():
            continue
        out.write(json.dumps(answer(building, json.loads(line))) + "\n")
        out.flush()


if __name__ == "__main__":
    serve(sys.stdin, sys.stdout)
