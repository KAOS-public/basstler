"""Books rooms: one JSON command per input line, one JSON answer per output line."""
import json
import sys

from roombook.app import App


def main():
    app = App()
    for line in sys.stdin:
        print(json.dumps(app.handle(json.loads(line))), flush=True)


if __name__ == "__main__":
    main()
