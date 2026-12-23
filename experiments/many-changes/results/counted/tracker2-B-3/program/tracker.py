"""The work items, users and sprints, kept in memory, and the commands on them."""
import copy
import math
from collections import defaultdict
from dataclasses import asdict, dataclass, field

OPEN = "open"
DOING = "doing"
DONE = "done"
STATES = (OPEN, DOING, DONE)
LARGEST_PRIORITY = 5
NEW_PRIORITY = 3
LONGEST_NAME = 12
MEMBER = "member"
GUEST = "guest"
ROLES = (GUEST, MEMBER)
# The commands protection leaves alone. A command not named here is protected.
READING_COMMANDS = ("show", "list", "journal", "search", "load", "sprint", "inbox")
# The commands a guest may give while protection is on.
GUEST_COMMANDS = ("create", "watch", "unwatch")
# The commands that change something but have no field `item`. `bulk` takes every
# command named neither here nor in READING_COMMANDS.
ITEMLESS_CHANGES = (
    "create",
    "add_user",
    "remove_user",
    "rename_label",
    "add_sprint",
    "close_sprint",
    "set_role",
    "set_limit",
    "protect",
    "bulk",
)
# The errors that come before unknown_user, leaving aside those without a handler.
BEFORE_UNKNOWN_USER = ("bad_value", "unknown_item")


class Refused(Exception):
    """A command that is refused; `code` is the error it answers.

    `fields` are what the answer holds besides the error.

    A command raises it before it changes anything (`bulk` puts back what its
    earlier steps changed, and `_carry_out` what overfilled a sprint), and checks
    in this order:
    unknown_command, not_allowed, bad_value, unknown_item, unknown_user,
    unknown_sprint, exists, archived, wrong_state, cycle, blocked, open_parts,
    too_much_work, sprint_full.
    """

    def __init__(self, code, **fields):
        super().__init__(code)
        self.code = code
        self.fields = fields


def limitable(handler):
    """Let a command that only reads and answers a list take `first`.

    Wrap every such command in this: it cuts each list in the answer down to
    its first `first` entries.
    """

    def limited(command):
        if "first" not in command:
            return handler(command)
        count = _whole_from_one(command["first"])
        return {
            name: value[:count] if isinstance(value, list) else value
            for name, value in handler(command).items()
        }

    return limited


def _whole_from_one(value, highest=math.inf):
    """Return `value` as an int if it is a whole number from 1 to `highest`."""
    return _whole(value, 1, highest)


def _whole(value, lowest, highest=math.inf):
    """Return `value` as an int if it is a whole number from `lowest` to `highest`."""
    is_number = type(value) in (int, float)
    if not is_number or value < lowest or value > highest or value % 1 != 0:
        raise Refused("bad_value")
    return int(value)


def _limit(value):
    """Return `value` as the limit on a user's `doing` items; None means no limit."""
    return None if value is None else _whole(value, 0)


def _title(value):
    """Return `value` as the title of an item."""
    title = value.strip()
    if not title:
        raise Refused("bad_value")
    return title


def _name(value):
    """Return `value` as the name under which something is added."""
    name = value.strip()
    if not name or len(name) > LONGEST_NAME:
        raise Refused("bad_value")
    return name


def _is_same_name(first, second):
    """Say if both values are names and mean the same one."""
    return None not in (first, second) and first.strip() == second.strip()


def _label(value):
    """Return `value` as the label every command takes it for."""
    label = value.strip().lower()
    if not label:
        raise Refused("bad_value")
    return label


def _new_label(value):
    """Return `value` as a label that is to be added, so also a name."""
    return _name(_label(value))


def _wanted_states(command):
    """Return the states of the items asked for by `state`, which may be left out."""
    if "state" not in command:
        return STATES
    if command["state"] not in STATES:
        raise Refused("bad_value")
    return (command["state"],)


def _title_holds(text):
    """Return the test for `text` in an item's title, in upper or lower case."""
    wanted = text.casefold()
    return lambda item: wanted in item.title.casefold()


def _has_label(label):
    return lambda item: label in item.labels


def _is_assigned_to(name):
    """Return the test for the assignee `name`; None means nobody."""
    return lambda item: item.assignee == name


def _hours(items):
    """Return the hours of `items` as every sum and limit counts them: none of done ones."""
    return sum(item.estimate for item in items if item.state != DONE)


def _percentage(part, whole):
    """Return `part` of `whole` as every answer gives a percentage."""
    return 100 * part // whole if whole else 100


def _giver(command):
    """Return the name in `by` of the user who gives `command`, or None."""
    name = command.get("by")
    return None if name is None else name.strip()


def _changes(old, new, giver):
    """Return the journal entries of one command, ordered by field name."""
    return [
        {"field": name, "from": old[name], "to": new[name], "by": giver}
        for name in sorted(old)
        if old[name] != new[name]
    ]


@dataclass
class Item:
    """One work item. `show` answers with every field declared here."""

    item: int
    title: str
    state: str = OPEN
    priority: int = NEW_PRIORITY
    # In alphabetical order, each once.
    labels: list[str] = field(default_factory=list)
    # The name of a user, or None for nobody.
    assignee: str | None = None
    # The numbers of the items this one waits for, smallest first, each once.
    blocked_by: list[int] = field(default_factory=list)
    # The number of the item this one is a part of, or None for none.
    parent: int | None = None
    # Put away: left out of every list and no longer changed. Only a done item is.
    archived: bool = False
    # Hours of work. Those of a done item count nowhere, see _hours.
    estimate: int = 0
    # The name of a sprint, or None for none.
    sprint: str | None = None


class Tracker:
    def __init__(self):
        self._items = {}
        # The role of each user, by name.
        self._users = {}
        # The numbers of the archived items whose assignee has been removed.
        self._left_by_assignee = set()
        self._protected = False
        # How many of a user's items may be `doing`, by name; None or absent: no limit.
        self._limits = {}
        # The hours each sprint has room for, by name.
        self._sprints = {}
        # The names of the closed sprints; they stay in _sprints.
        self._closed_sprints = set()
        # For each item number its journal entries, newest first.
        self._journals = defaultdict(list)
        # For each item number the names of the users watching it.
        self._watchers = defaultdict(set)
        # For each user name their notices, newest first.
        self._inboxes = defaultdict(list)
        self._commands = {
            "create": self._create,
            "show": self._show,
            "start": self._start,
            "close": self._close,
            "reopen": self._reopen,
            "set_priority": self._set_priority,
            "edit": self._edit,
            "add_label": self._add_label,
            "remove_label": self._remove_label,
            "rename_label": self._rename_label,
            "add_user": self._add_user,
            "remove_user": self._remove_user,
            "set_role": self._set_role,
            "set_limit": self._set_limit,
            "protect": self._protect,
            "assign": self._assign,
            "block": self._block,
            "unblock": self._unblock,
            "set_parent": self._set_parent,
            "merge": self._merge,
            "archive": self._archive,
            "unarchive": self._unarchive,
            "set_estimate": self._set_estimate,
            "bulk": self._bulk,
            "add_sprint": self._add_sprint,
            "plan": self._plan,
            "close_sprint": self._close_sprint,
            "sprint": limitable(self._sprint),
            "load": self._load,
            "watch": self._watch,
            "unwatch": self._unwatch,
            "inbox": limitable(self._inbox),
            "list": limitable(self._list),
            "journal": limitable(self._journal),
            "search": limitable(self._search),
        }

    def answer(self, command):
        """Carry out one command and return the object that answers it."""
        try:
            handler = self._commands.get(command["do"])
            if handler is None:
                raise Refused("unknown_command")
            self._check_allowed(command["do"], _giver(command))
            return {"ok": True, **self._run_journaled(handler, command)}
        except Refused as refused:
            return {"ok": False, "error": refused.code, **refused.fields}

    def _check_allowed(self, do, giver):
        """Refuse if protection does not let the user `giver` give the command `do`."""
        if not self._protected or do in READING_COMMANDS:
            return
        allowed = ROLES if do in GUEST_COMMANDS else (MEMBER,)
        if self._users.get(giver) not in allowed:
            raise Refused("not_allowed")

    def _refuse_unknown_giver(self, handler, command):
        """Refuse a command whose `by` names no user.

        The answer is unknown_user unless the command has an error that comes
        before it. To find that out the command is run and then undone.
        """
        saved = self._copy_of_data()
        try:
            handler(command)
        except Refused as refused:
            # `bulk` answers unknown_user itself, with the item it is for.
            if refused.code in (*BEFORE_UNKNOWN_USER, "unknown_user"):
                raise
        finally:
            vars(self).update(saved)
        raise Refused("unknown_user")

    def _copy_of_data(self):
        """Return a copy of all that commands change, to put back with vars()."""
        # Journals and inboxes are written only after a command, by `_run_journaled`.
        kept = ("_commands", "_journals", "_inboxes")
        data = {name: value for name, value in vars(self).items() if name not in kept}
        # A command may drop a whole inbox, but changes none, so this copy is enough.
        return {**copy.deepcopy(data), "_inboxes": self._inboxes.copy()}

    def _run_journaled(self, handler, command):
        """Carry out `command` and enter what it changed in the items' journals."""
        before = {number: self._shown(item) for number, item in self._items.items()}
        fields = self._carry_out(handler, command)
        giver = _giver(command)
        written = []
        for number, old in before.items():
            entries = _changes(old, self._shown(self._items[number]), giver)
            self._journals[number][:0] = entries
            written.extend((number, entry["field"]) for entry in entries)
        self._notify(written, giver)
        return fields

    def _notify(self, written, giver):
        """Tell the watchers, except `giver`, of the journal entries `written`.

        `written` holds the item number and field of each entry of one command.
        """
        news = defaultdict(list)
        for number, name in written:
            for user in self._watchers.get(number, set()) - {giver}:
                news[user].append({"item": number, "field": name})
        for user, notices in news.items():
            self._inboxes[user][:0] = notices

    def _carry_out(self, handler, command):
        """Check `by`, run `handler` and do what follows from it, reopening.

        What then turns out to overfill a sprint is undone and refused.
        """
        giver = _giver(command)
        if giver is not None and giver not in self._users:
            self._refuse_unknown_giver(handler, command)
        saved = self._copy_of_data()
        hours_before = self._sprint_hours()
        fields = handler(command)
        self._reopen_unfinished()
        if self._has_overfilled_sprint(hours_before):
            vars(self).update(saved)
            raise Refused("sprint_full")
        return fields

    def _sprint_hours(self):
        """Return the hours in each sprint, by name."""
        return {name: _hours(self._items_in(name)) for name in self._sprints}

    def _has_overfilled_sprint(self, hours_before):
        """Say if a sprint has more hours than before and than its capacity."""
        return any(
            hours > hours_before.get(name, 0) and hours > self._sprints[name]
            for name, hours in self._sprint_hours().items()
        )

    def _bulk(self, command):
        """Give the command `change` for each of `items`; all of them or none."""
        change = command["change"]
        handler = self._find_item_change(change["do"])
        saved = self._copy_of_data()
        for number in command["items"]:
            single = {**change, "item": number, "by": command.get("by")}
            try:
                self._carry_out(handler, single)
            except Refused as refused:
                vars(self).update(saved)
                raise Refused(refused.code, item=number) from refused
        return {}

    def _find_item_change(self, do):
        """Return the handler of `do` if it is a command that changes an item."""
        if do not in self._commands or do in (*READING_COMMANDS, *ITEMLESS_CHANGES):
            raise Refused("bad_value")
        return self._commands[do]

    def _create(self, command):
        title = _title(command["title"])
        parent = self._find_parent(command.get("parent"))
        # The new item is open, so it opens all of these.
        self._refuse_archived(*self._upwards(parent))
        number = len(self._items) + 1
        self._items[number] = Item(number, title, parent=parent)
        return {"item": number}

    def _show(self, command):
        return self._shown(self._find(command["item"]))

    def _start(self, command):
        return self._change_state(command["item"], (OPEN,), DOING)

    def _close(self, command):
        return self._change_state(command["item"], (OPEN, DOING), DONE)

    def _reopen(self, command):
        return self._change_state(command["item"], (DONE,), OPEN)

    def _set_priority(self, command):
        priority = _whole_from_one(command["priority"], LARGEST_PRIORITY)
        item = self._find_unarchived(command["item"])
        before, item.priority = item.priority, priority
        return {"before": before}

    def _set_estimate(self, command):
        hours = _whole(command["hours"], 0)
        item = self._find_unarchived(command["item"])
        before, item.estimate = item.estimate, hours
        return {"before": before}

    def _edit(self, command):
        title = _title(command["title"])
        self._find_unarchived(command["item"]).title = title
        return {}

    def _add_label(self, command):
        label = _new_label(command["label"])
        item = self._find_unarchived(command["item"])
        item.labels = sorted({*item.labels, label})
        return {}

    def _remove_label(self, command):
        label = _label(command["label"])
        item = self._find_unarchived(command["item"])
        item.labels = [kept for kept in item.labels if kept != label]
        return {}

    def _rename_label(self, command):
        """Replace the label `label` by `name` on every item that is not archived."""
        old, new = _label(command["label"]), _new_label(command["name"])
        for item in self._unarchived_items():
            item.labels = sorted({new if label == old else label for label in item.labels})
        return {}

    def _add_user(self, command):
        name = _name(command["user"])
        if name in self._users:
            raise Refused("exists")
        self._users[name] = MEMBER
        return {}

    def _remove_user(self, command):
        """Forget the user and all that is theirs; archived items keep the name."""
        user = self._find_real_user(command["user"])
        self._unassign_all(user)
        del self._users[user]
        self._limits.pop(user, None)
        self._inboxes.pop(user, None)
        for watchers in self._watchers.values():
            watchers.discard(user)
        return {}

    def _unassign_all(self, user):
        """Assign the items of `user` to nobody; note the archived ones instead."""
        for item in self._items.values():
            if item.assignee != user:
                continue
            if item.archived:
                self._left_by_assignee.add(item.item)
            else:
                item.assignee = None

    def _add_sprint(self, command):
        name = _name(command["sprint"])
        capacity = _whole(command["capacity"], 0)
        if name in self._sprints:
            raise Refused("exists")
        self._sprints[name] = capacity
        return {}

    def _plan(self, command):
        item = self._find(command["item"])
        sprint = self._find_sprint(command["sprint"])
        self._refuse_archived(item)
        item.sprint = sprint
        return {}

    def _close_sprint(self, command):
        """End the sprint `sprint`; its items that are not done go to `into`."""
        sprint, into = command["sprint"], command["into"]
        if _is_same_name(sprint, into):
            raise Refused("bad_value")
        closing = self._find_real_sprint(sprint)
        target = self._find_sprint(into)
        # Archived items are done, so none of them has to move.
        for item in self._items_in(closing):
            if item.state != DONE:
                item.sprint = target
        self._closed_sprints.add(closing)
        return {}

    def _sprint(self, command):
        sprint = self._find_real_sprint(command["sprint"], closed_too=True)
        items = self._items_in(sprint)
        done = sum(item.state == DONE for item in items)
        return {
            "items": self._item_list(items),
            "hours": _hours(items),
            "progress": _percentage(done, len(items)),
        }

    def _set_role(self, command):
        role = command["role"]
        if role not in ROLES:
            raise Refused("bad_value")
        user = self._find_real_user(command["user"])
        before, self._users[user] = self._users[user], role
        return {"before": before}

    def _set_limit(self, command):
        limit = _limit(command["limit"])
        user = self._find_real_user(command["user"])
        before, self._limits[user] = self._limits.get(user), limit
        return {"before": before}

    def _protect(self, command):
        self._protected = command["on"]
        return {}

    def _assign(self, command):
        item = self._find(command["item"])
        user = self._find_user(command["user"])
        self._refuse_archived(item)
        if item.state == DOING and user != item.assignee:
            self._refuse_too_much_work(user)
        item.assignee = user
        return {}

    def _block(self, command):
        item, blocker = self._find_waiting_pair(command)
        if blocker not in item.blocked_by:
            self._check_new_blocker(item, blocker)
            item.blocked_by = sorted([*item.blocked_by, blocker])
        return {}

    def _unblock(self, command):
        item, blocker = self._find_waiting_pair(command)
        item.blocked_by = [kept for kept in item.blocked_by if kept != blocker]
        return {}

    def _set_parent(self, command):
        item = self._find(command["item"])
        parent = self._find_parent(command["parent"])
        above = list(self._upwards(parent))
        # The new parent is named; one that is not done opens all above it too.
        self._refuse_archived(item, *(above if item.state != DONE else above[:1]))
        if item in above:
            raise Refused("cycle")
        before, item.parent = item.parent, parent
        return {"before": before}

    def _merge(self, command):
        """Put the item `item` into the item `into`, which turn out to be the same."""
        if command["item"] == command["into"]:
            raise Refused("bad_value")
        source, target = self._find(command["item"]), self._find(command["into"])
        parts = self._parts_of(source.item)
        waiting = self._waiting_for(source.item)
        self._check_merge(source, target, parts, waiting)
        target.labels = sorted({*target.labels, *source.labels})
        for part in parts:
            part.parent = target.item
        for item in waiting:
            item.blocked_by = sorted({*item.blocked_by, target.item} - {source.item})
        source.blocked_by = []
        source.state = DONE
        return {}

    def _check_merge(self, source, target, parts, waiting):
        """Refuse to merge `source`, with these parts and waiting items, into `target`."""
        self._refuse_archived(source, target, *parts, *waiting)
        if DONE in (source.state, target.state):
            raise Refused("wrong_state")
        # A done item is given no new blocker.
        if any(i.state == DONE and target.item not in i.blocked_by for i in waiting):
            raise Refused("wrong_state")
        waits_for_itself = self._reaches(target.item, source.item)
        if waits_for_itself or source in self._upwards(target.item):
            raise Refused("cycle")

    def _archive(self, command):
        item = self._find_unarchived(command["item"])
        if item.state != DONE:
            raise Refused("wrong_state")
        item.archived = True
        return {}

    def _unarchive(self, command):
        item = self._find(command["item"])
        if not item.archived:
            raise Refused("wrong_state")
        item.archived = False
        if item.item in self._left_by_assignee:
            self._left_by_assignee.remove(item.item)
            item.assignee = None
        return {}

    def _list(self, command):
        states = _wanted_states(command)
        chosen = [item for item in self._unarchived_items() if item.state in states]
        return {"items": self._item_list(chosen)}

    def _search(self, command):
        # The checks of bad_value stand before the one of unknown_user.
        states = _wanted_states(command)
        tests = [lambda item: item.state in states]
        if "text" in command:
            tests.append(_title_holds(command["text"]))
        if "label" in command:
            tests.append(_has_label(_label(command["label"])))
        if "assignee" in command:
            tests.append(_is_assigned_to(self._find_user(command["assignee"])))
        chosen = [
            item for item in self._unarchived_items() if all(test(item) for test in tests)
        ]
        return {"items": self._item_list(chosen)}

    def _load(self, command):
        user = self._find_real_user(command["user"])
        items = self._unarchived_items()
        theirs = [item for item in items if item.assignee == user]
        hours = _hours(theirs)
        return {
            "hours": hours,
            "count": sum(item.state != DONE for item in theirs),
            "share": _percentage(hours, _hours(items)),
        }

    def _journal(self, command):
        item = self._find(command["item"])
        return {"entries": self._journals[item.item]}

    def _watch(self, command):
        number, user = self._find_watching_pair(command)
        self._watchers[number].add(user)
        return {}

    def _unwatch(self, command):
        number, user = self._find_watching_pair(command)
        self._watchers[number].discard(user)
        return {}

    def _inbox(self, command):
        user = self._find_real_user(command["user"])
        listed = {item.item for item in self._unarchived_items()}
        notices = self._inboxes.get(user, [])
        return {"notices": [notice for notice in notices if notice["item"] in listed]}

    def _shown(self, item):
        """Return every field of `item` that `show` gives, as a copy."""
        return asdict(item)

    def _find(self, number):
        if number not in self._items:
            raise Refused("unknown_item")
        return self._items[number]

    def _find_unarchived(self, number):
        """Return the item `number` for a command that has no other lookups."""
        item = self._find(number)
        self._refuse_archived(item)
        return item

    def _find_waiting_pair(self, command):
        """Return the item `item` and the number of the item `blocker`."""
        item, blocker = self._find(command["item"]), self._find(command["blocker"])
        self._refuse_archived(item, blocker)
        return item, blocker.item

    def _find_watching_pair(self, command):
        """Return the number of the item `item` and the name of the user `user`."""
        item = self._find(command["item"])
        user = self._find_real_user(command["user"])
        self._refuse_archived(item)
        return item.item, user

    def _refuse_archived(self, *items):
        """Refuse if one of `items`, named or about to change, is archived."""
        if any(item.archived for item in items):
            raise Refused("archived")

    def _unarchived_items(self):
        """Return the items that lists, searches, counts and sums are made of."""
        return [item for item in self._items.values() if not item.archived]

    def _find_parent(self, value):
        """Return the number of the item `value` means; None means none."""
        if value is None:
            return None
        return self._find(value).item

    def _find_user(self, value):
        """Return the name of the user `value` means; None means nobody."""
        if value is None:
            return None
        name = value.strip()
        if name not in self._users:
            raise Refused("unknown_user")
        return name

    def _find_real_user(self, value):
        """Return the name of the user `value` means, where nobody will not do."""
        name = self._find_user(value)
        if name is None:
            raise Refused("unknown_user")
        return name

    def _find_sprint(self, value, closed_too=False):
        """Return the name of the sprint `value` means; None means none.

        A closed sprint is unknown, unless `closed_too`, which only `sprint` asks for.
        """
        if value is None:
            return None
        name = value.strip()
        closed = name in self._closed_sprints and not closed_too
        if name not in self._sprints or closed:
            raise Refused("unknown_sprint")
        return name

    def _find_real_sprint(self, value, closed_too=False):
        """Like _find_sprint, but where none will not do."""
        name = self._find_sprint(value, closed_too)
        if name is None:
            raise Refused("unknown_sprint")
        return name

    def _items_in(self, sprint):
        """Return the items in `sprint` that lists, counts and sums are made of."""
        return [item for item in self._unarchived_items() if item.sprint == sprint]

    def _change_state(self, number, allowed, new):
        item = self._find(number)
        # Opening an item opens all above it too.
        self._refuse_archived(*(self._upwards(number) if new == OPEN else [item]))
        if item.state not in allowed:
            raise Refused("wrong_state")
        if new == DONE and self._is_blocked(item):
            raise Refused("blocked")
        if new == DONE and self._has_open_parts(item):
            raise Refused("open_parts")
        if new == DOING:
            self._refuse_too_much_work(item.assignee)
        item.state = new
        return {}

    def _check_new_blocker(self, item, blocker):
        """Refuse if `item` may not start to wait for item number `blocker`."""
        if item.state == DONE:
            raise Refused("wrong_state")
        if self._reaches(blocker, item.item):
            raise Refused("cycle")

    def _reaches(self, start, goal):
        """Say if `start` is `goal` or waits for it, directly or over others."""
        seen = set()
        pending = [start]
        while pending:
            number = pending.pop()
            if number == goal:
                return True
            if number not in seen:
                seen.add(number)
                pending.extend(self._items[number].blocked_by)
        return False

    def _is_blocked(self, item):
        """Say if `item` waits for an item that is not done."""
        return any(self._items[number].state != DONE for number in item.blocked_by)

    def _has_open_parts(self, item):
        """Say if a direct part of `item` is not done."""
        return any(part.state != DONE for part in self._parts_of(item.item))

    def _parts_of(self, number):
        """Return the direct parts of item `number`."""
        return [item for item in self._items.values() if item.parent == number]

    def _waiting_for(self, number):
        """Return the items that wait directly for item `number`."""
        return [item for item in self._items.values() if number in item.blocked_by]

    def _refuse_too_much_work(self, user):
        """Refuse if one more `doing` item would put `user` above their limit."""
        limit = self._limits.get(user)
        if limit is None:
            return
        doing = sum(
            item.assignee == user and item.state == DOING
            for item in self._unarchived_items()
        )
        if doing >= limit:
            raise Refused("too_much_work")

    def _upwards(self, number):
        """Yield item `number` and all it is a part of; nothing for None."""
        while number is not None:
            item = self._items[number]
            yield item
            number = item.parent

    def _reopen_unfinished(self):
        """Open every done item with open parts, and all it is a part of."""
        for item in self._items.values():
            if item.state == DONE and self._has_open_parts(item):
                for whole in self._upwards(item.item):
                    whole.state = OPEN

    def _item_list(self, items):
        """Return `items` as every list of items in an answer shows them."""
        ordered = sorted(items, key=lambda item: (-item.priority, item.item))
        return [self._summary(item) for item in ordered]

    def _summary(self, item):
        return {
            "item": item.item,
            "title": item.title,
            "state": item.state,
            "priority": item.priority,
        }
