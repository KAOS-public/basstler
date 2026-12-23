"""One function per command.

Each takes the store and the command object and returns the fields of the
answer. It raises Refusal before changing anything. The rules that hold for
every command (cycle, blocked,
open_parts, too_much_work, reopening, no change to an archived item) are not
applied here but by Store.transaction, and those on who gives a command (`by`) are in
protection.py.
"""

import operator

from items import DOING, DONE, OPEN, PRIORITIES, ROLES, STATES
from refusal import Refusal


def required_text(value):
    """The text without surrounding white space; empty text is refused."""
    text = value.strip()
    if not text:
        raise Refusal("bad_value")
    return text


def label_text(value):
    """A label as it is kept. Every command that carries a label uses this."""
    return required_text(value).lower()


def parent_number(store, value):
    """The number of the item named as parent; None names none."""
    return None if value is None else store.get(value).item


def user_name(store, value):
    """The value, if it names an existing user or is None, meaning nobody."""
    if value is not None:
        store.require_user(value)
    return value


def refuse_archived(store, *numbers):
    """Refuse if a named item is archived. None names no item.

    Every command that names items uses this, except show, journal and
    unarchive: after unknown_item and unknown_user, before wrong_state.
    """
    if any(number is not None and store.get(number).archived
           for number in numbers):
        raise Refusal("archived")


def named_item(store, command):
    """The item named as `item`, which must not be archived."""
    item = store.get(command["item"])
    refuse_archived(store, item.item)
    return item


def create(store, command):
    title = required_text(command["title"])
    parent = parent_number(store, command.get("parent"))
    refuse_archived(store, parent)
    item = store.add(title)
    item.parent = parent
    return {"item": item.item}


def show(store, command):
    return store.get(command["item"]).shown()


def change_state(store, command, old_states, new_state):
    item = named_item(store, command)
    if item.state not in old_states:
        raise Refusal("wrong_state")
    item.state = new_state
    return {}


def start(store, command):
    return change_state(store, command, (OPEN,), DOING)


def close(store, command):
    return change_state(store, command, (OPEN, DOING), DONE)


def reopen(store, command):
    return change_state(store, command, (DONE,), OPEN)


def whole_count(value):
    """The value as an int; only whole numbers of at least 0 are accepted."""
    # written so that NaN and Infinity, which are not whole, are refused too
    if value < 0 or value % 1 != 0:
        raise Refusal("bad_value")
    return int(value)


def set_priority(store, command):
    priority = command["priority"]
    if priority not in PRIORITIES:
        raise Refusal("bad_value")
    named_item(store, command).priority = int(priority)
    return {}


def edit(store, command):
    title = required_text(command["title"])
    named_item(store, command).title = title
    return {}


def set_estimate(store, command):
    hours = whole_count(command["hours"])
    named_item(store, command).estimate = hours
    return {}


def add_user(store, command):
    store.add_user(command["user"])
    return {}


def set_role(store, command):
    role = command["role"]
    if role not in ROLES:
        raise Refusal("bad_value")
    store.set_role(command["user"], role)
    return {}


def set_limit(store, command):
    limit = command["limit"]
    if limit is not None:
        limit = whole_count(limit)
    store.set_limit(command["user"], limit)
    return {}


def protect(store, command):
    store.protected = command["on"]
    return {}


def assign(store, command):
    item = store.get(command["item"])
    user = user_name(store, command["user"])
    refuse_archived(store, item.item)
    item.assignee = user
    return {}


def set_parent(store, command):
    item = store.get(command["item"])
    parent = parent_number(store, command["parent"])
    refuse_archived(store, item.item, parent)
    item.parent = parent
    return {}


def change_labels(store, command, combine):
    """Set the labels to combine(labels of the item, the label named)."""
    label = label_text(command["label"])
    item = named_item(store, command)
    item.labels = sorted(combine(set(item.labels), {label}))
    return {}


def add_label(store, command):
    return change_labels(store, command, operator.or_)


def remove_label(store, command):
    return change_labels(store, command, operator.sub)


def change_blockers(store, command, combine):
    """Set blocked_by to combine(blockers of the item, the item named)."""
    item = store.get(command["item"])
    blocker = store.get(command["blocker"]).item
    refuse_archived(store, item.item, blocker)
    item.blocked_by = sorted(combine(set(item.blocked_by), {blocker}))
    return {}


def block(store, command):
    return change_blockers(store, command, operator.or_)


def unblock(store, command):
    return change_blockers(store, command, operator.sub)


def archive(store, command):
    item = named_item(store, command)
    if item.state != DONE:
        raise Refusal("wrong_state")
    item.archived = True
    return {}


def unarchive(store, command):
    item = store.get(command["item"])
    if not item.archived:
        raise Refusal("wrong_state")
    item.archived = False
    return {}


def hand_over_parts(parts, into):
    for part in parts:
        part.parent = into.item


def hand_over_waiting(waiting, item, into):
    """Make the items that wait for `item` wait for `into` instead."""
    for other in waiting:
        blockers = set(other.blocked_by) - {item.item} | {into.item}
        other.blocked_by = sorted(blockers)


def merge(store, command):
    """Turn two items that are the same into one, `into`; `item` is done."""
    if command["item"] == command["into"]:
        raise Refusal("bad_value")
    item, into = store.get(command["item"]), store.get(command["into"])
    parts = store.parts_of(item.item)
    waiting = store.waiting_for(item.item)
    # parts and waiting items are changed too, and archived comes first
    changed = [item, into, *parts, *waiting]
    refuse_archived(store, *(other.item for other in changed))
    if DONE in (item.state, into.state):
        raise Refusal("wrong_state")
    into.labels = sorted({*into.labels, *item.labels})
    hand_over_parts(parts, into)
    hand_over_waiting(waiting, item, into)
    item.blocked_by = []
    item.state = DONE
    return {}


def summary(item):
    """An item as it stands in a list of items."""
    return {"item": item.item, "title": item.title, "state": item.state,
            "priority": item.priority}


def item_list(items):
    """The form of every list of items in an answer: by priority, then number."""
    ordered = sorted(items, key=lambda item: (item.priority, item.item))
    return [summary(item) for item in ordered]


def wanted_states(command):
    """The states `list` is to show: the one it names, or else all."""
    if "state" not in command:
        return STATES
    if command["state"] not in STATES:
        raise Refusal("bad_value")
    return (command["state"],)


def state_condition(command):
    """Whether an item is in a state the command asks for."""
    states = wanted_states(command)
    return lambda item: item.state in states


def title_condition(text):
    """Whether the title of an item contains the text, whatever the case."""
    wanted = text.casefold()
    return lambda item: wanted in item.title.casefold()


def label_condition(value):
    """Whether an item has the label."""
    label = label_text(value)
    return lambda item: label in item.labels


def assignee_condition(store, value):
    """Whether an item is assigned to the user, or for None to nobody."""
    user = user_name(store, value)
    return lambda item: item.assignee == user


def items_meeting(store, conditions):
    """The answer that lists the items which meet all the conditions."""
    return {"items": item_list(
        item for item in store.unarchived()
        if all(condition(item) for condition in conditions))}


def list_items(store, command):
    return items_meeting(store, [state_condition(command)])


def search(store, command):
    # the values that can be bad are read before the user is looked up
    conditions = [state_condition(command)]
    if "label" in command:
        conditions.append(label_condition(command["label"]))
    if "text" in command:
        conditions.append(title_condition(command["text"]))
    if "assignee" in command:
        conditions.append(assignee_condition(store, command["assignee"]))
    return items_meeting(store, conditions)


def load(store, command):
    """The work a user has left: the items assigned to them and not done."""
    user = command["user"]
    store.require_user(user)
    estimates = [item.estimate for item in store.unarchived()
                 if item.assignee == user and item.state != DONE]
    return {"hours": sum(estimates), "count": len(estimates)}


def journal(store, command):
    return {"entries": store.journal(command["item"])}


COMMANDS = {
    "create": create,
    "show": show,
    "start": start,
    "close": close,
    "reopen": reopen,
    "set_priority": set_priority,
    "edit": edit,
    "add_label": add_label,
    "remove_label": remove_label,
    "list": list_items,
    "search": search,
    "journal": journal,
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
    "set_limit": set_limit,
    "merge": merge,
}
