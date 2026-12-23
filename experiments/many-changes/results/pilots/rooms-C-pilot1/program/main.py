"""Book rooms: one JSON command per line on standard input, one JSON answer per line on standard output."""

import json
import sys

from commands import answer
from schedule import Schedule


def main():
    schedule = Schedule()
    for line in sys.stdin:
        print(json.dumps(answer(schedule, json.loads(line))), flush=True)


if __name__ == "__main__":
    main()
