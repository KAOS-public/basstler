"""The work items and the commands that act on them.

The first codes, unknown_command and not_allowed, are checked before the
handler is run. A command handler checks in the order of the error codes
(bad_value, unknown_item, unknown_user, unknown_sprint, exists, wrong_state,
cycle) and changes something only after all checks passed. The last codes,
blocked, open_parts, too_much_work and sprint_full, are checked by
Tracker._carry_out() after the handler, which then takes the changes back. The code archived stands directly before wrong_state; no
handler checks for it.

Rules for every command:
- A command named set_... is made by Tracker._setter, so that it answers with
  "before", the value that was valid until then.
- A title in a command is read by _title(), a label by _label(), the name of a
  user by _user(), the name of a sprint by _sprint().
- A sprint that a command names is checked by Tracker._check_known_sprint(),
  to which a closed sprint is unknown. Only "sprint" answers closed ones, and
  their names stay taken.
- While protection is on, only a member may give a command; Tracker._permit()
  sees to that for all. A command that only reads is to be named in READING.
- A percentage in an answer is worked out by percentage().
- A list of items in an answer is made by _item_list().
- A handler looks up every item that its command names with Tracker._find();
  by this the command is refused if one of them is archived.
- Lists, searches, counts and sums take their items from Tracker._matching(),
  which leaves out the archived ones.
- Hours, in a sum or towards a limit, are added up by _hours(), which leaves
  out the done items.
- A list of things that happened is answered newest first.
- What "show" gives of an item comes from _shown(); the journal is written from
  it by Tracker._carry_out(), so no handler writes to the journal itself.
- No handler checks for blocked, open_parts, too_much_work or sprint_full:
  Tracker._carry_out() does that for all.
- No handler reopens an item for its parts: Tracker._carry_out() does that for
  all.
- All data a handler changes is saved and restored by Tracker._save() and
  Tracker._restore().
- The notices of "inbox" are made from the journals by Tracker._send_notices(),
  once for a whole command, so no handler writes a notice itself.
- "bulk" gives every command that has a field "item" and does not only read. A
  command without that field is to be named in WITHOUT_ITEM.
"""
import pickle
from collections import Counter, defaultdict
from copy import deepcopy
from dataclasses import asdict, dataclass
from dataclasses import field as dataclass_field

OPEN = "open"
DOING = "doing"
DONE = "done"
STATES = (OPEN, DOING, DONE)
PRIORITIES = range(1, 6)
DEFAULT_PRIORITY = 3
# The only commands that may name an archived item.
ALLOWED_ON_ARCHIVED = ("show", "journal", "unarchive")
# The codes of handlers that "archived" comes before.
CODES_AFTER_ARCHIVED = ("wrong_state", "cycle")
MEMBER = "member"
GUEST = "guest"
ROLES = (GUEST, MEMBER)
# The commands that change nothing; protection does not concern them.
READING = ("show", "list", "search", "journal", "load", "sprint", "inbox")
# The commands that guests may give while protection is on.
OPEN_TO_GUESTS = ("create", "watch", "unwatch")
# The commands without a field "item" that do not only read.
WITHOUT_ITEM = ("create", "add_user", "remove_user", "set_role", "protect",
                "set_limit", "add_sprint", "close_sprint", "bulk",
                "rename_label")


class Refused(Exception):
    """A command that is not accepted; its argument is the error code.

    Further fields of the answer can be given by name.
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
    labels: list = dataclass_field(default_factory=list)
    assignee: str | None = None
    blocked_by: list = dataclass_field(default_factory=list)
    parent: int | None = None
    archived: bool = False
    estimate: int = 0
    sprint: str | None = None


@dataclass
class User:
    role: str = MEMBER
    limit: int | None = None  # of assigned items that are doing at once


def percentage(part, whole):
    """The share of part in whole in percent, rounded down; 100 of nothing."""
    return 100 * part // whole if whole else 100


def _with_first(handler):
    """Let a command that only reads and answers a list carry "first".

    Every such command is to be registered through this.
    """
    def shortened(command):
        first = _first(command)
        return {name: value[:first] if isinstance(value, list) else value
                for name, value in handler(command).items()}
    return shortened


def _first(command):
    """The number of list entries asked for, or None for all of them."""
    if "first" not in command:
        return None
    first = command["first"]
    if type(first) is not int or first < 1:
        raise Refused("bad_value")
    return first


def _trimmed(text):
    """The text without surrounding white space; it must not be empty."""
    trimmed = text.strip()
    if not trimmed:
        raise Refused("bad_value")
    return trimmed


def _title(command):
    return _trimmed(command["title"])


def _label(command, key="label"):
    return _trimmed(command[key]).lower()


def _name(command, key):
    """A name, taken as it is written."""
    name = command[key]
    if not isinstance(name, str):
        raise Refused("bad_value")
    return name


def _user(command, key="user"):
    """The name of a user."""
    return _name(command, key)


def _sprint(command, key="sprint"):
    """The name of a sprint."""
    return _name(command, key)


def _user_or_none(command, key="user"):
    """The name of a user, or None for no user."""
    return None if command[key] is None else _user(command, key)


def _sprint_or_none(command, key="sprint"):
    """The name of a sprint, or None for no sprint."""
    return None if command[key] is None else _sprint(command, key)


def _combined(values, combine, others):
    """The sorted list of the values after combining them with the others."""
    return sorted(combine(set(values), set(others)))


def _replaced(values, old, new):
    """The sorted list of the values with new in the place of old."""
    return _combined(set(values) - {old}, set.union, [new])


def _is_priority(value):
    return type(value) is int and value in PRIORITIES


def _is_parent(value):
    """Whether value can name a parent; None stands for no parent."""
    return value is None or type(value) is int


def _is_role(value):
    return value in ROLES


def _is_whole_number(value):
    """Whether value is a whole number of at least 0."""
    return type(value) is int and value >= 0


def _is_limit(value):
    """Whether value can be a limit; None stands for no limit."""
    return value is None or _is_whole_number(value)


def _has_text(command):
    text = command["text"]
    if not isinstance(text, str):
        raise Refused("bad_value")
    return lambda item: text.casefold() in item.title.casefold()


def _has_label(command):
    label = _label(command)
    return lambda item: label in item.labels


def _has_assignee(command):
    name = _user_or_none(command, "assignee")
    return lambda item: item.assignee == name


def _has_state(command):
    state = command["state"]
    if state not in STATES:
        raise Refused("bad_value")
    return lambda item: item.state == state


# For each condition of "search", what makes its test of an item.
CONDITIONS = {"text": _has_text, "label": _has_label,
              "assignee": _has_assignee, "state": _has_state}


class Tracker:
    def __init__(self):
        self._items = {}
        self._users = {}  # by name
        # Numbers of archived items still assigned to a removed user.
        self._left_assigned = set()
        self._sprints = {}  # the capacity of each, by name
        self._closed_sprints = set()  # their names
        self._protected = False
        self._journals = defaultdict(list)
        self._watchers = defaultdict(set)  # names of users, by item number
        self._notices = defaultdict(list)  # by name of the user, newest first
        self._named_archived = False  # by the command being carried out
        self._commands = {
            "create": self._create,
            "show": self._show,
            "start": self._start,
            "close": self._close,
            "reopen": self._reopen,
            "archive": self._archive,
            "unarchive": self._unarchive,
            "list": _with_first(self._list),
            "search": _with_first(self._search),
            "set_priority": self._setter("priority", _is_priority),
            "journal": _with_first(self._journal),
            "edit": self._edit,
            "add_label": self._add_label,
            "remove_label": self._remove_label,
            "rename_label": self._rename_label,
            "add_user": self._add_user,
            "remove_user": self._remove_user,
            "assign": self._assign,
            "block": self._block,
            "unblock": self._unblock,
            "merge": self._merge,
            "set_parent": self._setter("parent", _is_parent,
                                       self._check_new_parent),
            "set_estimate": self._setter("estimate", _is_whole_number,
                                         key="hours"),
            "load": self._load,
            "set_role": self._setter("role", _is_role, find=self._user_of),
            "protect": self._protect,
            "set_limit": self._setter("limit", _is_limit, find=self._user_of),
            "bulk": self._bulk,
            "add_sprint": self._add_sprint,
            "plan": self._plan,
            "close_sprint": self._close_sprint,
            "sprint": _with_first(self._show_sprint),
            "watch": self._watch,
            "unwatch": self._unwatch,
            "inbox": _with_first(self._inbox),
        }

    def answer(self, command):
        """Carry out one command and return the answer to it."""
        lengths = self._journal_lengths()
        try:
            fields = self._carry_out(command)
        except Refused as refusal:
            return {"ok": False, "error": str(refusal), **refusal.fields}
        self._send_notices(lengths)
        return {"ok": True, **fields}

    def _carry_out(self, command):
        """Run the handler and write what it changed to the journals.

        "bulk" is not checked as a whole: each command it gives comes here.
        """
        name = command["do"]
        handler = self._handler(name)
        self._permit(name, command)
        by = _user_or_none(command, "by") if "by" in command else None
        if name == "bulk":
            return handler(command)
        saved = self._save()
        before = self._snapshot()
        hours_before = self._hours_in_sprints()
        fields = self._run(name, handler, command)
        asked = {number: item.state for number, item in self._items.items()}
        self._reopen_over_open_parts()
        error = (self._forbidden_on_archived(name, before)
                 or self._forbidden_move(before, asked)
                 or self._forbidden_workload(before)
                 or self._forbidden_sprint_hours(hours_before))
        if error:
            self._restore(saved)
            raise Refused(error)
        self._write_journals(before, self._snapshot(), by)
        return fields

    def _bulk(self, command):
        """Give the change for each of the items, for all of them or none."""
        numbers = command["items"]
        if not isinstance(numbers, list):
            raise Refused("bad_value")
        change = self._bulk_change(command)
        saved, journals = self._save(), deepcopy(self._journals)
        try:
            for number in numbers:
                self._carry_out_for(number, change)
        except Refused:
            self._restore(saved)
            self._journals = journals
            raise
        return {}

    def _bulk_change(self, command):
        """The command to give for each item, with the "by" of the bulk."""
        change = command["change"]
        name = change.get("do") if isinstance(change, dict) else None
        if not isinstance(name, str) or not self._is_item_change(name):
            raise Refused("bad_value")
        given = {key: value for key, value in change.items() if key != "by"}
        if "by" in command:
            given["by"] = command["by"]
        return given

    def _is_item_change(self, name):
        """Whether name is a command that changes an item it names."""
        return name in self._commands and name not in READING + WITHOUT_ITEM

    def _carry_out_for(self, number, change):
        """Carry out the change for one item; a refusal names the item."""
        try:
            self._carry_out({**change, "item": number})
        except Refused as refusal:
            raise Refused(str(refusal), item=number) from refusal

    def _run(self, name, handler, command):
        """Run the handler; "archived" goes before the codes that follow it."""
        self._named_archived = False
        try:
            return handler(command)
        except Refused as refusal:
            code = str(refusal)
            if code in CODES_AFTER_ARCHIVED and self._names_barred(name):
                raise Refused("archived") from refusal
            raise

    def _names_barred(self, name):
        """Whether the command named an archived item that it must not."""
        return self._named_archived and name not in ALLOWED_ON_ARCHIVED

    def _forbidden_on_archived(self, name, before):
        """The error code if the command named or changed an archived item."""
        if self._names_barred(name):
            return "archived"
        if name == "unarchive":
            return None
        after = self._snapshot()
        if any(old["archived"] and after[number] != old
               for number, old in before.items()):
            return "archived"
        return None

    def _save(self):
        return pickle.dumps((self._items, self._users, self._sprints,
                             self._closed_sprints, self._protected,
                             self._watchers, self._notices,
                             self._left_assigned))

    def _restore(self, saved):
        (self._items, self._users, self._sprints,
         self._closed_sprints, self._protected,
         self._watchers, self._notices,
         self._left_assigned) = pickle.loads(saved)

    def _reopen_over_open_parts(self):
        """Open every done item that has a part, at any depth, not done."""
        pending = [item for item in self._items.values() if item.state != DONE]
        while pending:
            number = pending.pop().parent
            if number is not None and self._items[number].state == DONE:
                self._items[number].state = OPEN
                pending.append(self._items[number])

    def _forbidden_move(self, before, asked):
        """The error code if the handler made an item done that must not be.

        asked holds the states as the handler left them, before any item was
        reopened for its parts.
        """
        closed = [self._items[number] for number, old in before.items()
                  if asked[number] == DONE and old["state"] != DONE]
        if any(self._is_blocked(item) for item in closed):
            return "blocked"
        if any(self._has_open_parts(item) for item in closed):
            return "open_parts"
        return None

    def _forbidden_workload(self, before):
        """The error code if a user now has more work than their limit allows.

        A number of doing items above the limit may stay or fall, not rise.
        """
        had = _doing_counts(before)
        has = _doing_counts(self._snapshot())
        if any(user.limit is not None
               and has[name] > max(user.limit, had[name])
               for name, user in self._users.items()):
            return "too_much_work"
        return None

    def _forbidden_sprint_hours(self, had):
        """The error code if a sprint now has more hours than it has room for.

        Hours above the capacity may stay or fall, not rise.
        """
        has = self._hours_in_sprints()
        if any(has[name] > max(capacity, had.get(name, 0))
               for name, capacity in self._sprints.items()):
            return "sprint_full"
        return None

    def _hours_in_sprints(self):
        return {name: _hours(self._items_in(name)) for name in self._sprints}

    def _items_in(self, sprint):
        return self._matching([lambda item: item.sprint == sprint])

    def _is_blocked(self, item):
        return any(self._items[number].state != DONE
                   for number in item.blocked_by)

    def _has_open_parts(self, item):
        return any(part.parent == item.item and part.state != DONE
                   for part in self._items.values())

    def _waits_for(self, item, other):
        """Whether item is other or waits for it, directly or over others."""
        pending, seen = [item.item], set()
        while pending:
            number = pending.pop()
            if number not in seen:
                seen.add(number)
                pending.extend(self._items[number].blocked_by)
        return other.item in seen

    def _snapshot(self):
        return {number: _shown(item) for number, item in self._items.items()}

    def _write_journals(self, before, after, by):
        """Put the changes of the items that existed before on top."""
        for number, old in before.items():
            self._journals[number][:0] = _changes(old, after[number], by)

    def _journal_lengths(self):
        return {number: len(entries)
                for number, entries in self._journals.items()}

    def _send_notices(self, lengths):
        """Tell the watchers of the entries on top of journals of these lengths.

        The new notices go on top, in the order of the item numbers.
        """
        new = defaultdict(list)  # by name of the user
        for number, entries in sorted(self._journals.items()):
            for entry in entries[:len(entries) - lengths.get(number, 0)]:
                notice = {"item": number, "field": entry["field"]}
                for name in self._watchers.get(number, set()) - {entry["by"]}:
                    new[name].append(notice)
        for name, notices in new.items():
            self._notices[name][:0] = notices

    def _handler(self, name):
        if name not in self._commands:
            raise Refused("unknown_command")
        return self._commands[name]

    def _permit(self, name, command):
        """Refuse a command that its giver must not give under protection."""
        if not self._protected or name in READING:
            return
        roles = ROLES if name in OPEN_TO_GUESTS else (MEMBER,)
        giver = command.get("by")
        user = self._users.get(giver) if isinstance(giver, str) else None
        if user is None or user.role not in roles:
            raise Refused("not_allowed")

    def _find(self, number):
        if number not in self._items:
            raise Refused("unknown_item")
        item = self._items[number]
        self._named_archived |= item.archived
        return item

    def _create(self, command):
        title = _title(command)
        parent = command.get("parent")
        if not _is_parent(parent):
            raise Refused("bad_value")
        if parent is not None:
            self._find(parent)
        number = len(self._items) + 1
        self._items[number] = Item(number, title, parent=parent)
        return {"item": number}

    def _show(self, command):
        return _shown(self._find(command["item"]))

    def _journal(self, command):
        item = self._find(command["item"])
        return {"entries": deepcopy(self._journals[item.item])}

    def _start(self, command):
        return self._change_state(command["item"], (OPEN,), DOING)

    def _close(self, command):
        return self._change_state(command["item"], (OPEN, DOING), DONE)

    def _reopen(self, command):
        return self._change_state(command["item"], (DONE,), OPEN)

    def _archive(self, command):
        item = self._find(command["item"])
        if item.state != DONE:
            raise Refused("wrong_state")
        item.archived = True
        return {}

    def _unarchive(self, command):
        item = self._find(command["item"])
        if not item.archived:
            raise Refused("wrong_state")
        item.archived = False
        self._drop_removed_assignee(item)
        return {}

    def _drop_removed_assignee(self, item):
        """Assign to nobody an item whose user was removed while it was archived.

        A new user of the same name must not get it.
        """
        if item.item in self._left_assigned:
            self._left_assigned.remove(item.item)
            item.assignee = None

    def _change_state(self, number, allowed, new):
        item = self._find(number)
        if item.state not in allowed:
            raise Refused("wrong_state")
        item.state = new
        return {}

    def _item_of(self, command):
        return self._find(command["item"])

    def _user_of(self, command):
        name = _user(command)
        self._check_known(name)
        return self._users[name]

    def _setter(self, field, is_valid, check=None, key=None, find=None):
        """The handler of a command that sets one field of an item or a user.

        find(command) looks up what is changed; without it that is the item.
        check(target, value) refuses a valid value that the target cannot take.
        The command carries the value under key, or else under field.
        """
        find = find or self._item_of

        def set_field(command):
            value = command[key or field]
            if not is_valid(value):
                raise Refused("bad_value")
            target = find(command)
            if check:
                check(target, value)
            before = getattr(target, field)
            setattr(target, field, value)
            return {"before": before}
        return set_field

    def _check_new_parent(self, item, number):
        """The parent must exist and must not be a part of the item."""
        if number is None:
            return
        if self._is_within(self._find(number), item):
            raise Refused("cycle")

    def _is_within(self, item, whole):
        """Whether item is whole or a part of it, at any depth."""
        while item is not whole:
            if item.parent is None:
                return False
            item = self._items[item.parent]
        return True

    def _edit(self, command):
        title = _title(command)
        self._find(command["item"]).title = title
        return {}

    def _add_label(self, command):
        return self._change_labels(command, set.union)

    def _remove_label(self, command):
        return self._change_labels(command, set.difference)

    def _change_labels(self, command, combine):
        """Combine the labels of the item with the label of the command."""
        label = _label(command)
        item = self._find(command["item"])
        item.labels = _combined(item.labels, combine, [label])
        return {}

    def _rename_label(self, command):
        old, new = _label(command), _label(command, "name")
        for item in self._matching([_has_label(command)]):
            item.labels = _replaced(item.labels, old, new)
        return {}

    def _block(self, command):
        item, blocker = self._find_pair(command)
        if blocker.item not in item.blocked_by:
            self._check_new_blocker(item, blocker)
        return self._change_blockers(item, set.union, blocker)

    def _unblock(self, command):
        item, blocker = self._find_pair(command)
        return self._change_blockers(item, set.difference, blocker)

    def _find_pair(self, command, key="blocker"):
        """The item of the command and the one it names under key."""
        return self._find(command["item"]), self._find(command[key])

    def _check_new_blocker(self, item, blocker):
        if item.state == DONE:
            raise Refused("wrong_state")
        if self._waits_for(blocker, item):
            raise Refused("cycle")

    def _change_blockers(self, item, combine, blocker):
        item.blocked_by = _combined(item.blocked_by, combine, [blocker.item])
        return {}

    def _merge(self, command):
        if command["item"] == command["into"]:
            raise Refused("bad_value")
        item, into = self._find_pair(command, "into")
        self._check_mergeable(item, into)
        into.labels = _combined(into.labels, set.union, item.labels)
        self._move_parts(item, into)
        self._move_waiting(item, into)
        item.blocked_by = []
        item.state = DONE
        return {}

    def _check_mergeable(self, item, into):
        """Neither may be done, and into must not come to depend on itself."""
        if DONE in (item.state, into.state):
            raise Refused("wrong_state")
        if self._waits_for(into, item) or self._is_within(into, item):
            raise Refused("cycle")

    def _move_parts(self, item, into):
        for part in self._items.values():
            if part.parent == item.item:
                part.parent = into.item

    def _move_waiting(self, item, into):
        """Let the items that wait for item wait for into instead."""
        for waiting in self._items.values():
            if item.item in waiting.blocked_by:
                waiting.blocked_by = _replaced(waiting.blocked_by,
                                               item.item, into.item)

    def _add_user(self, command):
        name = _user(command)
        if name in self._users:
            raise Refused("exists")
        self._users[name] = User()
        return {}

    def _remove_user(self, command):
        name = _user(command)
        self._check_known(name)
        del self._users[name]
        self._unassign_all(name)
        for watchers in self._watchers.values():
            watchers.discard(name)
        self._notices.pop(name, None)
        return {}

    def _unassign_all(self, name):
        """Assign the items of the user to nobody; archived ones later."""
        for item in self._items.values():
            if item.assignee != name:
                continue
            if item.archived:
                self._left_assigned.add(item.item)
            else:
                item.assignee = None

    def _protect(self, command):
        on = command["on"]
        if type(on) is not bool:
            raise Refused("bad_value")
        self._protected = on
        return {}

    def _assign(self, command):
        name = _user_or_none(command)
        item = self._find(command["item"])
        self._check_known(name)
        item.assignee = name
        return {}

    def _check_known(self, name):
        """Refuse the name of a user that does not exist; None is no name."""
        if name is not None and name not in self._users:
            raise Refused("unknown_user")

    def _watch(self, command):
        return self._change_watchers(command, set.union)

    def _unwatch(self, command):
        return self._change_watchers(command, set.difference)

    def _change_watchers(self, command, combine):
        """Combine the watchers of the item with the user of the command."""
        name = _user(command)
        item = self._find(command["item"])
        self._check_known(name)
        self._watchers[item.item] = combine(self._watchers[item.item], {name})
        return {}

    def _inbox(self, command):
        name = _user(command)
        self._check_known(name)
        return {"notices": deepcopy(self._notices.get(name, []))}

    def _add_sprint(self, command):
        name = _sprint(command)
        capacity = command["capacity"]
        if not _is_whole_number(capacity):
            raise Refused("bad_value")
        if name in self._sprints:
            raise Refused("exists")
        self._sprints[name] = capacity
        return {}

    def _plan(self, command):
        name = _sprint_or_none(command)
        item = self._find(command["item"])
        self._check_known_sprint(name)
        item.sprint = name
        return {}

    def _check_known_sprint(self, name):
        """Refuse a sprint that does not exist or is closed; None is no name."""
        closed = name in self._closed_sprints
        if name is not None and (closed or name not in self._sprints):
            raise Refused("unknown_sprint")

    def _close_sprint(self, command):
        name = _sprint(command)
        into = _sprint_or_none(command, "into")
        if name == into:
            raise Refused("bad_value")
        self._check_known_sprint(name)
        self._check_known_sprint(into)
        for item in self._items_in(name):
            if item.state != DONE:
                item.sprint = into
        self._closed_sprints.add(name)
        return {}

    def _show_sprint(self, command):
        name = _sprint(command)
        if name not in self._sprints:  # closed ones are answered too
            raise Refused("unknown_sprint")
        items = self._items_in(name)
        done = sum(item.state == DONE for item in items)
        return {"items": _item_list(items), "hours": _hours(items),
                "progress": percentage(done, len(items))}

    def _list(self, command):
        tests = [_has_state(command)] if "state" in command else []
        return {"items": _item_list(self._matching(tests))}

    def _search(self, command):
        tests = [make(command) for key, make in CONDITIONS.items()
                 if key in command]
        self._check_known(command.get("assignee"))
        return {"items": _item_list(self._matching(tests))}

    def _load(self, command):
        name = _user(command)
        self._check_known(name)
        everything = self._matching([])
        assigned = [item for item in everything if item.assignee == name]
        hours = _hours(assigned)
        return {"hours": hours,
                "count": sum(item.state != DONE for item in assigned),
                "share": percentage(hours, _hours(everything))}

    def _matching(self, tests):
        """The items that are not archived and pass all the tests."""
        return [item for item in self._items.values()
                if not item.archived and all(test(item) for test in tests)]


def _shown(item):
    """All fields of an item as "show" gives them, copied."""
    return asdict(item)


def _doing_counts(snapshot):
    """For each assignee the number of their items that are doing."""
    return Counter(item["assignee"] for item in snapshot.values()
                   if item["state"] == DOING)


def _changes(old, new, by):
    """The journal entries for one item, in the order of the field names."""
    return [{"field": field, "from": old[field], "to": new[field], "by": by}
            for field in sorted(old) if old[field] != new[field]]


def _hours(items):
    """The sum of the estimates of the items that are not done."""
    return sum(item.estimate for item in items if item.state != DONE)


def _item_list(items):
    """The entries for these items, highest priority first, then by number."""
    ordered = sorted(items, key=lambda item: (-item.priority, item.item))
    return [_summary(item) for item in ordered]


def _summary(item):
    return {"item": item.item, "title": item.title, "state": item.state,
            "priority": item.priority}
