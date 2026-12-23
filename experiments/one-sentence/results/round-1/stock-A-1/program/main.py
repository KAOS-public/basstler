"""Reads one JSON request per line and answers each before reading the next."""

import json
import sys

from commands import answer
from shop import Shop


def main():
    shop = Shop()
    for line in sys.stdin:
        print(json.dumps(answer(shop, line)), flush=True)


if __name__ == "__main__":
    main()
