"""Entry point: one JSON command per input line, one JSON answer per output line."""

import json
import sys

from booker.app import App


def main(source=sys.stdin, sink=sys.stdout):
    app = App()
    while line := source.readline():
        if line.strip():
            sink.write(json.dumps(app.handle(json.loads(line))) + "\n")
            sink.flush()


if __name__ == "__main__":
    main()
