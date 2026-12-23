"""One handler per command.

A handler takes the store and the command and returns the fields to add to
`{"ok": true}`. It raises Refused before it changes anything.
The rules in `tracker.rules` are checked for all commands after the handler.
A handler of a `set_` command answers with `before`, the old value.
A list of items in an answer is always built by `_item_list`.
A handler that only reads and answers with a list is marked `@obeys_first`.
What is listed, searched, counted or summed comes from `store.unarchived()`.
Hours are added up by `total_hours`, and a limit on them looks at
`Item.counted_hours`, never at `estimate`: the hours of a done item do not count.
A percentage in an answer is made by `_percentage`.
An item the command names is looked up with `store.find`, which is how archived
items are refused (also for items it changes without their being named, if it
can raise `wrong_state`); `_TAKE_ARCHIVED` holds the handlers that accept them.
A sprint the command names is looked up with `_existing_sprint`, which is how
closed sprints are refused; only `sprint` accepts them.
Every handler of a command with a field `item` is in `_ON_ONE_ITEM`, so that
`bulk` can give it for several items (unless it is in `_ONLY_READ`).
While protection is on, every handler needs a member as `by`, unless it is in
`_ONLY_READ`; `_OPEN_TO_GUESTS` holds those a guest may use too.
"""
import math

from tracker import rules
from tracker.errors import Refused
from tracker.store import (
    DOING, DONE, GUEST, MEMBER, OPEN, ROLES, STATES, in_sprint, total_hours,
)

NAME_LENGTH_LIMIT = 12


def obeys_first(handler):
    """Cuts the list in the answer down to the command's `first` entries."""
    def shortened(store, command):
        count = _first_count(command)
        fields = handler(store, command)
        return {
            name: value[:count] if isinstance(value, list) else value
            for name, value in fields.items()
        }

    return shortened


def _first_count(command):
    """`first` as an int, or None, which cuts nothing, if it is not given."""
    if "first" not in command:
        return None
    return _whole_number(command["first"], lowest=1)


def _whole_number(value, lowest, highest=math.inf):
    """`value` as an int; refused unless it is whole and within the bounds."""
    if not lowest <= value <= highest or value % 1 != 0:
        raise Refused("bad_value")
    return int(value)


def _non_empty_text(value):
    """`value` without the white space around it; refused if nothing is left.

    This is the rule for titles, and the first half of that for new names.
    """
    text = value.strip()
    if not text:
        raise Refused("bad_value")
    return text


def _label(value):
    """A label as every command that carries one must read it."""
    return _non_empty_text(value).lower()


def _check_new_name(name):
    """Refuses a name too long for something a command is about to add."""
    if len(name) > NAME_LENGTH_LIMIT:
        raise Refused("bad_value")


def _new_label(value):
    """A label that a command is about to give to an item."""
    label = _label(value)
    _check_new_name(label)
    return label


def create(store, command):
    title = _non_empty_text(command["title"])
    parent = _item_number_or_none(store, command.get("parent"))
    item = store.add(title)
    item.parent = parent
    return {"item": item.item}


def set_parent(store, command):
    item = store.find(command["item"])
    parent = _item_number_or_none(store, command["parent"])
    before, item.parent = item.parent, parent
    return {"before": before}


def _item_number_or_none(store, number):
    """The number of the existing item meant, or None for no item."""
    return None if number is None else store.find(number).item


def edit(store, command):
    title = _non_empty_text(command["title"])
    store.find(command["item"]).title = title
    return {}


def add_label(store, command):
    label = _new_label(command["label"])
    item = store.find(command["item"])
    item.labels = sorted({*item.labels, label})
    return {}


def remove_label(store, command):
    label = _label(command["label"])
    item = store.find(command["item"])
    item.labels = [kept for kept in item.labels if kept != label]
    return {}


def rename_label(store, command):
    """Replaces a label on all items that have it; archived ones keep it."""
    old = _label(command["label"])
    new = _new_label(command["name"])
    for item in store.unarchived():
        if old in item.labels:
            item.labels = sorted({*item.labels} - {old} | {new})
    return {}


def add_user(store, command):
    name = _non_empty_text(command["user"])
    _check_new_name(name)
    store.add_user(name)
    return {}


def remove_user(store, command):
    name = _existing_user(store, command["user"])
    _unassign_all(store, name)
    store.remove_user(name)
    return {}


def _unassign_all(store, name):
    """Takes the user's items away; archived ones stay as they are.

    The store remembers those, for `unarchive` to take them away then.
    """
    for item in store.with_archived():
        if item.assignee != name:
            continue
        if item.archived:
            store.assigned_to_removed.add(item.item)
        else:
            item.assignee = None


def set_role(store, command):
    role = command["role"]
    if role not in ROLES:
        raise Refused("bad_value")
    return {"before": store.set_role(command["user"].strip(), role)}


def set_limit(store, command):
    limit = command["limit"]
    if limit is not None:
        limit = _whole_number(limit, lowest=0)
    return {"before": store.set_limit(command["user"].strip(), limit)}


def protect(store, command):
    store.protected = command["on"]
    return {}


def assign(store, command):
    item = store.find(command["item"])
    item.assignee = _user_or_none(store, command["user"])
    return {}


def _user_or_none(store, name):
    """The name of the existing user meant, or None for nobody."""
    if name is None:
        return None
    return _existing_user(store, name)


def _existing_user(store, name):
    name = name.strip()
    store.check_user(name)
    return name


def watch(store, command):
    store.watch(*_item_and_user(store, command))
    return {}


def unwatch(store, command):
    store.unwatch(*_item_and_user(store, command))
    return {}


def _item_and_user(store, command):
    """The number of the item named by `item` and the name of the `user`."""
    item = store.find(command["item"])
    return item.item, _existing_user(store, command["user"])


@obeys_first
def inbox(store, command):
    name = _existing_user(store, command["user"])
    return {"notices": store.journal.notices(name)}


def block(store, command):
    item, blocker = _item_and_blocker(store, command)
    if blocker in item.blocked_by:
        return {}
    if item.state == DONE:
        raise Refused("wrong_state")
    item.blocked_by = sorted([*item.blocked_by, blocker])
    return {}


def unblock(store, command):
    item, blocker = _item_and_blocker(store, command)
    item.blocked_by = [kept for kept in item.blocked_by if kept != blocker]
    return {}


def _item_and_blocker(store, command):
    """The item named by `item` and the number of its `blocker`."""
    return store.find(command["item"]), store.find(command["blocker"]).item


def merge(store, command):
    """Moves what `item` holds over to `into`, which turned out to be the same."""
    if command["item"] == command["into"]:
        raise Refused("bad_value")
    item = store.find(command["item"])
    into = store.find(command["into"])
    # Looked up before the state is checked: an archived item among these makes
    # the command `archived`, which wins over `wrong_state`.
    parts = _find_all(store, lambda other: other.parent == item.item)
    waiting = _find_all(store, lambda other: item.item in other.blocked_by)
    if DONE in (item.state, into.state):
        raise Refused("wrong_state")
    into.labels = sorted({*into.labels, *item.labels})
    _move_parts(parts, into)
    _move_waiting(waiting, item, into)
    item.blocked_by = []
    item.state = DONE
    return {}


def _find_all(store, meets):
    """All items that meet the test, each named as by `store.find`."""
    return [
        store.find(item.item) for item in store.with_archived() if meets(item)
    ]


def _move_parts(parts, into):
    for part in parts:
        part.parent = into.item


def _move_waiting(waiting, old, new):
    """Makes each of these items wait for `new` instead of `old`."""
    for waiter in waiting:
        kept = set(waiter.blocked_by) - {old.item}
        waiter.blocked_by = sorted(kept | {new.item})


@obeys_first
def show(store, command):
    return store.find(command["item"]).shown()


def start(store, command):
    return _move(store, command, (OPEN,), DOING)


def close(store, command):
    return _move(store, command, (OPEN, DOING), DONE)


def reopen(store, command):
    return _move(store, command, (DONE,), OPEN)


def _move(store, command, sources, target):
    item = store.find(command["item"])
    if item.state not in sources:
        raise Refused("wrong_state")
    item.state = target
    return {}


def set_priority(store, command):
    priority = _whole_number(command["priority"], lowest=1, highest=5)
    item = store.find(command["item"])
    before, item.priority = item.priority, priority
    return {"before": before}


def set_estimate(store, command):
    hours = _whole_number(command["hours"], lowest=0)
    item = store.find(command["item"])
    before, item.estimate = item.estimate, hours
    return {"before": before}


def load(store, command):
    name = _user_or_none(store, command["user"])
    items = store.unarchived()
    assigned = [item for item in items if item.assignee == name]
    hours = total_hours(assigned)
    return {
        "hours": hours,
        "count": sum(item.state != DONE for item in assigned),
        "share": _percentage(hours, total_hours(items)),
    }


def _percentage(part, whole):
    """Rounded down; 100 if there is nothing of which it could be a part."""
    return 100 if whole == 0 else part * 100 // whole


def add_sprint(store, command):
    name = _non_empty_text(command["sprint"])
    _check_new_name(name)
    capacity = _whole_number(command["capacity"], lowest=0)
    store.add_sprint(name, capacity)
    return {}


def plan(store, command):
    item = store.find(command["item"])
    item.sprint = _sprint_or_none(store, command["sprint"])
    return {}


def _sprint_or_none(store, name):
    """The name of the existing sprint meant, or None for no sprint."""
    return None if name is None else _existing_sprint(store, name)


def _existing_sprint(store, name, allow_closed=False):
    name = name.strip()
    store.check_sprint(name, allow_closed)
    return name


def close_sprint(store, command):
    """Ends a sprint; what is not done in it goes to the sprint `into`."""
    name, into = command["sprint"], command["into"]
    if into is not None and into.strip() == name.strip():
        raise Refused("bad_value")
    name = _existing_sprint(store, name)
    into = _sprint_or_none(store, into)
    _move_unfinished(store, name, into)
    store.close_sprint(name)
    return {}


def _move_unfinished(store, old, new):
    """Puts the items of sprint `old` that are not done into `new`."""
    for item in in_sprint(store.with_archived(), old):
        if item.state != DONE:
            item.sprint = new


@obeys_first
def show_sprint(store, command):
    name = _existing_sprint(store, command["sprint"], allow_closed=True)
    items = in_sprint(store.unarchived(), name)
    done = sum(item.state == DONE for item in items)
    return {
        "items": _item_list(items),
        "hours": total_hours(items),
        "progress": _percentage(done, len(items)),
    }


def archive(store, command):
    item = store.find(command["item"])
    if item.state != DONE:
        raise Refused("wrong_state")
    item.archived = True
    return {}


def unarchive(store, command):
    item = store.find(command["item"])
    if not item.archived:
        raise Refused("wrong_state")
    item.archived = False
    _drop_removed_assignee(store, item)
    return {}


def _drop_removed_assignee(store, item):
    """A removed user's item is nobody's, also if the name is in use again."""
    if item.item in store.assigned_to_removed:
        store.assigned_to_removed.remove(item.item)
        item.assignee = None


@obeys_first
def journal(store, command):
    item = store.find(command["item"])
    return {"entries": store.journal.entries(item.item)}


@obeys_first
def list_items(store, command):
    return {"items": _items_meeting(store, command, ("state",))}


@obeys_first
def search(store, command):
    return {"items": _items_meeting(store, command, _CONDITIONS)}


def _items_meeting(store, command, names):
    """The list of the items that meet those of the named conditions given."""
    tests = [
        _CONDITIONS[name](store, command[name])
        for name in names if name in command
    ]
    return _item_list(
        item for item in store.unarchived() if all(test(item) for test in tests)
    )


def _title_contains(store, value):
    text = value.casefold()
    return lambda item: text in item.title.casefold()


def _has_label(store, value):
    label = _label(value)
    return lambda item: label in item.labels


def _in_state(store, value):
    if value not in STATES:
        raise Refused("bad_value")
    return lambda item: item.state == value


def _assigned_to(store, value):
    name = _user_or_none(store, value)
    return lambda item: item.assignee == name


# Each checks the value given and returns the test an item has to pass. They are
# made in this order, so `bad_value` comes before `unknown_user`.
_CONDITIONS = {
    "text": _title_contains,
    "label": _has_label,
    "state": _in_state,
    "assignee": _assigned_to,
}


def _item_list(items):
    """The items as every list shows them: most urgent first, then by number."""
    ordered = sorted(items, key=lambda item: (-item.priority, item.item))
    return [_summary(item) for item in ordered]


def _summary(item):
    """An item as a list shows it: exactly these fields."""
    return {
        "item": item.item,
        "title": item.title,
        "state": item.state,
        "priority": item.priority,
    }


def bulk(store, command):
    """Gives the command `change` for each of `items`: all of them or none.

    Each is checked by the rules as a command of its own; the journal sees one.
    """
    change = command["change"]
    handler = _bulk_handler(change)
    with store.undone_if_refused():
        for number in command["items"]:
            _carry_out_for(store, handler, change, number)
    return {}


def _bulk_handler(change):
    """The handler of `change`; refused unless `bulk` can give that command."""
    handler = HANDLERS.get(change.get("do"))
    if handler not in _ON_ONE_ITEM - _ONLY_READ:
        raise Refused("bad_value")
    return handler


def _carry_out_for(store, handler, change, number):
    """Carries out `change` for one item; a refusal tells which one it was."""
    try:
        _carry_out(store, handler, {**change, "item": number})
    except Refused as refusal:
        raise Refused(str(refusal), item=number) from None


def _carry_out(store, handler, command):
    """Runs the handler of one command under the rules."""
    spares_archived = handler not in _TAKE_ARCHIVED
    with rules.enforced(store, spares_archived):
        return handler(store, command)


HANDLERS = {
    "create": create,
    "show": show,
    "start": start,
    "close": close,
    "reopen": reopen,
    "list": list_items,
    "set_priority": set_priority,
    "edit": edit,
    "add_label": add_label,
    "remove_label": remove_label,
    "rename_label": rename_label,
    "journal": journal,
    "add_user": add_user,
    "remove_user": remove_user,
    "assign": assign,
    "block": block,
    "unblock": unblock,
    "set_parent": set_parent,
    "search": search,
    "archive": archive,
    "unarchive": unarchive,
    "set_estimate": set_estimate,
    "load": load,
    "set_role": set_role,
    "set_limit": set_limit,
    "protect": protect,
    "merge": merge,
    "bulk": bulk,
    "add_sprint": add_sprint,
    "plan": plan,
    "sprint": show_sprint,
    "close_sprint": close_sprint,
    "watch": watch,
    "unwatch": unwatch,
    "inbox": inbox,
}

_TAKE_ARCHIVED = {show, journal, unarchive}
_ONLY_READ = {show, list_items, search, journal, load, show_sprint, inbox}
_OPEN_TO_GUESTS = {create, watch, unwatch}
_ON_ONE_ITEM = {
    show, start, close, reopen, set_priority, edit, add_label, remove_label,
    journal, assign, block, unblock, set_parent, archive, unarchive,
    set_estimate, merge, plan, watch, unwatch,
}


def answer(store, command):
    handler = HANDLERS.get(command["do"])
    if handler is None:
        return _refusal("unknown_command")
    try:
        by = _given_by(command)
        _check_allowed(store, handler, by)
        items = store.with_archived()
        with store.journal.recording(items, by, store.watchers_of):
            # `bulk` puts each command it gives under the rules by itself.
            if handler is bulk:
                fields = bulk(store, command)
            else:
                fields = _carry_out(store, handler, command)
        return {"ok": True, **fields}
    except Refused as refusal:
        return _refusal(str(refusal), **refusal.fields)


def _given_by(command):
    """The name in `by` without blanks around it, or None if there is none."""
    name = command.get("by")
    return None if name is None else name.strip()


def _check_allowed(store, handler, by):
    """Refuses a command that protection does not let this user give."""
    if not store.protected or handler in _ONLY_READ:
        return
    roles = (MEMBER, GUEST) if handler in _OPEN_TO_GUESTS else (MEMBER,)
    if store.role_of(by) not in roles:
        raise Refused("not_allowed")


def _refusal(error, **fields):
    return {"ok": False, "error": error, **fields}
