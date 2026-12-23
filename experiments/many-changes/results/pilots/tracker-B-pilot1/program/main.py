"""Reads one JSON command per line and writes one JSON answer per line."""

import json
import sys

from commands import COMMANDS
from items import Store
from protection import require_allowed, run_given
from refusal import Refusal


def execute(store, command):
    """Carry out one command and return its answer."""
    try:
        do, by = command.get("do"), command.get("by")
        handler = COMMANDS.get(do)
        if handler is None:
            raise Refusal("unknown_command")
        require_allowed(store, do, by)
        with store.transaction(by):
            fields = run_given(store, by, handler, command)
        return {"ok": True, **fields}
    except Refusal as refusal:
        return {"ok": False, "error": refusal.code}


def serve(lines, output):
    store = Store()
    for line in lines:
        answer = execute(store, json.loads(line))
        output.write(json.dumps(answer) + "\n")
        output.flush()


def main():
    sys.stdin.reconfigure(encoding="utf-8")
    serve(sys.stdin, sys.stdout)


if __name__ == "__main__":
    main()
