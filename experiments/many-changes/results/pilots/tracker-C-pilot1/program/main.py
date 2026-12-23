"""Track work items: one JSON command per line in, one JSON answer per line out."""

import json
import sys

from commands import execute
from items import Items


def main():
    sys.stdin.reconfigure(encoding="utf-8")
    items = Items()
    for line in sys.stdin:
        print(json.dumps(execute(items, json.loads(line))), flush=True)


if __name__ == "__main__":
    main()
