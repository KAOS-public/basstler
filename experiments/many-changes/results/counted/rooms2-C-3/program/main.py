"""Books rooms: one JSON command per line on standard input, one JSON answer per line on standard output."""

import json
import sys

from commands import COMMANDS
from refusal import Refused
from store import Store


def answer(store, command):
    """Carry out one command and return the answer to it."""
    name = command.get("do")
    try:
        if not isinstance(name, str) or name not in COMMANDS:
            raise Refused("unknown_command")
        fields = COMMANDS[name](store, command)
        store.try_waiting()
        store.send_messages()
        return {"ok": True, **fields}
    except Refused as refused:
        return {"ok": False, "error": refused.code}


def main():
    store = Store()
    for line in sys.stdin:
        print(json.dumps(answer(store, json.loads(line))), flush=True)


if __name__ == "__main__":
    main()
