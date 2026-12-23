"""Reads one JSON command per line and writes one JSON answer per line."""
import json
import sys

from bank.engine import Engine


def main():
    engine = Engine()
    for line in sys.stdin:
        if line.strip():
            print(json.dumps(engine.handle(json.loads(line))), flush=True)


if __name__ == "__main__":
    main()
