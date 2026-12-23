"""Answers one JSON command per input line with one JSON line."""

import json
import sys

from accounts import Accounts
from commands import answer


def main():
    accounts = Accounts()
    for line in sys.stdin:
        reply = answer(accounts, json.loads(line))
        print(json.dumps(reply), flush=True)


if __name__ == "__main__":
    main()
