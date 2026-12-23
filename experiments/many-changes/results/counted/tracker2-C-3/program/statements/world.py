"""Commands and a prepared world that the cases of several statement files share. It states nothing itself."""

CREATE = {"do": "create", "title": "Paint the door"}
LIST = {"do": "list"}
SHOW = {"do": "show", "item": 1}
CLOSE = {"do": "close", "item": 1}
REOPEN = {"do": "reopen", "item": 1}
START = {"do": "start", "item": 1}
URGENT = {"do": "set_priority", "item": 1, "priority": 5}
JOURNAL = {"do": "journal", "item": 1}
EDIT = {"do": "edit", "item": 1, "title": "Paint both doors"}
ANN = {"do": "add_user", "user": "ann"}
BOB = {"do": "add_user", "user": "bob"}
CAL = {"do": "add_user", "user": "cal"}
ASSIGN = {"do": "assign", "item": 1, "user": "ann"}
LOAD = {"do": "load", "user": "ann"}
OK = {"ok": True}


def add(label, item=1):
    return {"do": "add_label", "item": item, "label": label}


def remove(label, item=1):
    return {"do": "remove_label", "item": item, "label": label}


def block(item, blocker):
    return {"do": "block", "item": item, "blocker": blocker}


def unblock(item, blocker):
    return {"do": "unblock", "item": item, "blocker": blocker}


def set_parent(item, parent):
    return {"do": "set_parent", "item": item, "parent": parent}


def shown(item):
    return {"do": "show", "item": item}


def merge(item, into):
    return {"do": "merge", "item": item, "into": into}


def error(code):
    return {"ok": False, "error": code}


def search(**conditions):
    return {"do": "search", **conditions}


def archive(item=1):
    return {"do": "archive", "item": item}


def unarchive(item=1):
    return {"do": "unarchive", "item": item}


def estimate(hours, item=1):
    return {"do": "set_estimate", "item": item, "hours": hours}


def by(user, command):
    return {**command, "by": user}


def set_role(user, role):
    return {"do": "set_role", "user": user, "role": role}


def set_limit(user, limit):
    return {"do": "set_limit", "user": user, "limit": limit}


def protect(on):
    return {"do": "protect", "on": on}


def add_sprint(name, capacity):
    return {"do": "add_sprint", "sprint": name, "capacity": capacity}


def plan(item, name="may"):
    return {"do": "plan", "item": item, "sprint": name}


def sprint(name="may"):
    return {"do": "sprint", "sprint": name}


def close_sprint(name="may", into=None):
    return {"do": "close_sprint", "sprint": name, "into": into}


def bulk(items, do, **fields):
    return {"do": "bulk", "items": items, "change": {"do": do, **fields}}


# A member `ann` and a guest `bob`, a sprint `may`, three items: 1 open, 2 done, 3 done and archived; item 1 waits for item 2.
WORLD = [ANN, BOB, set_role("bob", "guest"), add_sprint("may", 40), CREATE, CREATE, CREATE, block(1, 2), {"do": "close", "item": 2},
         {"do": "close", "item": 3}, archive(3)]
READS = [SHOW, LIST, JOURNAL, search(), LOAD, sprint(),
         {"do": "inbox", "user": "ann"}]
# Every command that does more than read, each accepted when run in this order after WORLD.
CHANGES = [CREATE, START, unblock(1, 2), block(1, 2), URGENT, EDIT, add("door"), remove("door"), ASSIGN, estimate(2),
           set_parent(2, 1), CLOSE, REOPEN, {"do": "archive", "item": 2}, unarchive(2), CAL, set_role("cal", "guest"),
           set_limit("ann", 1), {"do": "reopen", "item": 2}, unblock(1, 2), set_parent(2, None), merge(2, 1),
           bulk([1, 2], "set_priority", priority=2), add_sprint("june", 8), plan(1), close_sprint("may", "june"),
           {"do": "watch", "item": 1, "user": "ann"}, {"do": "unwatch", "item": 1, "user": "ann"}, {"do": "remove_user", "user": "cal"},
           {"do": "rename_label", "label": "door", "name": "gate"}, protect(True)]
CHANGING = tuple(dict.fromkeys(command["do"] for command in CHANGES))
READING = tuple(command["do"] for command in READS)


def watch(item=1, user="ann"):
    return {"do": "watch", "item": item, "user": user}


def unwatch(item=1, user="ann"):
    return {"do": "unwatch", "item": item, "user": user}


def inbox(user="ann", **fields):
    return {"do": "inbox", "user": user, **fields}


def entry(field, before, after, by=None):
    return {"field": field, "from": before, "to": after, "by": by}


def after_world(run, commands):
    """The answers to the commands, given after WORLD has been built."""
    return run([*WORLD, *commands])[len(WORLD):]
