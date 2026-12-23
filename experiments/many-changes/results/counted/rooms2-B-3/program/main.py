"""Read one JSON command per line and answer each before reading the next."""

import json
import sys

from booking_system import BookingSystem


def serve(lines, output):
    system = BookingSystem()
    for line in lines:
        answer = system.answer(json.loads(line))
        print(json.dumps(answer), file=output, flush=True)


if __name__ == "__main__":
    serve(sys.stdin, sys.stdout)
