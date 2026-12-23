"""Book rooms: one JSON command per input line, one JSON answer per output line."""

import json
import sys

from commands import answer
from hotel import Hotel


def main():
    sys.stdin.reconfigure(encoding="utf-8")
    hotel = Hotel()
    for line in sys.stdin:
        print(json.dumps(answer(hotel, json.loads(line))), flush=True)


if __name__ == "__main__":
    main()
