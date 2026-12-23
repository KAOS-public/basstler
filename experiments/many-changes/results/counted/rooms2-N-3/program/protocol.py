"""Read commands, run them and write their answers."""

import json

from commands import COMMANDS
from errors import Refused
from fields import check_whole_number
from store import Store


def serve(lines, out):
    """Answer each line before reading the next one; state lives in one Store."""
    store = Store()
    for line in lines:
        print(json.dumps(answer(store, json.loads(line))), file=out, flush=True)


def answer(store, request):
    try:
        return {"ok": True, **run(store, request)}
    except Refused as refusal:
        return {"ok": False, "error": refusal.code}


def run(store, request):
    command = find_command(request["do"])
    # `first` is checked before the command runs, because bad_value comes
    # before every error that needs the store.
    limit = read_limit(command, request)
    fields = command.handler(store, request)
    # Only reached by an accepted command. Its answer is complete by now, so it
    # does not mention what the waiting requests become.
    store.waiting.try_all(store.book)
    # A refused command has changed nothing, so it has noted no message.
    store.outbox.send()
    return shorten(command, fields, limit)


def find_command(name):
    if not isinstance(name, str) or name not in COMMANDS:
        raise Refused("unknown_command")
    return COMMANDS[name]


def read_limit(command, request):
    """Return how many list entries are wanted, or None for all of them."""
    if command.list_field is None or "first" not in request:
        return None
    check_whole_number(request["first"], minimum=1)
    return request["first"]


def shorten(command, fields, limit):
    if limit is None:
        return fields
    return {**fields, command.list_field: fields[command.list_field][:limit]}
