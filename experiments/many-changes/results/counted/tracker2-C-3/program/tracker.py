"""The work items, the users and the commands on them, all kept in memory.

A command checks everything before it changes anything, in the order of the
errors: not_allowed, bad_value, unknown_item, unknown_user, unknown_sprint, exists, archived,
wrong_state, cycle, blocked, open_parts, too_much_work, sprint_full.

While protection is on, only members may give commands that do more than read (guests may `create` too). This, and
that `by` names a user, is not checked by the commands themselves either.

No command but `unarchive` may name or change an archived item (`show` and `journal` only read it). The commands do
not check this themselves: it is done around them, in one place.

`bulk` gives another command for several items: each of these goes through all the checks above by itself, and when one
is refused, all of them are taken back.

No command may give a user more `doing` items than their limit, or a sprint more hours than its capacity: that too is
checked around the commands, in one place.

A closed sprint keeps its name, items and capacity, but only `sprint` still finds it.

A done item never keeps a part that is not done: after every command such items are opened again, in one place.

What a command changed is not noted by the command itself: the fields of all items, as `show` gives them, are
compared before and after it, and the differences go into the journal. Who watches an item gets a notice for each of
them. Watching is no field of the item.

A removed user is gone with role, limit, watches and notices. Their archived items keep the name until they are
unarchived, so those are remembered apart: a new user of the same name must not get them.
"""

import copy
from collections import Counter

from inbox import Inbox
from journal import Journal

STATES = ("open", "doing", "done")
PRIORITIES = (1, 5)  # the least urgent and the most urgent
NEW_PRIORITY = 3
LONGEST_NAME = 12  # for names that commands add, such as labels
ROLES = ("member", "guest")
NEW_ROLE = "member"
READ_ONLY = ("show", "list", "journal", "search", "load", "sprint", "inbox")  # every other command needs a member while protected
OPEN_TO_GUESTS = ("create", "watch", "unwatch")
BEFORE_UNKNOWN_USER = ("bad_value", "unknown_item")  # the errors that come before an unknown `by`
LISTED_FIELDS = ("item", "title", "state", "priority")
REACHES_ARCHIVED = ("show", "journal", "unarchive")  # the commands that may name an archived item
# The commands that have a field `item` and do not only read: those that `bulk` can give.
FOR_ONE_ITEM = ("start", "close", "reopen", "set_priority", "edit", "add_label", "remove_label", "block", "unblock",
                "assign", "set_parent", "set_estimate", "archive", "unarchive", "merge", "plan", "watch", "unwatch")
AFTER_ARCHIVED = ("wrong_state", "cycle", "blocked", "open_parts")  # the errors that `archived` comes before


class Refused(Exception):
    """A command that is not accepted; its text is the error code, `details` are further fields of the answer."""

    def __init__(self, code, **details):
        super().__init__(code)
        self.details = details


def whole_number(value, lowest, highest=float("inf")):
    """The value as an int, refused unless it is a whole number within the bounds."""
    if type(value) not in (int, float) or not lowest <= value <= highest or value % 1:
        raise Refused("bad_value")
    return int(value)


def trimmed(text):
    """A title or name without the white space around it, refused when nothing is left of it."""
    kept = text.strip()
    if not kept:
        raise Refused("bad_value")
    return kept


def label_of(text):
    """A label as every command reads it: trimmed and in lower case, refused when empty."""
    return trimmed(text).lower()


def new_name(name):
    """A name that a command is about to add, refused when it is too long."""
    if len(name) > LONGEST_NAME:
        raise Refused("bad_value")
    return name


def item_list(items):
    """Items as every answer lists them: the listed fields only, the most urgent first and then by number."""
    ordered = sorted(items, key=lambda item: (-item["priority"], item["item"]))
    return [{name: item[name] for name in LISTED_FIELDS} for item in ordered]


def one_of(text, allowed):
    """The text, refused unless it is one of the allowed ones."""
    if text not in allowed:
        raise Refused("bad_value")
    return text


def state_of(text):
    """A state as every command reads it, refused unless it is one of the states."""
    return one_of(text, STATES)


def title_holds(text):
    """The test for items whose title holds the text, without regard to case."""
    sought = text.casefold()
    return lambda item: sought in item["title"].casefold()


def has_label(text):
    """The test for items that have the label."""
    label = label_of(text)
    return lambda item: label in item["labels"]


def in_state(text):
    """The test for items in the state."""
    state = state_of(text)
    return lambda item: item["state"] == state


def hours_of(items):
    """The sum of the estimates of the items."""
    return sum(item["estimate"] for item in items)


def percentage(part, whole):
    """The part as a percentage of the whole, rounded down; 100 when there is nothing it could be a part of."""
    return part * 100 // whole if whole else 100


def not_done(items):
    """The items that are not done: only their hours count."""
    return [item for item in items if item["state"] != "done"]


def hours_in(sprint, items):
    """The sum of the estimates of those items that are in the sprint."""
    return hours_of(item for item in items if item["sprint"] == sprint)


def doing_counts(items):
    """How many of the items are `doing`, for each assignee."""
    return Counter(item["assignee"] for item in items if item["state"] == "doing")


class Tracker:
    def __init__(self):
        self.items = {}
        self.users = {}  # the role of each user, by name
        self.limits = {}  # how many items of each user can be `doing`, None for no limit
        self.sprints = {}  # the capacity of each sprint in hours, by name
        self.closed_sprints = set()  # the names of the sprints that are closed
        self.protected = False
        self.watching = set()  # pairs of item number and the name of a user who watches that item
        self.left_assigned = set()  # numbers of archived items whose assignee has been removed
        self.journal = Journal()
        self.inbox = Inbox()
        self._named_archived = False  # whether the running command has looked up an archived item
        self.commands = {
            "create": self.create,
            "show": self.show,
            "start": self.start,
            "close": self.close,
            "reopen": self.reopen,
            "list": self.list_items,
            "set_priority": self.set_priority,
            "journal": self.show_journal,
            "edit": self.edit,
            "add_label": self.add_label,
            "remove_label": self.remove_label,
            "rename_label": self.rename_label,
            "block": self.block,
            "unblock": self.unblock,
            "add_user": self.add_user,
            "remove_user": self.remove_user,
            "assign": self.assign,
            "set_parent": self.set_parent,
            "search": self.search,
            "archive": self.archive,
            "unarchive": self.unarchive,
            "set_estimate": self.set_estimate,
            "load": self.load,
            "set_role": self.set_role,
            "protect": self.protect,
            "set_limit": self.set_limit,
            "merge": self.merge,
            "bulk": self.bulk,
            "add_sprint": self.add_sprint,
            "plan": self.plan,
            "sprint": self.show_sprint,
            "close_sprint": self.close_sprint,
            "watch": self.watch,
            "unwatch": self.unwatch,
            "inbox": self.show_inbox,
        }
        # What items can be asked for, each with what makes the test of an item out of the value asked for.
        self.conditions = {"text": title_holds, "label": has_label, "state": in_state, "assignee": self._held_by}
        # The commands that only read and answer with a list, each with the name of that list: they take `first`.
        self.listings = {"list": "items", "journal": "entries", "search": "items", "sprint": "items",
                         "inbox": "notices"}

    def answer(self, command):
        try:
            return {"ok": True, **self._run(command)}
        except Refused as refusal:
            return {"ok": False, "error": str(refusal), **refusal.details}

    def _run(self, command):
        name = command["do"]
        if name not in self.commands:
            raise Refused("unknown_command")
        if not self._allows(name, command.get("by")):
            raise Refused("not_allowed")
        if name not in self.listings:
            return self._journaled(name, command)
        first = self._first(command)
        result = self._journaled(name, command)
        key = self.listings[name]
        return {**result, key: result[key][:first]}

    def _allows(self, name, user):
        """Whether protection lets that user, None standing for nobody, give the command."""
        if not self.protected or name in READ_ONLY:
            return True
        return user in self.users and (self.users[user] == "member" or name in OPEN_TO_GUESTS)

    def _journaled(self, name, command):
        """Run a command and note in the journal every field it changed."""
        before = self._all_shown()
        result = self._given_by_a_user(name, command, before)
        written = self.journal.record(before, self._all_shown(), command.get("by"))
        self.inbox.deliver(written, self.watching, command.get("by"))
        return result

    def _given_by_a_user(self, name, command, before):
        """Run a command, and refuse it and take it back when its `by` names no user."""
        user = command.get("by")
        if user is None or user in self.users:
            return self._within_limits(name, command, before)
        saved = self._saved()
        try:
            self._within_limits(name, command, before)
        except Refused as refusal:
            if str(refusal) in BEFORE_UNKNOWN_USER:
                raise
        self._restore(saved)
        raise Refused("unknown_user")

    def _within_limits(self, name, command, before):
        """Run a command, and refuse it and take it back when it breaks a limit."""
        saved = self._saved()
        result = self._guarded(name, command, before)
        broken = self._broken_limit(before)
        if broken:
            self._restore(saved)
            raise Refused(broken)
        return result

    def _broken_limit(self, before):
        """The error of the first limit that the change since `before` breaks, None when it breaks none."""
        if self._overloads(before):
            return "too_much_work"
        if self._overfills(before):
            return "sprint_full"
        return None

    def _overfills(self, before):
        """Whether some sprint now has more hours than before, and more than its capacity."""
        was, now = not_done(before.values()), self._with_hours()
        return any(hours_in(name, now) > max(hours_in(name, was), capacity) for name, capacity in self.sprints.items())

    def _overloads(self, before):
        """Whether some user now has more `doing` items than before, and more than their limit."""
        was, now = doing_counts(before.values()), doing_counts(self._present())
        return any(limit is not None and now[user] > max(was[user], limit) for user, limit in self.limits.items())

    def _guarded(self, name, command, before):
        """Run a command, keeping it off archived items unless it is one that may reach them.

        `bulk` names no item itself: each command it gives is guarded on its own.
        """
        if name in REACHES_ARCHIVED or name == "bulk":
            return self._carried_out(name, command)
        return self._sparing_archived(name, command, before)

    def _saved(self):
        """A copy of everything that commands can change."""
        return copy.deepcopy((self.items, self.users, self.limits, self.sprints, self.closed_sprints, self.protected,
                              self.watching, self.left_assigned, self.inbox))

    def _restore(self, saved):
        """Take back what was changed since `_saved` made the copy."""
        (self.items, self.users, self.limits, self.sprints, self.closed_sprints, self.protected,
         self.watching, self.left_assigned, self.inbox) = saved

    def _carried_out(self, name, command):
        """Run a command together with what follows from it."""
        result = self.commands[name](command)
        self._reopen_incomplete()
        return result

    def _sparing_archived(self, name, command, before):
        """Run a command, and refuse it and take it back when it names or changes an archived item."""
        saved = self._saved()
        self._named_archived = False
        try:
            result = self._carried_out(name, command)
        except Refused as refusal:
            # A refused command has changed nothing, so only the error to answer is left to choose.
            if self._named_archived and str(refusal) in AFTER_ARCHIVED:
                raise Refused("archived") from refusal
            raise
        if self._named_archived or self._changed_archived(before):
            self._restore(saved)
            raise Refused("archived")
        return result

    def _changed_archived(self, before):
        """Whether an item that was archived differs from what it was."""
        after = self._all_shown()
        return any(fields["archived"] and fields != after[number] for number, fields in before.items())

    def _all_shown(self):
        """What `show` gives for every item; these are copies, so later changes do not reach them."""
        return {number: self.show({"item": number}) for number in self.items}

    def _first(self, command):
        """How many entries of a list are asked for; None stands for all of them."""
        if "first" not in command:
            return None
        return whole_number(command["first"], 1)

    def create(self, command):
        title = trimmed(command["title"])
        parent = self._parent(command.get("parent"))
        number = len(self.items) + 1
        self.items[number] = {"item": number, "title": title, "state": "open", "priority": NEW_PRIORITY,
                              "labels": [], "assignee": None, "blocked_by": [], "parent": parent,
                              "archived": False, "estimate": 0, "sprint": None}
        return {"item": number}

    def show(self, command):
        return copy.deepcopy(self._find(command))

    def start(self, command):
        return self._move(command, ("open",), "doing")

    def close(self, command):
        return self._move(command, ("open", "doing"), "done")

    def reopen(self, command):
        return self._move(command, ("done",), "open")

    def list_items(self, command):
        return self._matching(command, ("state",))

    def search(self, command):
        # In the order of the errors: `assignee`, which can be an unknown user, comes last.
        return self._matching(command, ("text", "label", "state", "assignee"))

    def _matching(self, command, names):
        """The list of the items that meet every condition of these names that the command gives."""
        tests = [self.conditions[name](command[name]) for name in names if name in command]
        return {"items": item_list(item for item in self._present() if all(test(item) for test in tests))}

    def _present(self):
        """The items that lists, searches, counts and sums are made of: all but the archived ones."""
        return [item for item in self.items.values() if not item["archived"]]

    def _with_hours(self):
        """The items whose hours count, in sums and towards limits: those present that are not done."""
        return not_done(self._present())

    def load(self, command):
        user = self._assignee(command["user"])
        counted = self._with_hours()
        theirs = [item for item in counted if item["assignee"] == user]
        hours = hours_of(theirs)
        return {"hours": hours, "count": len(theirs), "share": percentage(hours, hours_of(counted))}

    def add_sprint(self, command):
        name = new_name(trimmed(command["sprint"]))
        capacity = whole_number(command["capacity"], 0)
        if name in self.sprints:
            raise Refused("exists")
        self.sprints[name] = capacity
        return {}

    def plan(self, command):
        item = self._find(command)
        item["sprint"] = self._open_sprint_or_none(command["sprint"])
        return {}

    def close_sprint(self, command):
        self._check_distinct(command, "sprint", "into")
        name = self._open_sprint(command["sprint"])
        into = self._open_sprint_or_none(command["into"])
        for item in not_done(self.items.values()):
            if item["sprint"] == name:
                item["sprint"] = into
        self.closed_sprints.add(name)
        return {}

    def show_sprint(self, command):
        name = self._kept_sprint(command["sprint"])
        planned = [item for item in self._present() if item["sprint"] == name]
        done = len(planned) - len(not_done(planned))
        return {"items": item_list(planned), "hours": hours_in(name, self._with_hours()),
                "progress": percentage(done, len(planned))}

    def _kept_sprint(self, name):
        """The name of a sprint that exists, closed or not: only for `sprint`, which still answers a closed one."""
        if name not in self.sprints:
            raise Refused("unknown_sprint")
        return name

    def _open_sprint(self, name):
        """The name of a sprint that exists and is not closed: what every other command takes for a sprint."""
        if name in self.closed_sprints:
            raise Refused("unknown_sprint")
        return self._kept_sprint(name)

    def _open_sprint_or_none(self, name):
        """A sprint as an item is to hold it: the name of an open one, or None for none."""
        return None if name is None else self._open_sprint(name)

    def _held_by(self, user):
        """The test for items of that assignee, None standing for the items without one."""
        assignee = self._assignee(user)
        return lambda item: item["assignee"] == assignee

    def archive(self, command):
        item = self._find(command)
        if item["state"] != "done":
            raise Refused("wrong_state")
        item["archived"] = True
        return {}

    def unarchive(self, command):
        item = self._find(command)
        if not item["archived"]:
            raise Refused("wrong_state")
        item["archived"] = False
        if item["item"] in self.left_assigned:
            self.left_assigned.remove(item["item"])
            item["assignee"] = None
        return {}

    def bulk(self, command):
        change = command["change"]
        name = one_of(change["do"], FOR_ONE_ITEM)
        saved = self._saved()
        for number in command["items"]:
            single = {**change, "item": number, "by": command.get("by")}
            try:
                self._given_by_a_user(name, single, self._all_shown())
            except Refused as refusal:
                self._restore(saved)
                raise Refused(str(refusal), item=number) from refusal
        return {}

    def set_priority(self, command):
        priority = whole_number(command["priority"], *PRIORITIES)
        return self._set(self._find(command), "priority", priority)

    def set_estimate(self, command):
        hours = whole_number(command["hours"], 0)
        return self._set(self._find(command), "estimate", hours)

    def show_journal(self, command):
        return {"entries": self.journal.entries(self._find(command)["item"])}

    def edit(self, command):
        title = trimmed(command["title"])
        self._find(command)["title"] = title
        return {}

    def add_label(self, command):
        label = new_name(label_of(command["label"]))
        item = self._find(command)
        item["labels"] = sorted({*item["labels"], label})
        return {}

    def remove_label(self, command):
        label = label_of(command["label"])
        item = self._find(command)
        item["labels"] = [kept for kept in item["labels"] if kept != label]
        return {}

    def rename_label(self, command):
        label = label_of(command["label"])
        name = new_name(label_of(command["name"]))
        for item in self._present():
            if label in item["labels"]:
                item["labels"] = sorted(set(item["labels"]) - {label} | {name})
        return {}

    def block(self, command):
        item, blocker = self._find(command), self._numbered(command["blocker"])["item"]
        if blocker not in item["blocked_by"]:
            self._check_new_blocker(item, blocker)
            item["blocked_by"] = sorted([*item["blocked_by"], blocker])
        return {}

    def unblock(self, command):
        item, blocker = self._find(command), self._numbered(command["blocker"])["item"]
        item["blocked_by"] = [kept for kept in item["blocked_by"] if kept != blocker]
        return {}

    def _check_new_blocker(self, item, blocker):
        if item["state"] == "done":
            raise Refused("wrong_state")
        if self._reaches(blocker, item["item"]):
            raise Refused("cycle")

    def _reaches(self, start, goal):
        """Whether `start` is `goal` or waits for it, directly or over other items, done or not."""
        seen, ahead = set(), [start]
        while ahead:
            number = ahead.pop()
            if number == goal:
                return True
            if number not in seen:
                seen.add(number)
                ahead.extend(self.items[number]["blocked_by"])
        return False

    def _is_blocked(self, item):
        """Whether the item waits for an item that is not done."""
        return any(self.items[number]["state"] != "done" for number in item["blocked_by"])

    def add_user(self, command):
        user = new_name(trimmed(command["user"]))
        if user in self.users:
            raise Refused("exists")
        self.users[user] = NEW_ROLE
        self.limits[user] = None
        return {}

    def remove_user(self, command):
        user = self._user(command["user"])
        del self.users[user], self.limits[user]
        self.watching = {(number, watcher) for number, watcher in self.watching if watcher != user}
        self.inbox.forget(user)
        self._unassign(user)
        return {}

    def _unassign(self, user):
        """Assign the items of the user to nobody; archived ones stay as they are until they are unarchived."""
        for number, item in self.items.items():
            if item["assignee"] != user:
                continue
            if item["archived"]:
                self.left_assigned.add(number)
            else:
                item["assignee"] = None

    def set_role(self, command):
        role = one_of(command["role"], ROLES)
        user = self._user(command["user"])
        return self._set(self.users, user, role)

    def set_limit(self, command):
        limit = None if command["limit"] is None else whole_number(command["limit"], 0)
        user = self._user(command["user"])
        return self._set(self.limits, user, limit)

    def protect(self, command):
        self.protected = command["on"]
        return {}

    def assign(self, command):
        item = self._find(command)
        item["assignee"] = self._assignee(command["user"])
        return {}

    def _assignee(self, user):
        """A user as an item holds it, or is searched by: the name of one that exists, or None for nobody."""
        return None if user is None else self._user(user)

    def _user(self, name):
        """The name of a user that exists."""
        if name not in self.users:
            raise Refused("unknown_user")
        return name

    def set_parent(self, command):
        item = self._find(command)
        parent = self._parent(command["parent"])
        if self._is_within(parent, item):
            raise Refused("cycle")
        return self._set(item, "parent", parent)

    def _parent(self, number):
        """A parent as an item holds it: the number of an item that exists, or None for none."""
        return None if number is None else self._numbered(number)["item"]

    def _upwards(self, number):
        """The item of that number and every item it is a part of, the nearest first; nothing for None."""
        while number is not None:
            item = self.items[number]
            yield item
            number = item["parent"]

    def _is_within(self, number, item):
        """Whether the item of that number is the item or a part of it, directly or over other items."""
        return any(above is item for above in self._upwards(number))

    def _parts(self, item):
        """The direct parts of the item."""
        return [part for part in self.items.values() if part["parent"] == item["item"]]

    def _waiting_for(self, item):
        """The items that wait directly for the item."""
        return [other for other in self.items.values() if item["item"] in other["blocked_by"]]

    def _has_open_parts(self, item):
        """Whether one of the direct parts of the item is not done."""
        return any(part["state"] != "done" for part in self._parts(item))

    def _reopen_incomplete(self):
        """Open every done item that has a part that is not done, and every item it is a part of."""
        with_open_part = [item["parent"] for item in self.items.values()
                          if item["state"] != "done" and item["parent"] is not None]
        for number in with_open_part:
            if self.items[number]["state"] == "done":
                for item in self._upwards(number):
                    item["state"] = "open"

    def merge(self, command):
        self._check_distinct(command, "item", "into")
        item, into = self._find(command), self._numbered(command["into"])
        # Looked up by number, so that an archived item among those to be changed counts as named.
        parts = [self._numbered(part["item"]) for part in self._parts(item)]
        waiting = [self._numbered(other["item"]) for other in self._waiting_for(item)]
        self._check_merge(item, into, waiting)
        into["labels"] = sorted({*into["labels"], *item["labels"]})
        for part in parts:
            part["parent"] = into["item"]
        for other in waiting:
            other["blocked_by"] = sorted({*other["blocked_by"], into["item"]} - {item["item"]})
        item["blocked_by"] = []
        return self._move(command, ("open", "doing"), "done")

    def _check_merge(self, item, into, waiting):
        """Refuse a merge of two items of which one is done, one that would give a done item a new blocker, and one
        that would make an item wait for itself or be a part of itself."""
        gets_blocker = any(other["state"] == "done" and into["item"] not in other["blocked_by"] for other in waiting)
        if "done" in (item["state"], into["state"]) or gets_blocker:
            raise Refused("wrong_state")
        # `into` reaches `item` exactly when it is, or waits for, one of the items that would come to wait for it.
        if self._reaches(into["item"], item["item"]) or self._is_within(into["item"], item):
            raise Refused("cycle")

    def _check_distinct(self, command, field, other):
        """Refuse a command that gives the same value in two fields that must name two different things."""
        if command[field] == command[other]:
            raise Refused("bad_value")

    def watch(self, command):
        self.watching.add(self._watch_of(command))
        return {}

    def unwatch(self, command):
        self.watching.discard(self._watch_of(command))
        return {}

    def _watch_of(self, command):
        """The pair of item and user that `watch` and `unwatch` name."""
        return self._find(command)["item"], self._user(command["user"])

    def show_inbox(self, command):
        user = self._user(command["user"])
        present = {item["item"] for item in self._present()}
        return {"notices": [notice for notice in self.inbox.notices(user) if notice["item"] in present]}

    def _find(self, command):
        return self._numbered(command["item"])

    def _numbered(self, number):
        item = self.items.get(number)
        if item is None:
            raise Refused("unknown_item")
        self._named_archived = self._named_archived or item["archived"]
        return item

    def _set(self, holder, field, value):
        """Change a field and answer as every `set_` command does: with the value valid until then."""
        before = holder[field]
        holder[field] = value
        return {"before": before}

    def _move(self, command, sources, target):
        item = self._find(command)
        if item["state"] not in sources:
            raise Refused("wrong_state")
        if target == "done" and self._is_blocked(item):
            raise Refused("blocked")
        if target == "done" and self._has_open_parts(item):
            raise Refused("open_parts")
        item["state"] = target
        return {}
