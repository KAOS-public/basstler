"""Books rooms: one JSON command per input line, one JSON answer per line."""

import json
import sys

from booker.desk import Desk


def main():
    desk = Desk()
    for line in sys.stdin:
        print(json.dumps(desk.answer(json.loads(line))), flush=True)


if __name__ == "__main__":
    main()
