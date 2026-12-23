"""Reads one command per line and writes its answer before reading the next."""

import json
import sys

from checks import Refused, accepted
from undo import UndoableBank


def answer(bank, command):
    try:
        return accepted(bank.execute(command))
    except Refused as refusal:
        return {"ok": False, "error": refusal.code, **refusal.details}


def main():
    sys.stdin.reconfigure(encoding="utf-8")
    bank = UndoableBank()
    for line in sys.stdin:
        print(json.dumps(answer(bank, json.loads(line))), flush=True)


if __name__ == "__main__":
    main()
