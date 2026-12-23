"""Work items kept in memory, and the commands that act on them.

Every command may carry `by`, the user who gives it. `execute` reads it and,
while protection is on, refuses with not_allowed, directly after
unknown_command, unless a member gives the command. A handler marked
`@_only_reads` is open to everyone, one marked `@_open_to_guests` to guests
too. Every other handler is protected without doing anything for it.

`bulk` gives a command for several items, each as if it were given alone, and
takes all of them back if one is refused. It accepts every command that is
neither marked `@_only_reads` nor `@_without_item`, so a handler whose command
has no field `item` must carry the latter mark.

A command handler checks in the order bad_value, unknown_item, unknown_user,
unknown_sprint, exists, wrong_state, cycle, and changes nothing before all of
its checks have passed. The last errors, blocked, then open_parts, then
too_much_work, then sprint_full, are not for a handler to check: `execute` takes back what a command did to the items if it
moved a blocked item to `done`, moved an item to `done` that has a
part that is not done, raised the number of a user's items that are `doing` to
more than the limit of that user, or raised the hours in a sprint to more than
its capacity. It then takes back what the command did to the sprints and to
who watches what, too. A handler that changes more than these and the items must
see to the rest itself.

A closed sprint is not among `_sprints`, so that it is unknown to every command
that `_check_sprint` serves. Only `sprint`, which shows it, and `add_sprint`,
to which its name is taken, look at `_all_sprints`.

The error archived comes directly before wrong_state, and no handler checks it:
`execute` gives it if a command names an archived item (that is, reads it with
`_find`) or would change one. A handler that may refuse before it has changed
items it does not name tells `_note_archived` about them. Only a handler marked
`@_takes_archived` is exempt.

No handler has to see to parts either: after every command, `execute` opens each
done item that has a part that is not done, and all items it is a part of.
An archived item keeps the name of a removed user as its assignee. It is noted
in `_left_by_removed`, so that `unarchive` assigns it to nobody: a new user of
that name gets nothing of the old one.

A handler that only reads and answers with a list is marked `@_takes_first`.

Rules for every answer:
- A command named `set_...` answers with `before`, the value that was valid
  until then (see `_replace`).
- A percentage is a whole number, rounded down; when there is nothing of which
  it could be a part, it is 100 (see `_percentage`).
- Estimated hours are summed, and held against limits, only as `_hours` gives
  them: those of done items count nowhere.
- A list of items is built by `_item_list`.
- Archived items are in no list, search, count or sum: `_item_list` leaves them
  out, and whatever counts or sums items takes them through `_present`.
- A label that a command carries is read with `_label_of`.
- A user that a command carries is read with `_user_of`.
- A list of things that happened begins with what the last command did.

The journal needs nothing from a handler: `execute` compares what `show` gives
for every item before and after each command, and notes `by`. Nor do the
inboxes: `execute` delivers what one command has written to the journal, all of
a `bulk` at once.
"""

import collections
import copy
import functools

from inbox import Inboxes
from journal import Journal

STATES = ("open", "doing", "done")
PRIORITIES = range(1, 6)  # 5 is the most urgent.
DEFAULT_PRIORITY = 3
ROLES = ("guest", "member")
DEFAULT_ROLE = "member"
# What a handler may refuse with although `archived` comes first.
ERRORS_AFTER_ARCHIVED = ("wrong_state", "cycle")


class Refused(Exception):
    """A command that is refused; the message is its error code.

    `fields` are what the answer carries besides the error.
    """

    def __init__(self, error, **fields):
        super().__init__(error)
        self.fields = fields


def _takes_first(handler):
    """Let the command carry `first`, which cuts the lists in its answer."""

    @functools.wraps(handler)
    def handle(tracker, command):
        first = _first_of(command)
        answer = handler(tracker, command)
        return {
            name: value[:first] if isinstance(value, list) else value
            for name, value in answer.items()
        }

    return handle


def _takes_archived(handler):
    """Let the command name, and change, archived items."""
    handler.takes_archived = True
    return handler


def _only_reads(handler):
    """Let everyone give the command, also while protection is on."""
    handler.only_reads = True
    return handler


def _open_to_guests(handler):
    """Let guests give the command while protection is on."""
    handler.open_to_guests = True
    return handler


def _without_item(handler):
    """Keep `bulk` from giving a command that has no field `item`."""
    handler.without_item = True
    return handler


def _gives_commands(handler):
    """Let the handler take `by` and carry out, and note, commands itself.

    Like `_perform`, it returns its answer and what it wrote to the journal.
    """
    handler.gives_commands = True
    return handler


def _first_of(command):
    """The checked `first` of a command, or None if it carries none."""
    if "first" not in command:
        return None
    first = command["first"]
    if not _is_whole_number(first) or first < 1:
        raise Refused("bad_value")
    return first


def _title_of(command):
    """The checked title of a command."""
    return _text_of(command, "title")


def _label_of(command, name="label"):
    """A checked label of a command, in the form in which it is kept."""
    return _text_of(command, name).lower()


def _user_of(command, name="user"):
    """The checked user name that a command carries under `name`."""
    return _text_of(command, name)


def _name_or_none_of(command, name="user"):
    """Like `_user_of`, but None if the command names nobody with null."""
    if _is_null(command, name):
        return None
    return _user_of(command, name)


def _giver_of(command):
    """The checked `by` of a command, or None if it carries none."""
    return _name_or_none_of(command, "by") if "by" in command else None


def _role_of(command):
    """The checked role of a command."""
    role = command.get("role")
    if role not in ROLES:
        raise Refused("bad_value")
    return role


def _switch_of(command):
    """The checked `on` of a command."""
    on = command.get("on")
    if not isinstance(on, bool):
        raise Refused("bad_value")
    return on


def _state_of(command):
    """The checked state of a command."""
    state = command.get("state")
    if state not in STATES:
        raise Refused("bad_value")
    return state


def _numbers_of(command):
    """The checked item numbers that a command carries under `items`."""
    numbers = command.get("items")
    if not isinstance(numbers, list) or not all(map(_is_whole_number, numbers)):
        raise Refused("bad_value")
    return numbers


def _parent_of(command):
    """The checked parent of a command, or None if it names none with null."""
    if _is_null(command, "parent"):
        return None
    parent = command.get("parent")
    if not _is_whole_number(parent):
        raise Refused("bad_value")
    return parent


def _limit_of(command):
    """The checked limit of a command, or None if it sets none with null."""
    if _is_null(command, "limit"):
        return None
    return _amount_of(command, "limit")


def _amount_of(command, name):
    """A whole number of a command that is at least 0."""
    amount = command.get(name)
    if not _is_whole_number(amount) or amount < 0:
        raise Refused("bad_value")
    return amount


def _is_null(command, name):
    """Whether a command carries `name` with the value null."""
    return name in command and command[name] is None


def _text_of(command, name):
    """A text of a command without the white space around it, never empty."""
    value = command.get(name)
    if not isinstance(value, str) or not value.strip():
        raise Refused("bad_value")
    return value.strip()


def _is_whole_number(value):
    # type() rather than isinstance(): true and false are not numbers here.
    return type(value) is int


def _title_condition(command):
    text = _text_of(command, "text").casefold()
    return lambda item: text in item["title"].casefold()


def _label_condition(command):
    label = _label_of(command)
    return lambda item: label in item["labels"]


def _state_condition(command):
    state = _state_of(command)
    return lambda item: item["state"] == state


def _assignee_condition(command):
    user = _name_or_none_of(command, "assignee")
    return lambda item: item["assignee"] == user


# By the field of a command: what makes the test that an item has to pass.
SEARCH_CONDITIONS = {
    "text": _title_condition,
    "label": _label_condition,
    "state": _state_condition,
    "assignee": _assignee_condition,
}


class Tracker:
    def __init__(self):
        self._items = {}
        self._users = {}  # The role of each user, by name.
        self._protected = False
        self._limits = {}  # By user; None or no entry stands for no limit.
        # Numbers of the archived items whose assignee has been removed.
        self._left_by_removed = set()
        self._sprints = {}  # The capacity in hours of each open sprint, by name.
        self._closed_sprints = {}  # The same for each closed sprint.
        self._journal = Journal()
        self._watchers = {}  # The users who watch each item, by number.
        self._inboxes = Inboxes()
        self._names_archived = False  # Whether the current command does.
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

    def execute(self, command):
        """Carry out one command and return its answer."""
        try:
            handler = self._commands.get(command["do"])
            if handler is None:
                raise Refused("unknown_command")
            self._check_allowed(command, handler)
            by = _giver_of(command)
            if getattr(handler, "gives_commands", False):
                answer, written = handler(command, by)
            else:
                answer, written = self._perform(handler, command, by)
            self._inboxes.deliver(written, self._watchers, by)
            return {"ok": True, **answer}
        except Refused as refusal:
            return {"ok": False, "error": str(refusal), **refusal.fields}

    def _perform(self, handler, command, by):
        """Carry out a command that is allowed, and note what it changed.

        Returns the answer and what has been written to the journal.
        """
        before = self._views()
        answer = self._carry_out(handler, command, before)
        written = self._journal.record(before, self._views(), by)
        return answer, written

    def _check_allowed(self, command, handler):
        """Refuse a command that protection keeps its giver from."""
        if not self._protected or getattr(handler, "only_reads", False):
            return
        allowed = ROLES if getattr(handler, "open_to_guests", False) else ("member",)
        if self._role_of_giver(command) not in allowed:
            raise Refused("not_allowed")

    def _role_of_giver(self, command):
        """The role of the user in `by`, or None if that names no user."""
        try:
            return self._users.get(_user_of(command, "by"))
        except Refused:
            return None

    def _views(self):
        """What `show` gives for every item, by number."""
        return {number: _view(item) for number, item in self._items.items()}

    def _carry_out(self, handler, command, before):
        """Let the handler act, then see to all that it need not check."""
        exempt = getattr(handler, "takes_archived", False)
        self._names_archived = False
        # What a handler may change besides the items; no value is changed in place.
        saved = {
            name: dict(getattr(self, name))
            for name in ("_sprints", "_closed_sprints", "_watchers")
        }
        try:
            answer = handler(command)
        except Refused as refusal:
            too_late = str(refusal) in ERRORS_AFTER_ARCHIVED
            if too_late and self._names_archived and not exempt:
                raise Refused("archived") from refusal
            raise
        try:
            self._settle(before, exempt)
        except Refused:
            vars(self).update(saved)
            raise
        return answer

    def _settle(self, before, exempt):
        """Open what is no longer done, or refuse and take the command back.

        `before` holds the items as they were and takes their place again if
        the command is refused. `exempt` says that archived does not apply.
        """
        closed = self._moved_to_done(before)
        self._reopen_unfinished()
        try:
            if not exempt:
                self._check_archived(before)
            self._check_work(before, closed)
        except Refused:
            self._items = before
            raise

    def _check_archived(self, before):
        """Refuse a command that names or has changed an archived item."""
        if self._names_archived or self._changes_archived(before):
            raise Refused("archived")

    def _check_work(self, before, closed):
        """Refuse work that a command must not finish or pile up.

        `closed` are the items that it moved to done.
        """
        if any(self._is_blocked(item) for item in closed):
            raise Refused("blocked")
        # Only a part that is not done can have opened one of these.
        if any(item["state"] != "done" for item in closed):
            raise Refused("open_parts")
        if self._overloads(before):
            raise Refused("too_much_work")
        if self._overfills(before):
            raise Refused("sprint_full")

    def _overloads(self, before):
        """Whether a user now has more `doing` than before and than allowed."""
        was = _doing_counts(before.values())
        return any(
            count > was[user] and self._is_over_limit(user, count)
            for user, count in _doing_counts(self._items.values()).items()
        )

    def _overfills(self, before):
        """Whether a sprint now has more hours than before and than it holds."""
        return any(
            _hours(_in_sprint(self._items.values(), sprint))
            > max(capacity, _hours(_in_sprint(before.values(), sprint)))
            for sprint, capacity in self._all_sprints().items()
        )

    def _is_over_limit(self, user, count):
        """Whether `count` items at a time are too many for the user."""
        limit = self._limits.get(user)
        return limit is not None and count > limit

    def _changes_archived(self, before):
        """Whether an item that was archived is not as it was."""
        return any(
            fields["archived"] and self._items.get(number) != fields
            for number, fields in before.items()
        )

    def _moved_to_done(self, before):
        """The items that have changed their state to done."""
        return [
            item
            for number, item in self._items.items()
            if item["state"] == "done"
            and before.get(number, {}).get("state") != "done"
        ]

    def _reopen_unfinished(self):
        """Open each done item with a part that is not done, and all above it."""
        wholes_done_too_early = [
            item["parent"]
            for item in self._items.values()
            if item["state"] != "done"
            and item["parent"] is not None
            and self._items[item["parent"]]["state"] == "done"
        ]
        for number in wholes_done_too_early:
            for item in self._with_wholes(number):
                item["state"] = "open"

    def _with_wholes(self, number):
        """Item `number` and all items it is a part of, from the bottom up."""
        while number is not None:
            item = self._items[number]
            yield item
            number = item["parent"]

    def _is_blocked(self, item):
        """Whether the item waits for an item that is not done."""
        return any(
            self._items[number]["state"] != "done" for number in item["blocked_by"]
        )

    @_open_to_guests
    @_without_item
    def _create(self, command):
        title = _title_of(command)
        parent = _parent_of(command) if "parent" in command else None
        if parent is not None:
            self._find(command, "parent")
        number = len(self._items) + 1
        self._items[number] = {
            "item": number,
            "title": title,
            "state": "open",
            "priority": DEFAULT_PRIORITY,
            "labels": [],
            "assignee": None,
            "blocked_by": [],
            "parent": parent,
            "archived": False,
            "estimate": 0,
            "sprint": None,
        }
        return {"item": number}

    @_only_reads
    @_takes_archived
    def _show(self, command):
        return _view(self._find(command))

    def _start(self, command):
        return self._change_state(command, ("open",), "doing")

    def _close(self, command):
        return self._change_state(command, ("open", "doing"), "done")

    def _reopen(self, command):
        return self._change_state(command, ("done",), "open")

    @_only_reads
    @_takes_first
    def _list(self, command):
        items = self._items.values()
        if "state" in command:
            items = filter(_state_condition(command), items)
        return {"items": _item_list(items)}

    @_only_reads
    @_takes_first
    def _search(self, command):
        conditions = [
            condition_of(command)
            for name, condition_of in SEARCH_CONDITIONS.items()
            if name in command
        ]
        if "assignee" in command:
            self._check_user(_name_or_none_of(command, "assignee"))
        items = [
            item
            for item in self._items.values()
            if all(passes(item) for passes in conditions)
        ]
        return {"items": _item_list(items)}

    def _set_priority(self, command):
        priority = command.get("priority")
        if not _is_whole_number(priority) or priority not in PRIORITIES:
            raise Refused("bad_value")
        return self._replace(command, "priority", priority)

    def _set_estimate(self, command):
        hours = _amount_of(command, "hours")
        return self._replace(command, "estimate", hours)

    @_only_reads
    def _load(self, command):
        user = _user_of(command)
        self._check_user(user)
        items = self._items.values()
        assigned = [item for item in items if item["assignee"] == user]
        hours = _hours(assigned)
        return {
            "hours": hours,
            "count": len(_unfinished(assigned)),
            "share": _percentage(hours, _hours(items)),
        }

    def _edit(self, command):
        title = _title_of(command)
        self._find(command)["title"] = title
        return {}

    def _add_label(self, command):
        label = _label_of(command)
        item = self._find(command)
        item["labels"] = sorted({*item["labels"], label})
        return {}

    def _remove_label(self, command):
        label = _label_of(command)
        item = self._find(command)
        item["labels"] = [kept for kept in item["labels"] if kept != label]
        return {}

    @_without_item
    def _rename_label(self, command):
        old = _label_of(command)
        new = _label_of(command, "name")
        for item in _present(self._items.values()):
            item["labels"] = sorted(
                {new if label == old else label for label in item["labels"]}
            )
        return {}

    @_without_item
    def _add_user(self, command):
        user = _user_of(command)
        if user in self._users:
            raise Refused("exists")
        self._users[user] = DEFAULT_ROLE
        return {}

    @_without_item
    def _remove_user(self, command):
        user = _user_of(command)
        self._check_user(user)
        self._unassign_all(user)
        self._watchers = {
            number: watchers - {user} for number, watchers in self._watchers.items()
        }
        self._inboxes.forget(user)
        self._limits.pop(user, None)
        del self._users[user]
        return {}

    def _unassign_all(self, user):
        """Assign the items of the user to nobody, but note archived ones."""
        for number, item in self._items.items():
            if item["assignee"] != user:
                continue
            if item["archived"]:
                self._left_by_removed.add(number)
            else:
                item["assignee"] = None

    @_without_item
    def _set_role(self, command):
        user = _user_of(command)
        role = _role_of(command)
        self._check_user(user)
        before, self._users[user] = self._users[user], role
        return {"before": before}

    @_without_item
    def _protect(self, command):
        self._protected = _switch_of(command)
        return {}

    @_without_item
    def _set_limit(self, command):
        user = _user_of(command)
        limit = _limit_of(command)
        self._check_user(user)
        before, self._limits[user] = self._limits.get(user), limit
        return {"before": before}

    @_without_item
    def _add_sprint(self, command):
        sprint = _text_of(command, "sprint")
        capacity = _amount_of(command, "capacity")
        if sprint in self._all_sprints():
            raise Refused("exists")
        self._sprints[sprint] = capacity
        return {}

    def _plan(self, command):
        sprint = _name_or_none_of(command, "sprint")
        item = self._find(command)
        self._check_sprint(sprint)
        item["sprint"] = sprint
        return {}

    @_only_reads
    @_takes_first
    def _show_sprint(self, command):
        sprint = _text_of(command, "sprint")
        if sprint not in self._all_sprints():
            raise Refused("unknown_sprint")
        items = _present(_in_sprint(self._items.values(), sprint))
        done = len(items) - len(_unfinished(items))
        return {
            "items": _item_list(items),
            "hours": _hours(items),
            "progress": _percentage(done, len(items)),
        }

    @_without_item
    def _close_sprint(self, command):
        sprint = _text_of(command, "sprint")
        into = _name_or_none_of(command, "into")
        if sprint == into:
            raise Refused("bad_value")
        self._check_sprint(sprint)
        self._check_sprint(into)
        for item in _unfinished(_in_sprint(self._items.values(), sprint)):
            item["sprint"] = into
        self._closed_sprints[sprint] = self._sprints.pop(sprint)
        return {}

    def _assign(self, command):
        user = _name_or_none_of(command)
        item = self._find(command)
        self._check_user(user)
        item["assignee"] = user
        return {}

    def _block(self, command):
        item = self._find(command)
        blocker = self._find(command, "blocker")["item"]
        if blocker in item["blocked_by"]:
            return {}
        if item["state"] == "done":
            raise Refused("wrong_state")
        if self._waits_for(blocker, item["item"]):
            raise Refused("cycle")
        item["blocked_by"] = sorted([*item["blocked_by"], blocker])
        return {}

    def _unblock(self, command):
        item = self._find(command)
        blocker = self._find(command, "blocker")["item"]
        item["blocked_by"] = [kept for kept in item["blocked_by"] if kept != blocker]
        return {}

    def _set_parent(self, command):
        parent = _parent_of(command)
        number = self._find(command)["item"]
        if parent is not None:
            self._find(command, "parent")
            if self._is_or_is_part_of(parent, number):
                raise Refused("cycle")
        return self._replace(command, "parent", parent)

    def _archive(self, command):
        item = self._find(command)
        if item["state"] != "done":
            raise Refused("wrong_state")
        item["archived"] = True
        return {}

    @_takes_archived
    def _unarchive(self, command):
        item = self._find(command)
        if not item["archived"]:
            raise Refused("wrong_state")
        item["archived"] = False
        if item["item"] in self._left_by_removed:
            self._left_by_removed.remove(item["item"])
            item["assignee"] = None
        return {}

    @_open_to_guests
    def _watch(self, command):
        return self._change_watchers(command, frozenset.union)

    @_open_to_guests
    def _unwatch(self, command):
        return self._change_watchers(command, frozenset.difference)

    def _change_watchers(self, command, change):
        """Add or remove, as `change` does, the user among an item's watchers."""
        user = _user_of(command)
        number = self._find(command)["item"]
        self._check_user(user)
        watchers = self._watchers.get(number, frozenset())
        self._watchers[number] = change(watchers, {user})
        return {}

    @_only_reads
    @_takes_first
    def _read_inbox(self, command):
        user = _user_of(command)
        self._check_user(user)
        return {"notices": self._inboxes.notices(user)}

    def _merge(self, command):
        if command["item"] == command["into"]:
            raise Refused("bad_value")
        item = self._find(command)
        target = self._find(command, "into")
        if "done" in (item["state"], target["state"]):
            raise Refused("wrong_state")
        number, into = item["item"], target["item"]
        parts = self._parts_of(number)
        waiters = self._waiters_for(number)
        # They will change, so `archived` must come before `cycle` for them too.
        self._note_archived(*parts, *waiters)
        # A part of `item` that holds `into` would become a part of itself.
        if self._is_or_is_part_of(into, number) or self._waits_for_any(into, waiters):
            raise Refused("cycle")
        target["labels"] = sorted({*target["labels"], *item["labels"]})
        _move_parts(parts, into)
        _move_waits(waiters, number, into)
        item["blocked_by"] = []
        item["state"] = "done"
        return {}

    @_without_item
    @_gives_commands
    def _bulk(self, command, by):
        numbers = _numbers_of(command)
        change = command.get("change")
        handler = self._handler_for_items(change)
        saved = self._snapshot()
        written = []
        for number in numbers:
            try:
                _, new = self._perform(handler, {**change, "item": number}, by)
                written = new + written
            except Refused as refusal:
                vars(self).update(saved)
                raise Refused(str(refusal), item=number) from refusal
        return {}, written

    def _handler_for_items(self, change):
        """The handler of the command `change`, if `bulk` may give it."""
        do = change.get("do") if isinstance(change, dict) else None
        handler = self._commands.get(do) if isinstance(do, str) else None
        if handler is None or _is_barred_from_bulk(handler):
            raise Refused("bad_value")
        return handler

    def _snapshot(self):
        """A copy of all that commands can change, to go back to."""
        return copy.deepcopy(
            {name: value for name, value in vars(self).items() if name != "_commands"}
        )

    def _parts_of(self, number):
        """The items that are directly a part of item `number`."""
        return [item for item in self._items.values() if item["parent"] == number]

    def _waiters_for(self, number):
        """The items that wait directly for item `number`."""
        return [item for item in self._items.values() if number in item["blocked_by"]]

    def _is_or_is_part_of(self, number, whole):
        """Whether item `number` is `whole` or a part of it, maybe over others."""
        return any(item["item"] == whole for item in self._with_wholes(number))

    def _waits_for_any(self, number, others):
        """Whether item `number` is or waits for one of the items `others`."""
        return any(self._waits_for(number, other["item"]) for other in others)

    def _waits_for(self, number, other):
        """Whether item `number` is `other` or waits for it, maybe over others."""
        pending, seen = [number], set()
        while pending:
            current = pending.pop()
            if current == other:
                return True
            if current not in seen:
                seen.add(current)
                pending.extend(self._items[current]["blocked_by"])
        return False

    @_only_reads
    @_takes_archived
    @_takes_first
    def _read_journal(self, command):
        number = self._find(command)["item"]
        return {"entries": self._journal.entries(number)}

    def _find(self, command, name="item"):
        """The item whose number the command carries under `name`."""
        item = self._items.get(command[name])
        if item is None:
            raise Refused("unknown_item")
        self._note_archived(item)
        return item

    def _note_archived(self, *items):
        """Remember if the current command is about an archived item."""
        if any(item["archived"] for item in items):
            self._names_archived = True

    def _check_user(self, user):
        """Refuse a user that does not exist; None stands for nobody."""
        if user is not None and user not in self._users:
            raise Refused("unknown_user")

    def _all_sprints(self):
        """The capacity of each sprint, open or closed, by name."""
        return {**self._sprints, **self._closed_sprints}

    def _check_sprint(self, sprint):
        """Refuse a sprint that is not open; None stands for none."""
        if sprint is not None and sprint not in self._sprints:
            raise Refused("unknown_sprint")

    def _replace(self, command, field, value):
        """Set a field of an item and answer with the value it had."""
        item = self._find(command)
        before, item[field] = item[field], value
        return {"before": before}

    def _change_state(self, command, allowed, new):
        item = self._find(command)
        if item["state"] not in allowed:
            raise Refused("wrong_state")
        item["state"] = new
        return {}


def _is_barred_from_bulk(handler):
    """Whether a command only reads or has no field `item`."""
    marks = ("only_reads", "without_item")
    return any(getattr(handler, mark, False) for mark in marks)


def _move_parts(parts, whole):
    """Make the items `parts` parts of item `whole`."""
    for part in parts:
        part["parent"] = whole


def _move_waits(waiters, old, new):
    """Let the items `waiters` wait for item `new` instead of item `old`."""
    for waiter in waiters:
        waiter["blocked_by"] = sorted({*waiter["blocked_by"], new} - {old})


def _view(item):
    """All fields of an item as they are now, apart from later changes."""
    return copy.deepcopy(item)


def _item_list(items):
    """Items as every answer lists them: the most urgent first, then by number."""
    ordered = sorted(
        _present(items), key=lambda item: (-item["priority"], item["item"])
    )
    return [_summary(item) for item in ordered]


def _present(items):
    """The items that are not archived."""
    return [item for item in items if not item["archived"]]


def _unfinished(items):
    """The items that are neither done nor archived."""
    return [item for item in _present(items) if item["state"] != "done"]


def _in_sprint(items, sprint):
    """The items that are planned for the sprint."""
    return [item for item in items if item["sprint"] == sprint]


def _doing_counts(items):
    """How many items each user has `doing`; None stands for nobody."""
    return collections.Counter(
        item["assignee"] for item in _present(items) if item["state"] == "doing"
    )


def _hours(items):
    """The estimated hours of the items that count."""
    return sum(item["estimate"] for item in _unfinished(items))


def _percentage(part, whole):
    """How many percent of `whole` the `part` is, as every answer gives it."""
    return 100 * part // whole if whole else 100


def _summary(item):
    """The fields of an item that a list shows."""
    return {name: item[name] for name in ("item", "title", "state", "priority")}
