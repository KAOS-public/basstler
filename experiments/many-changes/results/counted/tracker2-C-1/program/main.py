"""Read one JSON command per line and write its answer before reading the next."""

import json
import sys

from bulk import bulk_of
from first import with_first
from items import ROLES, Items, Refused

# A command that only reads and answers with a list is wrapped in `with_first`, naming that list.
COMMANDS = {
    "create": Items.create,
    "show": Items.show,
    "start": Items.start,
    "close": Items.close,
    "reopen": Items.reopen,
    "set_priority": Items.set_priority,
    "set_estimate": Items.set_estimate,
    "load": Items.load,
    "edit": Items.edit,
    "add_label": Items.add_label,
    "remove_label": Items.remove_label,
    "rename_label": Items.rename_label,
    "add_user": Items.add_user,
    "remove_user": Items.remove_user,
    "set_role": Items.set_role,
    "set_limit": Items.set_limit,
    "protect": Items.protect,
    "add_sprint": Items.add_sprint,
    "plan": Items.plan,
    "close_sprint": Items.close_sprint,
    "sprint": with_first(Items.sprint, "items"),
    "assign": Items.assign,
    "block": Items.block,
    "unblock": Items.unblock,
    "set_parent": Items.set_parent,
    "merge": Items.merge,
    "archive": Items.archive,
    "unarchive": Items.unarchive,
    "list": with_first(Items.list_all, "items"),
    "search": with_first(Items.search, "items"),
    "journal": with_first(Items.journal, "entries"),
    "watch": Items.watch,
    "unwatch": Items.unwatch,
    "inbox": with_first(Items.inbox, "notices"),
}


# The commands that only read; every other command is protected.
READING = {"show", "load", "list", "search", "journal", "sprint", "inbox"}
# The commands that a guest may give too while protection is on.
FOR_GUESTS = {"create", "watch", "unwatch"}


# The commands that have a field `item`; every new such command belongs here, so that `bulk` can give it.
ON_AN_ITEM = {"show", "start", "close", "reopen", "set_priority", "set_estimate", "edit", "add_label", "remove_label",
              "assign", "block", "unblock", "set_parent", "merge", "archive", "unarchive", "journal", "plan", "watch", "unwatch"}
COMMANDS["bulk"] = bulk_of({name: COMMANDS[name] for name in ON_AN_ITEM - READING})


def roles_needed(name):
    """The roles that may give the command while protection is on, or None when anyone may."""
    if name in READING:
        return None
    return ROLES if name in FOR_GUESTS else ("member",)


def answer(items, command):
    handler = COMMANDS.get(command["do"])
    if handler is None:
        return {"ok": False, "error": "unknown_command"}
    try:
        return {"ok": True, **items.carry_out(handler, command, roles_needed(command["do"]))}
    except Refused as refusal:
        return {"ok": False, "error": str(refusal), **refusal.details}


def main():
    items = Items()
    for line in sys.stdin:
        print(json.dumps(answer(items, json.loads(line))), flush=True)


if __name__ == "__main__":
    main()
