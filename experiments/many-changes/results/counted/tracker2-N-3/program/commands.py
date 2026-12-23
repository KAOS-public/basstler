"""One function per command, and the table that maps `do` to them.

A handler takes the store and the command and returns the fields of the answer.
It raises Refused before it changes anything, checking in the order
bad_value, unknown_item, unknown_user, unknown_sprint, exists, wrong_state,
cycle. The error
not_allowed, which comes directly after unknown_command, and the errors of the
field `by` are left to `execute`; see protection.py and rules.py. The error
archived, which comes directly before wrong_state, and the last errors of all,
blocked, then open_parts, then too_much_work, then sprint_full, are left to
`execute`, which also opens done items with an open part again; see rules.py.

A handler looks up every item the command names with `items.get`, and any other
item with `items.peek`. It looks up all of them before it raises wrong_state or
cycle. `items.all()` leaves out the archived items.

A command that only reads and answers with a list belongs in LIST_READERS,
which gives it `first`. Any other command that only reads belongs in READERS.
All commands outside READERS are protected. A list reader's handler returns the
whole list. A list of things
that happened begins with what the last command did.

The journal is written by `execute` for every command; see journal.py.

A command with a field `item` belongs in ITEM_COMMANDS. Those of them that do
more than read can be given for several items with `bulk`, which is not in
HANDLERS, as it runs other handlers; see carry_out.

A label in a command goes through clean_label before it is used, any other
name of its own, such as a user's or a sprint's, through clean_name, or
through clean_optional_name where null is allowed. A sprint that a command
names is checked with `items.require_sprint`, which refuses closed sprints; only
`sprint` accepts those.

A list of items in an answer is built with item_list. A `set_` command changes
its item with set_field, which answers with `before`; one that changes something
else answers with `before` too. A percentage is a whole
number, rounded down, and 100 when there is nothing it could be a part of; see
percentage.

Every sum of hours, and every limit on hours, uses Item.counted_hours, never
the field `estimate` itself.
"""
import archive
import blocking
import journal
import parts
import protection
import rules
from errors import Refused
from items import DOING, DONE, OPEN, ROLES, STATES

LISTED_FIELDS = ("item", "title", "state", "priority")
LONGEST_NAME = 12


def clean_title(title):
    title = title.strip()
    if not title:
        raise Refused("bad_value")
    return title


def clean_name(name):
    name = name.strip()
    if not 1 <= len(name) <= LONGEST_NAME:
        raise Refused("bad_value")
    return name


def clean_label(label):
    return clean_name(label.lower())


def whole_number(value, lowest, highest=float("inf")):
    """The value as an int; bad_value unless it is whole and in the range."""
    if not (lowest <= value <= highest and value % 1 == 0):
        raise Refused("bad_value")
    return int(value)


def clean_optional_name(name):
    """A name, cleaned; None, meaning nobody or nothing, stays None."""
    return None if name is None else clean_name(name)


def percentage(part, whole):
    """Rounded down; 100 when the whole is nothing."""
    return part * 100 // whole if whole else 100


def parent_number(items, number):
    """The number of that item as an int, or None for None."""
    return None if number is None else items.get(number).item


def create(items, command):
    title = clean_title(command["title"])
    parent = parent_number(items, command.get("parent"))
    item = items.add(title)
    item.parent = parent
    return {"item": item.item}


def show(items, command):
    return items.get(command["item"]).shown_fields()


def change_state(items, command, allowed, new):
    item = items.get(command["item"])
    if item.state not in allowed:
        raise Refused("wrong_state")
    item.state = new
    return {}


def start(items, command):
    return change_state(items, command, (OPEN,), DOING)


def close(items, command):
    return change_state(items, command, (OPEN, DOING), DONE)


def reopen(items, command):
    return change_state(items, command, (DONE,), OPEN)


def archive_item(items, command):
    item = items.get(command["item"])
    if item.state != DONE:
        raise Refused("wrong_state")
    item.archived = True
    return {}


def unarchive_item(items, command):
    item = items.get(command["item"])
    if not item.archived:
        raise Refused("wrong_state")
    item.archived = False
    items.release_removed_assignee(item)
    return {}


def set_field(items, command, name, value):
    """Set one field of the item; the value must already have been checked."""
    item = items.get(command["item"])
    before = getattr(item, name)
    setattr(item, name, value)
    return {"before": before}


def set_priority(items, command):
    priority = whole_number(command["priority"], 1, 5)
    return set_field(items, command, "priority", priority)


def set_estimate(items, command):
    hours = whole_number(command["hours"], 0)
    return set_field(items, command, "estimate", hours)


def edit(items, command):
    set_field(items, command, "title", clean_title(command["title"]))
    return {}


def change_labels(items, command, combine):
    """Combine the item's labels with the one the command carries."""
    label = clean_label(command["label"])
    item = items.get(command["item"])
    item.labels = sorted(combine(set(item.labels), {label}))
    return {}


def add_label(items, command):
    return change_labels(items, command, set.union)


def remove_label(items, command):
    return change_labels(items, command, set.difference)


def rename_label(items, command):
    """Replace a label by another on all items but the archived ones."""
    old = clean_label(command["label"])
    new = clean_label(command["name"])
    for item in items.all():
        if old in item.labels:
            item.labels = sorted(set(item.labels) - {old} | {new})
    return {}


def add_user(items, command):
    items.add_user(clean_name(command["user"]))
    return {}


def remove_user(items, command):
    items.remove_user(clean_name(command["user"]))
    return {}


def set_role(items, command):
    name = clean_name(command["user"])
    if command["role"] not in ROLES:
        raise Refused("bad_value")
    return {"before": items.set_role(name, command["role"])}


def set_limit(items, command):
    """Limit the user's `doing` items; null means no limit."""
    name = clean_name(command["user"])
    limit = command["limit"]
    if limit is not None:
        limit = whole_number(limit, 0)
    return {"before": items.set_limit(name, limit)}


def protect(items, command):
    items.protected = command["on"]
    return {}


def assign(items, command):
    """Give the item to a user, or to nobody when `user` is null."""
    user = clean_optional_name(command["user"])
    items.get(command["item"])
    items.require_user(user)
    set_field(items, command, "assignee", user)
    return {}


def change_watching(items, command, change):
    """Apply `change` to the item's watchers and the user of the command."""
    user = clean_name(command["user"])
    number = items.get(command["item"]).item
    items.require_user(user)
    change(items.watchers_of(number), user)
    return {}


def watch(items, command):
    return change_watching(items, command, set.add)


def unwatch(items, command):
    return change_watching(items, command, set.discard)


def show_inbox(items, command):
    """The user's notices, without those about archived items."""
    notices = items.inbox(clean_name(command["user"]))
    return {"notices": [notice for notice in notices
                        if not items.peek(notice["item"]).archived]}


def add_sprint(items, command):
    name = clean_name(command["sprint"])
    items.add_sprint(name, whole_number(command["capacity"], 0))
    return {}


def plan(items, command):
    """Put the item into a sprint, or into none when `sprint` is null."""
    sprint = clean_optional_name(command["sprint"])
    items.get(command["item"])
    items.require_sprint(sprint)
    set_field(items, command, "sprint", sprint)
    return {}


def move_unfinished(items, sprint, into):
    """Move the items of `sprint` that are not done to `into`, or to none."""
    for item in items.all():  # an archived item is always done
        if item.sprint == sprint and item.state != DONE:
            item.sprint = into


def close_sprint(items, command):
    """End a sprint; its unfinished items go to `into`, which may be null."""
    name = clean_name(command["sprint"])
    into = clean_optional_name(command["into"])
    if name == into:
        raise Refused("bad_value")
    items.require_sprint(name)
    items.require_sprint(into)
    items.close_sprint(name)
    move_unfinished(items, name, into)
    return {}


def change_blockers(item, blocker, combine):
    item.blocked_by = sorted(combine(set(item.blocked_by), {blocker.item}))


def block(items, command):
    """Let the item wait for the item `blocker`."""
    item = items.get(command["item"])
    blocker = items.get(command["blocker"])
    if blocker.item not in item.blocked_by:
        if item.state == DONE:
            raise Refused("wrong_state")
        if blocking.waits_for(items, blocker.item, item.item):
            raise Refused("cycle")
        change_blockers(item, blocker, set.union)
    return {}


def unblock(items, command):
    item = items.get(command["item"])
    change_blockers(item, items.get(command["blocker"]), set.difference)
    return {}


def set_parent(items, command):
    """Make the item a part of `parent`, or of nothing when that is null."""
    item = items.get(command["item"])
    parent = parent_number(items, command["parent"])
    if parts.is_within(items, parent, item.item):
        raise Refused("cycle")
    return set_field(items, command, "parent", parent)


def merge(items, command):
    """Turn the item over to `into`, which is the same, and close it."""
    if command["item"] == command["into"]:
        raise Refused("bad_value")
    item = items.get(command["item"])
    into = items.get(command["into"])
    waiting = blocking.waiting_for(items, item.item)
    own_parts = parts.parts_of(items, item.item)
    # Here already, as `archived` comes before wrong_state and cycle.
    archive.check_none_archived(waiting + own_parts)
    if DONE in (item.state, into.state):
        raise Refused("wrong_state")
    if (blocking.waits_for(items, into.item, item.item)
            or parts.is_within(items, into.item, item.item)):
        raise Refused("cycle")
    hand_over(item, into, waiting, own_parts)
    return {}


def hand_over(item, into, waiting, own_parts):
    """Give `into` the labels, parts and waiting items; the item gets done."""
    into.labels = sorted(set(into.labels) | set(item.labels))
    for part in own_parts:
        part.parent = into.item
    for waiter in waiting:
        change_blockers(waiter, item, set.difference)
        change_blockers(waiter, into, set.union)
    item.blocked_by = []
    item.state = DONE


def summary(item):
    return {name: getattr(item, name) for name in LISTED_FIELDS}


def item_list(items):
    """The items as an answer lists them.

    The highest priority, which is the most urgent, comes first, and within
    the same priority the lowest number.
    """
    ordered = sorted(items, key=lambda item: (-item.priority, item.item))
    return [summary(item) for item in ordered]


def wanted_states(command):
    if "state" not in command:
        return STATES
    if command["state"] not in STATES:
        raise Refused("bad_value")
    return (command["state"],)


def in_states(states):
    return lambda item: item.state in states


def title_contains(text):
    """Whether the text is in the title, in upper or lower case."""
    folded = text.casefold()
    return lambda item: folded in item.title.casefold()


def has_label(label):
    return lambda item: label in item.labels


def assigned_to(items, user):
    """Whether the item is the user's, or nobody's when `user` is None."""
    user = clean_optional_name(user)
    items.require_user(user)
    return lambda item: item.assignee == user


def matching_items(items, conditions):
    """The answer that lists the items meeting all the conditions."""
    return {"items": item_list(
        item for item in items.all()
        if all(condition(item) for condition in conditions))}


def list_items(items, command):
    return matching_items(items, [in_states(wanted_states(command))])


def search(items, command):
    """List the items that meet every condition the command carries."""
    conditions = [in_states(wanted_states(command))]
    if "text" in command:
        conditions.append(title_contains(command["text"]))
    if "label" in command:
        conditions.append(has_label(clean_label(command["label"])))
    # Last, as unknown_user comes after every bad_value.
    if "assignee" in command:
        conditions.append(assigned_to(items, command["assignee"]))
    return matching_items(items, conditions)


def total_hours(items):
    return sum(item.counted_hours() for item in items)


def load(items, command):
    """The work of one user, and its share of the work of all."""
    is_theirs = assigned_to(items, command["user"])
    theirs = [item for item in items.all() if is_theirs(item)]
    hours = total_hours(theirs)
    return {"hours": hours,
            "count": sum(item.state != DONE for item in theirs),
            "share": percentage(hours, total_hours(items.all()))}


def show_sprint(items, command):
    """The items of a sprint, their hours and how many of them are done."""
    name = clean_name(command["sprint"])
    items.require_added_sprint(name)
    planned = [item for item in items.all() if item.sprint == name]
    done = sum(item.state == DONE for item in planned)
    return {"items": item_list(planned),
            "hours": total_hours(planned),
            "progress": percentage(done, len(planned))}


def show_journal(items, command):
    return {"entries": items.journal(command["item"])}


def entry_limit(command):
    """How many entries `first` asks for; None, meaning all, without it."""
    if "first" not in command:
        return None
    return whole_number(command["first"], 1)


def cut_lists(fields, limit):
    return {name: value[:limit] if isinstance(value, list) else value
            for name, value in fields.items()}


HANDLERS = {
    "create": create,
    "show": show,
    "start": start,
    "close": close,
    "reopen": reopen,
    "list": list_items,
    "set_priority": set_priority,
    "set_estimate": set_estimate,
    "load": load,
    "journal": show_journal,
    "edit": edit,
    "add_label": add_label,
    "remove_label": remove_label,
    "rename_label": rename_label,
    "add_user": add_user,
    "remove_user": remove_user,
    "assign": assign,
    "set_role": set_role,
    "set_limit": set_limit,
    "protect": protect,
    "block": block,
    "unblock": unblock,
    "set_parent": set_parent,
    "search": search,
    "archive": archive_item,
    "unarchive": unarchive_item,
    "merge": merge,
    "add_sprint": add_sprint,
    "plan": plan,
    "sprint": show_sprint,
    "close_sprint": close_sprint,
    "watch": watch,
    "unwatch": unwatch,
    "inbox": show_inbox,
}

LIST_READERS = {"show", "list", "journal", "search", "sprint", "inbox"}
READERS = LIST_READERS | {"load"}


ITEM_COMMANDS = {
    "show", "start", "close", "reopen", "set_priority", "set_estimate",
    "journal", "edit", "add_label", "remove_label", "assign", "block",
    "unblock", "set_parent", "archive", "unarchive", "merge", "plan",
    "watch", "unwatch",
}
BULK = "bulk"


def bulk(items, command, sender):
    """Give the command `change` for each of the `items`, in their order."""
    change = command["change"]
    if change["do"] not in ITEM_COMMANDS - READERS:
        raise Refused("bad_value")
    if not command["items"]:
        # Otherwise the sender is checked with each item.
        rules.check_sender(items, sender)
    rules.run_for_each(
        HANDLERS[change["do"]], items,
        [{**change, "item": number} for number in command["items"]], sender)
    return {}


def carry_out(items, command, sender, before):
    """Run a known command under the rules and return its fields."""
    if command["do"] == BULK:
        return bulk(items, command, sender)
    return rules.run_under_rules(
        HANDLERS[command["do"]], items, command, sender, before)


def execute(items, command):
    """Carry out one command and return its answer."""
    try:
        if command["do"] != BULK and command["do"] not in HANDLERS:
            raise Refused("unknown_command")
        if command["do"] not in READERS:
            protection.check_allowed(items, command["do"], command.get("by"))
        sender = clean_optional_name(command.get("by"))
        limit = None
        if command["do"] in LIST_READERS:
            limit = entry_limit(command)
        before = journal.snapshot(items)
        fields = carry_out(items, command, sender, before)
        journal.record(items, before, sender)
        return {"ok": True, **cut_lists(fields, limit)}
    except Refused as refusal:
        return {"ok": False, "error": refusal.code, **refusal.fields}
