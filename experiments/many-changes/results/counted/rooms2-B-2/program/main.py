"""Reads one JSON command per line and writes one JSON answer per line."""

import json
import sys

from system import System, answer


def main():
    system = System()
    # Bytes, so that json decodes UTF-8 whatever the locale says.
    for line in sys.stdin.buffer:
        print(json.dumps(answer(system, json.loads(line))), flush=True)


if __name__ == "__main__":
    main()
