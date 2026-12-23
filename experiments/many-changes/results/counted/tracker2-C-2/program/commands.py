"""The commands. `answer` first checks that the command is known and allowed. Then each command checks in the order
of the errors: its values, then the item, the user, the sprint, a name in use, whether an item is archived, the state. `sprint_full` comes last:
`recorded` checks it after the command."""

from math import inf

from items import counted_hours, shown
from protection import ROLES, check_allowed
from recording import recorded
from refusal import Refused

STATES = ("open", "doing", "done")
LONGEST_NAME = 12


def create(items, command):
    title = text_of(command, "title")
    parent = parent_of(command) if "parent" in command else None
    items.check_new_open_part(parent)
    number = items.add(title)
    items.get(number).parent = parent
    return {"item": number}


def edit(items, command):
    title = text_of(command, "title")
    items.get_in_use(command["item"]).title = title
    return {}


def add_label(items, command):
    label = new_name(label_of(command))
    item = items.get_in_use(command["item"])
    item.labels = sorted({*item.labels, label})
    return {}


def remove_label(items, command):
    label = label_of(command)
    item = items.get_in_use(command["item"])
    item.labels = [kept for kept in item.labels if kept != label]
    return {}


def rename_label(items, command):
    old = label_of(command)
    new = new_name(label_of(command, "name"))
    for item in items.in_use():
        item.labels = sorted({new if label == old else label for label in item.labels})
    return {}


def add_user(items, command):
    items.add_user(new_name(user_of(command)))
    return {}


def remove_user(items, command):
    items.remove_user(user_of(command))
    return {}


def assign(items, command):
    user = assignee_of(command)
    item = items.get(command["item"])
    if user is not None:
        items.check_user(user)
    items.check_in_use(item)
    if item.state == "doing" and user != items.holder_of(item):
        items.check_more_work(user)
    items.assign(item, user)
    return {}


def add_sprint(items, command):
    name = new_name(sprint_of(command))
    capacity = whole_number(command.get("capacity"), 0, inf)
    items.add_sprint(name, capacity)
    return {}


def plan(items, command):
    sprint = planned_sprint_of(command)
    item = items.get(command["item"])
    if sprint is not None:
        items.check_sprint(sprint)
    items.check_in_use(item)
    item.sprint = sprint
    return {}


def close_sprint(items, command):
    name = sprint_of(command)
    into = planned_sprint_of(command, "into")
    if into == name:
        raise Refused("bad_value")
    items.check_sprint(name)
    if into is not None:
        items.check_sprint(into)
    items.close_sprint(name, into)
    return {}


def show_sprint(items, command):
    name = sprint_of(command)
    items.check_added_sprint(name)
    planned = items.in_sprint(name)
    done = sum(item.state == "done" for item in planned)
    return {"items": item_list(planned), "hours": counted_hours(planned),
            "progress": percentage(done, len(planned))}


def set_role(items, command):
    user = user_of(command)
    role = role_of(command)
    return set_value(items.get_user(user), "role", role)


def set_limit(items, command):
    user = user_of(command)
    limit = number_or_null(command, "limit", 0)
    return set_value(items.get_user(user), "limit", limit)


def protect(items, command):
    items.protected = switch_of(command)
    return {}


def block(items, command):
    blocker = blocker_of(command)
    item = items.get_in_use(command["item"], blocker)
    if blocker not in item.blocked_by:
        add_blocker(items, item, blocker)
    return {}


def add_blocker(items, item, blocker):
    """Every command that gives an item a new blocker does it here."""
    check_takes_blocker(item)
    if items.leads_to(blocker, item.item):
        raise Refused("cycle")
    item.blocked_by = sorted([*item.blocked_by, blocker])


def check_takes_blocker(item):
    if item.state == "done":
        raise Refused("wrong_state")


def unblock(items, command):
    blocker = blocker_of(command)
    item = items.get_in_use(command["item"], blocker)
    remove_blocker(item, blocker)
    return {}


def remove_blocker(item, blocker):
    item.blocked_by = [kept for kept in item.blocked_by if kept != blocker]


def merge(items, command):
    into = number_of(command, "into")
    if into == command["item"]:
        raise Refused("bad_value")
    source = items.get_in_use(command["item"], into)
    target = items.get(into)
    waiting, parts = items.waiting_for(source.item), items.parts_of(source.item)
    items.check_in_use(*waiting, *parts)
    check_merge(items, source, target, waiting)
    for waiter in waiting:
        move_blocker(items, waiter, source.item, target.item)
    for part in parts:
        part.parent = target.item
    target.labels = sorted({*target.labels, *source.labels})
    source.blocked_by = []
    return change_state(items, source.item, ("open", "doing"), "done")


def check_merge(items, source, target, waiting):
    """Everything about states and cycles that can refuse a merge, before anything is changed."""
    if "done" in (source.state, target.state):
        raise Refused("wrong_state")
    for waiter in waiting:
        if target.item not in waiter.blocked_by:
            check_takes_blocker(waiter)
    if items.leads_to(target.item, source.item) or source in items.chain_up(target.item):
        raise Refused("cycle")


def move_blocker(items, item, old, new):
    """Let an item wait for `new` instead of `old`."""
    if new not in item.blocked_by:
        add_blocker(items, item, new)
    remove_blocker(item, old)


def set_parent(items, command):
    parent = parent_of(command)
    item = items.get(command["item"])
    wholes = list(items.chain_up(parent))
    items.check_in_use(item, *wholes[:1])
    if item.state != "done":
        items.check_new_open_part(parent)
    if item in wholes:
        raise Refused("cycle")
    return set_value(item, "parent", parent)


def parent_of(command):
    """The number under `parent`, or None for null, for no parent."""
    return number_or_null(command, "parent", -inf)


def number_or_null(command, key, lowest):
    """The whole number of at least `lowest` under `key`, or None when the command carries null there."""
    if is_null(command, key):
        return None
    return whole_number(command.get(key), lowest, inf)


def is_null(command, key):
    """Whether the command carries null under `key`; a missing key is not null."""
    return key in command and command[key] is None


def blocker_of(command):
    """The number under `blocker`. Whether an item has it is checked like for `item`."""
    return number_of(command, "blocker")


def number_of(command, key):
    """Any whole number under `key`, for the number of an item."""
    return whole_number(command.get(key), -inf, inf)


def role_of(command):
    if command.get("role") not in ROLES:
        raise Refused("bad_value")
    return command["role"]


def switch_of(command):
    """The true or false under `on`."""
    if type(command.get("on")) is not bool:
        raise Refused("bad_value")
    return command["on"]


def text_of(command, key):
    """The text that the command carries under `key`, without the white space around it. It must not be empty."""
    value = command.get(key)
    if not isinstance(value, str) or not value.strip():
        raise Refused("bad_value")
    return value.strip()


def label_of(command, key="label"):
    """Every command that carries a label reads it here."""
    return text_of(command, key).lower()


def user_of(command, key="user"):
    """Every command that carries a user reads it here."""
    return text_of(command, key)


def assignee_of(command, key="user"):
    """Like `user_of`, but the command can also carry null, for nobody."""
    if is_null(command, key):
        return None
    return user_of(command, key)


def sprint_of(command, key="sprint"):
    """Every command that carries the name of a sprint reads it here."""
    return text_of(command, key)


def planned_sprint_of(command, key="sprint"):
    """Like `sprint_of`, but the command can also carry null, for no sprint."""
    if is_null(command, key):
        return None
    return sprint_of(command, key)


def new_name(name):
    """A name under which a command adds something is limited in length."""
    if len(name) > LONGEST_NAME:
        raise Refused("bad_value")
    return name


def watch(items, command):
    number, user = watched_by(items, command)
    items.watchers(number).add(user)
    return {}


def unwatch(items, command):
    number, user = watched_by(items, command)
    items.watchers(number).discard(user)
    return {}


def watched_by(items, command):
    """The checked number of the item and name of the user of `watch` and `unwatch`."""
    user = user_of(command)
    item = items.get(command["item"])
    items.check_user(user)
    items.check_in_use(item)
    return item.item, user


def inbox(items, command):
    user = user_of(command)
    items.check_user(user)
    return {"notices": items.notices(user)}


def show(items, command):
    return shown(items.get(command["item"]))


def journal(items, command):
    return {"entries": items.journal(command["item"])}


def start(items, command):
    return change_state(items, command["item"], ("open",), "doing")


def close(items, command):
    return change_state(items, command["item"], ("open", "doing"), "done")


def reopen(items, command):
    return change_state(items, command["item"], ("done",), "open")


def archive(items, command):
    item = items.get_in_use(command["item"])
    if item.state != "done":
        raise Refused("wrong_state")
    item.archived = True
    return {}


def unarchive(items, command):
    item = items.get(command["item"])
    if not item.archived:
        raise Refused("wrong_state")
    item.archived = False
    return {}


def set_priority(items, command):
    priority = whole_number(command.get("priority"), 1, 5)
    return set_value(items.get_in_use(command["item"]), "priority", priority)


def set_estimate(items, command):
    hours = whole_number(command.get("hours"), 0, inf)
    return set_value(items.get_in_use(command["item"]), "estimate", hours)


def load(items, command):
    user = user_of(command)
    items.check_user(user)
    every = items.in_use()
    assigned = [item for item in every if items.holder_of(item) == user]
    hours = counted_hours(assigned)
    return {"hours": hours, "count": sum(item.state != "done" for item in assigned),
            "share": percentage(hours, counted_hours(every))}


def percentage(part, whole):
    """Every percentage in an answer is computed here: rounded down, and 100 when the whole is 0."""
    return 100 * part // whole if whole else 100


def set_value(target, field, new):
    """What every `set_` command does once its values are checked: the answer has the value valid until then."""
    before = getattr(target, field)
    setattr(target, field, new)
    return {"before": before}


def whole_number(value, lowest, highest):
    if type(value) is not int or not lowest <= value <= highest:
        raise Refused("bad_value")
    return value


def change_state(items, number, allowed, new):
    """Every command that changes a state does it here."""
    item = items.get_in_use(number)
    if item.state not in allowed:
        raise Refused("wrong_state")
    if new == "open":
        items.check_new_open_part(item.parent)
    if new == "done" and items.waits_for_open_item(item):
        raise Refused("blocked")
    if new == "done" and items.has_open_part(item):
        raise Refused("open_parts")
    if new == "doing":
        items.check_more_work(items.holder_of(item))
    item.state = new
    return {}


def list_items(items, command):
    wanted = wanted_states(command)
    return {"items": item_list(item for item in items.in_use() if item.state in wanted)}


def wanted_states(command):
    if "state" not in command:
        return STATES
    if command["state"] not in STATES:
        raise Refused("bad_value")
    return (command["state"],)


def item_list(items):
    """Every list of items in an answer is built here."""
    ordered = sorted(items, key=lambda item: (-item.priority, item.item))
    return [summary(item) for item in ordered]


def summary(item):
    return {"item": item.item, "title": item.title, "state": item.state, "priority": item.priority}


def search(items, command):
    wanted = wanted_states(command)
    conditions = [condition(items, command) for key, condition in SEARCH_CONDITIONS.items() if key in command]
    return {"items": item_list(item for item in items.in_use()
                               if item.state in wanted and all(meets(item) for meets in conditions))}


def title_condition(items, command):
    text = text_of(command, "text").casefold()
    return lambda item: text in item.title.casefold()


def label_condition(items, command):
    label = label_of(command)
    return lambda item: label in item.labels


def assignee_condition(items, command):
    user = assignee_of(command, "assignee")
    if user is None:
        return lambda item: item.assignee is None
    items.check_user(user)
    return lambda item: items.holder_of(item) == user


# The assignee is last: `unknown_user` comes after every `bad_value`.
SEARCH_CONDITIONS = {"text": title_condition, "label": label_condition, "assignee": assignee_condition}


def bulk(items, command):
    """Give the command under `change` for each of `items`: all of them are carried out, or none."""
    numbers = numbers_of(command)
    change = change_of(command)
    with items.all_or_nothing():
        for number in numbers:
            give_for_item(items, {**change, "item": number, "by": command.get("by")})
    return {}


def give_for_item(items, command):
    """One of the commands of `bulk`; its refusal names the item."""
    try:
        carried_out(items, command)
    except Refused as refused:
        raise Refused(refused.code, item=command["item"]) from refused


def numbers_of(command):
    """The list of whole numbers under `items`."""
    numbers = command.get("items")
    if not isinstance(numbers, list):
        raise Refused("bad_value")
    return [whole_number(number, -inf, inf) for number in numbers]


def change_of(command):
    """The command under `change`. It must be one that `bulk` can give."""
    change = command.get("change")
    if not isinstance(change, dict) or change.get("do") not in tuple(ON_AN_ITEM):
        raise Refused("bad_value")
    return change


def with_first(field, handler):
    """For a command that only reads: `first` cuts the list that its answer has under `field`."""
    def limited(items, command):
        length = first_of(command)
        fields = handler(items, command)
        return {**fields, field: fields[field][:length]}
    return limited


def first_of(command):
    """The checked value of `first`, or None when the command does not carry it."""
    if "first" not in command:
        return None
    return whole_number(command["first"], 1, inf)


COMMANDS = {"create": create, "show": show, "start": start, "close": close, "reopen": reopen,
            "set_priority": set_priority, "set_parent": set_parent, "edit": edit, "add_label": add_label, "remove_label": remove_label,
            "rename_label": rename_label,
            "add_user": add_user, "remove_user": remove_user, "assign": assign, "block": block, "unblock": unblock,
            "list": with_first("items", list_items), "search": with_first("items", search),
            "journal": with_first("entries", journal), "archive": archive, "unarchive": unarchive,
            "set_estimate": set_estimate, "load": load, "set_role": set_role, "protect": protect,
            "set_limit": set_limit, "merge": merge, "bulk": bulk, "add_sprint": add_sprint, "plan": plan,
            "sprint": with_first("items", show_sprint), "close_sprint": close_sprint,
            "watch": watch, "unwatch": unwatch, "inbox": with_first("notices", inbox)}

# The commands that have a field `item` and do not only read: those that `bulk` can give.
ON_AN_ITEM = frozenset({"start", "close", "reopen", "set_priority", "set_parent", "edit", "add_label", "remove_label",
                        "assign", "block", "unblock", "archive", "unarchive", "set_estimate", "merge",
                        "plan", "watch", "unwatch"})


def answer(items, command):
    """The answer to one command."""
    try:
        if command["do"] not in COMMANDS:
            raise Refused("unknown_command")
        check_allowed(items, command)
        return {"ok": True, **carried_out(items, command)}
    except Refused as refused:
        return {"ok": False, "error": refused.code, **refused.fields}


def carried_out(items, command):
    """Run a known and allowed command and record what it changed. `bulk` is not recorded as a whole: each command
    that it gives is recorded on its own."""
    handler = COMMANDS[command["do"]]
    if handler is bulk:
        return bulk(items, command)
    return recorded(items, handler, command)
