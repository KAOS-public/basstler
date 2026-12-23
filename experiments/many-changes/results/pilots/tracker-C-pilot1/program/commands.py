"""The commands. `execute` first checks `unknown_command` and `not_allowed`; then each command checks in the order
of the errors: `bad_value`, `unknown_item`, `unknown_user`, `exists`,
`archived`, `wrong_state`, `cycle`, `blocked`, `open_parts`."""

from dataclasses import asdict

from errors import Refused
from items import DOING, DONE, GUEST, MEMBER, OPEN, PRIORITIES, ROLES, STATES


def create(items, command):
    title = _text(command, "title")
    parent = _parent(command) if "parent" in command else None
    if parent is not None:
        # Refuse before the new item exists.
        items.get(parent)
        items.require_reopenable(parent)
    number = items.add(title)
    _attach(items, items.get(number), parent)
    return {"item": number}


def set_parent(items, command):
    parent = _parent(command)
    _attach(items, items.get(command["item"]), parent)
    return {}


def _parent(command):
    """The parent a command carries: a whole number, or `null` for none. The field must not be missing."""
    if "parent" in command and command["parent"] is None:
        return None
    return _whole_number(command, "parent")


def _whole_number(command, name):
    """The whole number the command carries in the field `name`."""
    number = command.get(name)
    # `type` rather than `isinstance`: `true` and 2.0 are not whole numbers here, though both equal one.
    if type(number) is not int:
        raise Refused("bad_value")
    return number


def _attach(items, item, parent):
    """Make an item a part of `parent`, or of nothing for None, as every command has to do it."""
    above = None if parent is None else items.get(parent)
    items.require_unarchived(*(i for i in (item, above) if i is not None))
    if item.state != DONE:
        items.require_reopenable(parent)
    if above is not None and items.is_part(above.item, item.item):
        raise Refused("cycle")
    item.parent = parent


def edit(items, command):
    title = _text(command, "title")
    items.changeable(command["item"]).title = title
    return {}


def add_label(items, command):
    return _relabel(items, command, set.union)


def remove_label(items, command):
    return _relabel(items, command, set.difference)


def _relabel(items, command, combine):
    """Change the labels of an item by `combine`, a set operation with the label of the command."""
    label = _label(command)
    item = items.changeable(command["item"])
    item.labels = sorted(combine(set(item.labels), {label}))
    return {}


def _text(command, name):
    """The text the command carries in the field `name`, without surrounding white space. It must not be empty."""
    value = command.get(name)
    if not isinstance(value, str) or not value.strip():
        raise Refused("bad_value")
    return value.strip()


def _label(command):
    """The label of a command, as every command has to read it."""
    return _text(command, "label").lower()


def add_user(items, command):
    items.add_user(_user(command))
    return {}


def set_role(items, command):
    user, role = _user(command), command.get("role")
    if role not in ROLES:
        raise Refused("bad_value")
    items.set_role(user, role)
    return {}


def protect(items, command):
    on = command.get("on")
    if type(on) is not bool:
        raise Refused("bad_value")
    items.protected = on
    return {}


def assign(items, command):
    user = _assignee(command)
    item = items.get(command["item"])
    if user is not None:
        items.require_user(user)
    items.require_unarchived(item)
    item.assignee = user
    return {}


def _user(command, name="user"):
    """The user name a command carries in the field `name`, as every command has to read it."""
    return _text(command, name)


def _assignee(command, name="user"):
    """A user name that may also be `null` for nobody. The field must not be missing."""
    if name in command and command[name] is None:
        return None
    return _user(command, name)


def show(items, command):
    return asdict(items.get(command["item"]))


def journal(items, command):
    return {"entries": items.journal(command["item"])}


def start(items, command):
    return _move(items, command, (OPEN,), DOING)


def close(items, command):
    return _move(items, command, (OPEN, DOING), DONE)


def reopen(items, command):
    return _move(items, command, (DONE,), OPEN)


def set_priority(items, command):
    priority = _whole_number(command, "priority")
    if priority not in PRIORITIES:
        raise Refused("bad_value")
    items.changeable(command["item"]).priority = priority
    return {}


def set_estimate(items, command):
    hours = _whole_number(command, "hours")
    if hours < 0:
        raise Refused("bad_value")
    items.changeable(command["item"]).estimate = hours
    return {}


def load(items, command):
    """The work a user still has: the items assigned to them that are not done."""
    user = _user(command)
    items.require_user(user)
    pending = [item for item in items.all() if item.assignee == user and item.state != DONE]
    return {"hours": sum(item.estimate for item in pending), "count": len(pending)}


def _move(items, command, sources, target):
    """Change the state of an item, as every command has to do it."""
    item = items.changeable(command["item"])
    if item.state not in sources:
        raise Refused("wrong_state")
    if item.state == DONE:  # it is opened again, and so is what it is a part of
        items.require_reopenable(item.parent)
    if target in (DOING, DONE) and items.is_waiting(item):
        raise Refused("blocked")
    if target == DONE and items.has_open_parts(item):
        raise Refused("open_parts")
    item.state = target
    return {}


def archive(items, command):
    item = items.changeable(command["item"])
    if item.state != DONE:
        raise Refused("wrong_state")
    item.archived = True
    return {}


def unarchive(items, command):
    item = items.get(command["item"])
    if not item.archived:
        raise Refused("wrong_state")
    item.archived = False
    return {}


def block(items, command):
    item, blocker = _waiter_and_blocker(items, command)
    if blocker.item not in item.blocked_by:
        _add_blocker(items, item, blocker.item)
    return {}


def unblock(items, command):
    item, blocker = _waiter_and_blocker(items, command)
    item.blocked_by = [number for number in item.blocked_by if number != blocker.item]
    return {}


def _waiter_and_blocker(items, command):
    item, blocker = items.get(command["item"]), items.get(command["blocker"])
    items.require_unarchived(item, blocker)
    return item, blocker


def _add_blocker(items, item, number):
    """Let an item wait for one more item, as every command has to do it."""
    if item.state == DONE:
        raise Refused("wrong_state")
    if items.reaches(number, item.item):
        raise Refused("cycle")
    item.blocked_by = sorted([*item.blocked_by, number])


def list_items(items, command):
    return {"items": _summaries(_wanted(items, command))}


def _wanted(items, command):
    """The items to list: all of them, or those in the `state` the command carries."""
    if "state" not in command:
        return items.all()
    state = _state(command)
    return [item for item in items.all() if item.state == state]


def _state(command):
    """The state a command asks for, as every command has to read it."""
    if command["state"] not in STATES:
        raise Refused("bad_value")
    return command["state"]


def search(items, command):
    wanted = {name: read(command) for name, (read, _) in SEARCH_CONDITIONS.items() if name in command}
    if wanted.get("assignee") is not None:
        items.require_user(wanted["assignee"])
    found = [item for item in items.all() if _meets(item, wanted)]
    return {"items": _summaries(found)}


def _meets(item, wanted):
    """Whether the item meets all the conditions of a search."""
    return all(SEARCH_CONDITIONS[name][1](item, value) for name, value in wanted.items())


def _sought(command):
    """The text to look for in titles, taken as it is."""
    text = command["text"]
    if not isinstance(text, str):
        raise Refused("bad_value")
    return text


# Each field a search can carry: how to read it from the command, and whether an item meets the value read.
SEARCH_CONDITIONS = {
    "text": (_sought, lambda item, text: text.casefold() in item.title.casefold()),
    "label": (_label, lambda item, label: label in item.labels),
    "state": (_state, lambda item, state: item.state == state),
    "assignee": (lambda command: _assignee(command, "assignee"), lambda item, user: item.assignee == user),
}


def _summaries(items):
    """How every answer lists items: by priority, then by number."""
    ordered = sorted(items, key=lambda item: (item.priority, item.item))
    return [{"item": i.item, "title": i.title, "state": i.state, "priority": i.priority} for i in ordered]


COMMANDS = {
    "create": create,
    "show": show,
    "start": start,
    "close": close,
    "reopen": reopen,
    "list": list_items,
    "search": search,
    "set_priority": set_priority,
    "journal": journal,
    "edit": edit,
    "add_label": add_label,
    "remove_label": remove_label,
    "add_user": add_user,
    "assign": assign,
    "block": block,
    "unblock": unblock,
    "set_parent": set_parent,
    "archive": archive,
    "unarchive": unarchive,
    "set_estimate": set_estimate,
    "load": load,
    "set_role": set_role,
    "protect": protect,
}

# The commands that change nothing. While protection is on, every other command, so also a new one, needs a member.
READING = {"show", "list", "search", "journal", "load"}
# The roles that may give a command while protection is on, where these are not only the members.
ALLOWED_ROLES = {"create": (MEMBER, GUEST)}


def _require_allowed(items, command):
    """Refuse a command that protection keeps the user in its field `by` from giving."""
    name = command["do"]
    if not items.protected or name in READING:
        return
    if items.role_of(_giver(command)) not in ALLOWED_ROLES.get(name, (MEMBER,)):
        raise Refused("not_allowed")


def _giver(command):
    """The user name in the field `by`, read as user names are, or None when the field holds no text."""
    by = command.get("by")
    return by.strip() if isinstance(by, str) else None


def execute(items, command):
    """The answer to one command."""
    handler = COMMANDS.get(command["do"])
    if handler is None:
        return {"ok": False, "error": "unknown_command"}
    before = items.snapshot()
    try:
        _require_allowed(items, command)
        answer = handler(items, command)
    except Refused as refusal:
        return {"ok": False, "error": refusal.code}
    items.reopen_incomplete()
    items.record_changes(before, command.get("by"))
    return {"ok": True, **answer}
