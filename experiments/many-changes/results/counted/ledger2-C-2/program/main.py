"""Read one command per line and write its answer before reading the next."""

import json
import sys

from commands import Session, answer


def main():
    sys.stdin.reconfigure(encoding="utf-8")
    session = Session()
    for line in sys.stdin:
        print(json.dumps(answer(session, json.loads(line))), flush=True)


if __name__ == "__main__":
    main()
