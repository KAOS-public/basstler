"""The work items, the users, the sprints, the watches and the commands."""

import copy
from collections import Counter
from contextlib import contextmanager
from dataclasses import asdict, dataclass, field

from inbox import Inbox
from journal import Journal

OPEN = "open"
DOING = "doing"
DONE = "done"
STATES = (OPEN, DOING, DONE)
DEFAULT_PRIORITY = 3
MAX_NAME_LENGTH = 12
MEMBER = "member"
GUEST = "guest"
ROLES = (MEMBER, GUEST)
# Protection guards every command that is not named here, also new ones.
READ_ONLY = ("show", "list", "journal", "search", "load", "sprint", "inbox")
OPEN_TO_GUESTS = ("create", "watch", "unwatch")
# The commands `bulk` can give: all that have a field `item` and change.
ITEM_COMMANDS = (
    "start", "close", "reopen", "set_priority", "edit", "add_label",
    "remove_label", "assign", "block", "unblock", "set_parent", "archive",
    "unarchive", "set_estimate", "merge", "plan", "watch", "unwatch",
)
# The errors that precede unknown_user.
BEFORE_UNKNOWN_USER = ("bad_value", "unknown_item")


class Refused(Exception):
    """A command that is not accepted; its argument is the error code.

    Further keyword arguments are further fields of the answer.
    """

    def __init__(self, code, **fields):
        super().__init__(code)
        self.fields = fields


@dataclass
class Item:
    item: int
    title: str
    state: str = OPEN
    priority: int = DEFAULT_PRIORITY
    labels: list = field(default_factory=list)  # kept sorted
    assignee: str | None = None  # a user's name; None means nobody
    blocked_by: list = field(default_factory=list)  # numbers, kept sorted
    parent: int | None = None  # the item it is a part of; None means none
    archived: bool = False  # put away: in no list, and nothing changes it
    estimate: int = 0  # hours
    sprint: str | None = None  # a sprint's name; None means none


class Tracker:
    """Keeps all in memory; answers one command at a time.

    After unknown_command and not_allowed, which `_run` checks for all,
    every command checks in the order bad_value, unknown_item, unknown_user,
    unknown_sprint, exists, archived, wrong_state, cycle, blocked,
    open_parts, and changes something only after all of its checks have
    passed. Last come too_much_work and sprint_full, which
    `_run_within_limits` checks for all.
    `bulk` checks bad_value for its `change` and then, item by item,
    everything that the command in `change` checks.
    """

    def __init__(self):
        self._items = {}
        self._users = {}  # name: role
        self._limits = {}  # name: how many items may be doing, or None
        self._sprints = {}  # name: capacity in hours
        self._closed_sprints = set()  # their names
        self._protected = False
        self._watches = set()  # pairs of item number and user name
        # Numbers of archived items whose assignee has been removed.
        self._left_behind = set()
        self._journal = Journal()
        self._inbox = Inbox()
        self._commands = {
            "create": self._create,
            "show": self._show,
            "start": self._start,
            "close": self._close,
            "reopen": self._reopen,
            "list": self._list,
            "set_priority": self._set_priority,
            "journal": self._read_journal,
            "edit": self._edit,
            "add_label": self._add_label,
            "remove_label": self._remove_label,
            "rename_label": self._rename_label,
            "add_user": self._add_user,
            "remove_user": self._remove_user,
            "assign": self._assign,
            "block": self._block,
            "unblock": self._unblock,
            "set_parent": self._set_parent,
            "search": self._search,
            "archive": self._archive,
            "unarchive": self._unarchive,
            "set_estimate": self._set_estimate,
            "load": self._load,
            "set_role": self._set_role,
            "protect": self._protect,
            "set_limit": self._set_limit,
            "merge": self._merge,
            "bulk": self._bulk,
            "add_sprint": self._add_sprint,
            "plan": self._plan,
            "sprint": self._show_sprint,
            "close_sprint": self._close_sprint,
            "watch": self._watch,
            "unwatch": self._unwatch,
            "inbox": self._read_inbox,
        }
        # Commands that only read and answer with a list: the lists' fields.
        # Each of them accepts `first`.
        self._listings = {
            "show": ("labels", "blocked_by"),
            "list": ("items",),
            "journal": ("entries",),
            "search": ("items",),
            "sprint": ("items",),
            "inbox": ("notices",),
        }

    def answer(self, command):
        try:
            return {"ok": True, **self._run(command)}
        except Refused as refusal:
            return {"ok": False, "error": str(refusal), **refusal.fields}

    def _run(self, command):
        name = command["do"]
        handler = self._commands.get(name)
        if handler is None:
            raise Refused("unknown_command")
        self._check_allowed(name, command)
        listed = self._listings.get(name, ()) if "first" in command else ()
        # Checked before the handler runs, so bad_value precedes its errors.
        first = _whole(command["first"], 1) if listed else None
        giver = self._giver(name, command)
        fields = self._journaled(handler, command, giver)
        return {**fields, **{key: fields[key][:first] for key in listed}}

    def _check_allowed(self, name, command):
        """While protection is on, refuses who may not give the command."""
        if not self._protected or name in READ_ONLY:
            return
        by = command.get("by")
        role = None if by is None else self._users.get(by.strip())
        allowed = ROLES if name in OPEN_TO_GUESTS else (MEMBER,)
        if role not in allowed:
            raise Refused("not_allowed")

    def _giver(self, name, command):
        """The name of the user who gives the command, or None."""
        try:
            return self._user_or_nobody(command.get("by"))
        except Refused:
            self._refuse_earlier_errors(name, command)
            raise

    def _refuse_earlier_errors(self, name, command):
        """Refuses with an error of the command that precedes unknown_user."""
        try:
            # A trial on a copy, so that nothing changes.
            copy.deepcopy(self)._commands[name](command)
        except Refused as refusal:
            # One with further fields is from `bulk`, which has checked the
            # order for the item it names.
            if str(refusal) in BEFORE_UNKNOWN_USER or refusal.fields:
                raise

    def _journaled(self, handler, command, giver):
        """Runs a command; journals its changes and tells the watchers."""
        before = self._views()
        fields = self._run_within_limits(handler, command)
        written = self._journal.record(before, self._views(), giver)
        self._inbox.deliver(written, self._watches, giver)
        return fields

    def _run_within_limits(self, handler, command):
        """Runs a command and takes its changes back if too much.

        Only what `_kept_on_refusal` keeps is taken back: a command that
        can be refused here must change nothing else.
        """
        with self._kept_on_refusal() as saved:
            fields = handler(command)
            self._reopen_wholes()
            self._check_limits(saved)
        return fields

    @contextmanager
    def _kept_on_refusal(self):
        """Puts back on refusal what commands on items can change.

        That is the items, closed sprints, watches and who was left behind.

        Gives the copy of the items as they were.
        """
        saved = copy.deepcopy(self._items)
        closed, watches = set(self._closed_sprints), set(self._watches)
        left_behind = set(self._left_behind)
        try:
            yield saved
        except Refused:
            self._items, self._closed_sprints = saved, closed
            self._watches, self._left_behind = watches, left_behind
            raise

    def _check_limits(self, earlier):
        """Refuses what raised a total that is then above its limit."""
        if self._raises_above(_doing_counts, self._limits, earlier):
            raise Refused("too_much_work")
        if self._raises_above(_sprint_hours, self._sprints, earlier):
            raise Refused("sprint_full")

    def _raises_above(self, totals, limits, earlier):
        """Whether a total is higher than before and above its limit.

        `totals` adds up items by a key, `limits` gives the limit of a key;
        a key without one, or with None, has no limit.
        """
        now = totals(self._items.values())
        raised = now - totals(earlier.values())
        return any(
            limits.get(key) is not None and now[key] > limits[key]
            for key in raised
        )

    def _reopen_wholes(self):
        """Opens every done item that has a part, at any depth, not done."""
        for item in self._items.values():
            if item.state != DONE:
                self._reopen_above(item)

    def _reopen_above(self, part):
        for whole in self._wholes(part):
            if whole.state == DONE:
                whole.state = OPEN

    def _wholes(self, item):
        """The items it is a part of, from its parent all the way up."""
        while item.parent is not None:
            item = self._items[item.parent]
            yield item

    def _views(self):
        return {number: _view(item) for number, item in self._items.items()}

    def _find(self, number):
        if number not in self._items:
            raise Refused("unknown_item")
        return self._items[number]

    def _find_active(self, number):
        """Like `_find`, for a command that an archived item refuses."""
        item = self._find(number)
        self._refuse_archived(item)
        return item

    def _refuse_archived(self, *items):
        if any(item.archived for item in items):
            raise Refused("archived")

    def _find_user(self, name):
        """The name of the existing user that `name` stands for."""
        user = name.strip()
        if user not in self._users:
            raise Refused("unknown_user")
        return user

    def _user_or_nobody(self, name):
        """Like `_find_user`, but None, meaning nobody, stays None."""
        return None if name is None else self._find_user(name)

    def _find_sprint(self, name):
        """The name of the open sprint that `name` stands for.

        A closed sprint is unknown to every command that looks it up here.
        """
        sprint = self._find_any_sprint(name)
        if sprint in self._closed_sprints:
            raise Refused("unknown_sprint")
        return sprint

    def _find_any_sprint(self, name):
        """Like `_find_sprint`, but a closed sprint is found too."""
        sprint = name.strip()
        if sprint not in self._sprints:
            raise Refused("unknown_sprint")
        return sprint

    def _sprint_or_none(self, name):
        """Like `_find_sprint`, but None, meaning no sprint, stays None."""
        return None if name is None else self._find_sprint(name)

    def _create(self, command):
        title = _text(command["title"])
        parent = self._parent_number(command.get("parent"))
        if parent is not None:
            self._check_can_take_part(self._items[parent], OPEN)
        number = len(self._items) + 1
        self._items[number] = Item(number, title, parent=parent)
        return {"item": number}

    def _show(self, command):
        return _view(self._find(command["item"]))

    def _start(self, command):
        return self._move(command["item"], (OPEN,), DOING)

    def _close(self, command):
        return self._move(command["item"], (OPEN, DOING), DONE)

    def _reopen(self, command):
        return self._move(command["item"], (DONE,), OPEN)

    def _move(self, number, sources, target):
        item = self._find_active(number)
        if target == OPEN:
            # Reopening it would also reopen the done items above it.
            self._refuse_archived(*self._wholes(item))
        if item.state not in sources:
            raise Refused("wrong_state")
        if target == DONE and self._is_waiting(item):
            raise Refused("blocked")
        if target == DONE and self._has_open_parts(item):
            raise Refused("open_parts")
        item.state = target
        return {}

    def _edit(self, command):
        title = _text(command["title"])
        self._find_active(command["item"]).title = title
        return {}

    def _add_label(self, command):
        label = _new_name(_label(command["label"]))
        item = self._find_active(command["item"])
        item.labels = sorted({*item.labels, label})
        return {}

    def _remove_label(self, command):
        label = _label(command["label"])
        item = self._find_active(command["item"])
        item.labels = [kept for kept in item.labels if kept != label]
        return {}

    def _rename_label(self, command):
        old = _label(command["label"])
        new = _new_name(_label(command["name"]))
        for item in self._unarchived_meeting([_has_label(old)]):
            item.labels = _replaced(item.labels, old, new)
        return {}

    def _set_priority(self, command):
        priority = _whole(command["priority"], 1, 5)
        item = self._find_active(command["item"])
        before, item.priority = item.priority, priority
        return {"before": before}

    def _set_estimate(self, command):
        hours = _whole(command["hours"], 0)
        item = self._find_active(command["item"])
        before, item.estimate = item.estimate, hours
        return {"before": before}

    def _load(self, command):
        user = self._user_or_nobody(command["user"])
        unfinished = _unfinished(self._items.values())
        theirs = list(filter(_assigned_to(user), unfinished))
        hours = _hours(theirs)
        share = _percentage(hours, _hours(unfinished))
        return {"hours": hours, "count": len(theirs), "share": share}

    def _add_user(self, command):
        user = _new_name(_text(command["user"]))
        if user in self._users:
            raise Refused("exists")
        self._users[user] = MEMBER
        return {}

    def _remove_user(self, command):
        user = self._find_user(command["user"])
        self._unassign(user)
        self._watches = {pair for pair in self._watches if pair[1] != user}
        self._inbox.forget(user)
        self._limits.pop(user, None)
        del self._users[user]
        return {}

    def _unassign(self, user):
        """Assigns the user's items to nobody; archived ones stay as is."""
        for item in filter(_assigned_to(user), self._items.values()):
            if item.archived:
                self._left_behind.add(item.item)
            else:
                item.assignee = None

    def _add_sprint(self, command):
        capacity = _whole(command["capacity"], 0)
        sprint = _new_name(_text(command["sprint"]))
        if sprint in self._sprints:
            raise Refused("exists")
        self._sprints[sprint] = capacity
        return {}

    def _plan(self, command):
        item = self._find(command["item"])
        sprint = self._sprint_or_none(command["sprint"])
        self._refuse_archived(item)
        item.sprint = sprint
        return {}

    def _close_sprint(self, command):
        name, into = command["sprint"], command["into"]
        if into is not None and into.strip() == name.strip():
            raise Refused("bad_value")
        sprint = self._find_sprint(name)
        target = self._sprint_or_none(into)
        unfinished = _unfinished(self._items.values())
        for item in filter(_in_sprint(sprint), unfinished):
            item.sprint = target
        self._closed_sprints.add(sprint)
        return {}

    def _show_sprint(self, command):
        sprint = self._find_any_sprint(command["sprint"])
        members = self._unarchived_meeting([_in_sprint(sprint)])
        done = sum(item.state == DONE for item in members)
        return {
            "items": _item_list(members),
            "hours": _hours(_unfinished(members)),
            "progress": _percentage(done, len(members)),
        }

    def _set_role(self, command):
        role = command["role"]
        if role not in ROLES:
            raise Refused("bad_value")
        user = self._find_user(command["user"])
        before, self._users[user] = self._users[user], role
        return {"before": before}

    def _set_limit(self, command):
        value = command["limit"]
        limit = None if value is None else _whole(value, 0)
        user = self._find_user(command["user"])
        before = self._limits.get(user)
        self._limits[user] = limit
        return {"before": before}

    def _protect(self, command):
        self._protected = command["on"]
        return {}

    def _assign(self, command):
        item = self._find(command["item"])
        user = self._user_or_nobody(command["user"])
        self._refuse_archived(item)
        item.assignee = user
        return {}

    def _block(self, command):
        item = self._find(command["item"])
        blocker = self._find(command["blocker"])
        self._refuse_archived(item, blocker)
        if blocker.item not in item.blocked_by:
            self._check_new_blocker(item, blocker)
            item.blocked_by = sorted([*item.blocked_by, blocker.item])
        return {}

    def _check_new_blocker(self, item, blocker):
        if item.state == DONE:
            raise Refused("wrong_state")
        if self._leads_to(blocker.item, item.item):
            raise Refused("cycle")

    def _unblock(self, command):
        item = self._find(command["item"])
        blocker = self._find(command["blocker"])
        self._refuse_archived(item, blocker)
        item.blocked_by = [n for n in item.blocked_by if n != blocker.item]
        return {}

    def _set_parent(self, command):
        item = self._find(command["item"])
        parent = self._parent_number(command["parent"])
        self._refuse_archived(item)
        if parent is not None:
            self._check_new_parent(item, self._items[parent])
        before, item.parent = item.parent, parent
        return {"before": before}

    def _parent_number(self, value):
        """The number of the existing item that `value` names, or None."""
        return None if value is None else self._find(value).item

    def _check_new_parent(self, item, parent):
        self._check_can_take_part(parent, item.state)
        if item is parent or item in self._wholes(parent):
            raise Refused("cycle")

    def _check_can_take_part(self, whole, state):
        """Refuses a new part in `state` if `whole` would have to change."""
        self._refuse_archived(whole)
        if state != DONE:
            self._refuse_archived(*self._wholes(whole))

    def _archive(self, command):
        item = self._find_active(command["item"])
        if item.state != DONE:
            raise Refused("wrong_state")
        item.archived = True
        return {}

    def _unarchive(self, command):
        item = self._find(command["item"])
        if not item.archived:
            raise Refused("wrong_state")
        item.archived = False
        if item.item in self._left_behind:
            # Its assignee is gone; a new user of that name must not get it.
            self._left_behind.remove(item.item)
            item.assignee = None
        return {}

    def _merge(self, command):
        if command["item"] == command["into"]:
            raise Refused("bad_value")
        item = self._find(command["item"])
        into = self._find(command["into"])
        parts, waiters = self._parts(item), self._waiters(item)
        # Parts and waiters are changed, though the command does not name them.
        self._refuse_archived(item, into, *parts, *waiters)
        self._check_can_merge(item, into)
        into.labels = sorted({*into.labels, *item.labels})
        for part in parts:
            part.parent = into.item
        for waiter in waiters:
            waiter.blocked_by = _replaced(
                waiter.blocked_by, item.item, into.item)
        # Without blockers and parts, nothing keeps it from being done.
        item.blocked_by = []
        item.state = DONE
        return {}

    def _check_can_merge(self, item, into):
        if DONE in (item.state, into.state):
            raise Refused("wrong_state")
        # `into` would wait for itself, or be a part of itself.
        if self._leads_to(into.item, item.item) or item in self._wholes(into):
            raise Refused("cycle")

    def _watch(self, command):
        self._watches.add(self._watch_named(command))
        return {}

    def _unwatch(self, command):
        self._watches.discard(self._watch_named(command))
        return {}

    def _watch_named(self, command):
        """The pair of item number and user that the command names."""
        item = self._find(command["item"])
        user = self._find_user(command["user"])
        self._refuse_archived(item)
        return item.item, user

    def _read_inbox(self, command):
        user = self._find_user(command["user"])
        return {"notices": self._inbox.notices(user)}

    def _bulk(self, command):
        """Gives the command in `change` for each of the `items`."""
        change = command["change"]
        if change["do"] not in ITEM_COMMANDS:
            raise Refused("bad_value")
        by = command.get("by")
        with self._kept_on_refusal():
            for number in command["items"]:
                self._run_for_item({**change, "item": number, "by": by})
        return {}

    def _run_for_item(self, command):
        """Runs one command of `bulk`; a refusal names its item."""
        name = command["do"]
        try:
            self._giver(name, command)
            self._run_within_limits(self._commands[name], command)
        except Refused as refusal:
            raise Refused(str(refusal), item=command["item"]) from refusal

    def _parts(self, whole):
        """The items that are directly parts of it."""
        items = self._items.values()
        return [part for part in items if part.parent == whole.item]

    def _waiters(self, blocker):
        """The items that wait for it directly."""
        items = self._items.values()
        return [item for item in items if blocker.item in item.blocked_by]

    def _has_open_parts(self, whole):
        return any(part.state != DONE for part in self._parts(whole))

    def _leads_to(self, start, goal):
        """Whether `start` is `goal` or waits for it, also over other items."""
        pending, seen = [start], set()
        while pending:
            number = pending.pop()
            if number not in seen:
                seen.add(number)
                pending.extend(self._items[number].blocked_by)
        return goal in seen

    def _is_waiting(self, item):
        """Whether the item waits for an item that is not done."""
        return any(self._items[n].state != DONE for n in item.blocked_by)

    def _read_journal(self, command):
        number = self._find(command["item"]).item
        return {"entries": self._journal.entries(number)}

    def _list(self, command):
        tests = [_in_state(command["state"])] if "state" in command else []
        return {"items": self._items_meeting(tests)}

    def _search(self, command):
        # The user is looked up last, so bad_value precedes unknown_user.
        tests = []
        if "text" in command:
            tests.append(_title_contains(command["text"]))
        if "label" in command:
            tests.append(_has_label(_label(command["label"])))
        if "state" in command:
            tests.append(_in_state(command["state"]))
        if "assignee" in command:
            user = self._user_or_nobody(command["assignee"])
            tests.append(_assigned_to(user))
        return {"items": self._items_meeting(tests)}

    def _items_meeting(self, tests):
        """The list of the unarchived items that pass every test."""
        return _item_list(self._unarchived_meeting(tests))

    def _unarchived_meeting(self, tests):
        return [
            item
            for item in self._items.values()
            if not item.archived and all(test(item) for test in tests)
        ]


def _replaced(values, old, new):
    """The values with `new` in place of `old`: sorted, each one once."""
    return sorted(set(values) - {old} | {new})


def _title_contains(text):
    wanted = text.casefold()
    return lambda item: wanted in item.title.casefold()


def _has_label(label):
    return lambda item: label in item.labels


def _in_state(state):
    """The test for a `state` condition, which must name a state."""
    if state not in STATES:
        raise Refused("bad_value")
    return lambda item: item.state == state


def _assigned_to(user):
    return lambda item: item.assignee == user


def _in_sprint(sprint):
    return lambda item: item.sprint == sprint


def _doing_counts(items):
    """How many items each user has in doing; nobody is not a user."""
    return Counter(
        item.assignee
        for item in items
        if item.state == DOING and item.assignee is not None
    )


def _unfinished(items):
    """The items whose hours count: those not done."""
    return [item for item in items if item.state != DONE]


def _hours(items):
    return sum(item.estimate for item in items)


def _sprint_hours(items):
    """The hours in each sprint; those of no sprint stand under None."""
    unfinished = _unfinished(items)
    return Counter({
        sprint: _hours(filter(_in_sprint(sprint), unfinished))
        for sprint in {item.sprint for item in unfinished}
    })


def _percentage(part, whole):
    """Rounded down; of nothing it is 100."""
    return part * 100 // whole if whole else 100


def _whole(value, low, high=float("inf")):
    """The value as a whole number from low to high; 2.0 counts, true not."""
    is_number = type(value) in (int, float)
    if not (is_number and low <= value <= high and value % 1 == 0):
        raise Refused("bad_value")
    return int(value)


def _text(value):
    """The text without the white space around it; it must not be empty."""
    text = value.strip()
    if not text:
        raise Refused("bad_value")
    return text


def _label(value):
    """A label in the form every command uses: trimmed and in lower case."""
    return _text(value).lower()


def _new_name(name):
    """A name under which something is added; it has a length limit."""
    if len(name) > MAX_NAME_LENGTH:
        raise Refused("bad_value")
    return name


def _view(item):
    """What `show` gives for an item: a copy of all its fields."""
    return asdict(item)


def _item_list(items):
    """The form of every list of items in an answer: sorted and summarized."""
    ordered = sorted(items, key=lambda item: (-item.priority, item.item))
    return [_summary(item) for item in ordered]


def _summary(item):
    return {
        "item": item.item,
        "title": item.title,
        "state": item.state,
        "priority": item.priority,
    }
