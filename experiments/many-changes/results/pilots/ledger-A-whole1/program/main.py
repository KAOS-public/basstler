"""Answer one JSON command per input line with one JSON line."""

import json
import sys

from bank.session import Session


def main():
    session = Session()
    for line in sys.stdin:
        if line.strip():
            print(json.dumps(session.execute(json.loads(line))), flush=True)


if __name__ == "__main__":
    main()
